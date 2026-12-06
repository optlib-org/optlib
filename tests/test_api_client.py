import json
from pathlib import Path

import pytest
import requests

from instance_factory import llm
from instance_factory.llm import THINKING_TIMEOUT, THINKING_TOKENS, Client, TruncatedOutput, complete_fields


THINKING_FILE = 'api_key = "test-secret"\nbase_url = "https://your-provider.example/v1"\nthinking = "disabled"\n'


def test_json_call_disables_default_thinking_and_excludes_secret_from_trace(tmp_path, monkeypatch):
    path = tmp_path / "api.txt"
    path.write_text(THINKING_FILE)
    sent = {}

    class Response:
        ok = True
        status_code = 200

        def json(self):
            return {"model": "model-a", "choices": [{"finish_reason": "stop", "message": {"content": '{"approved":true}'}}], "usage": {"total_tokens": 10}}

    def post(url, **kwargs):
        sent.update(kwargs)
        return Response()

    monkeypatch.setattr("instance_factory.llm.requests.post", post)
    trace = tmp_path / "trace"
    answer = Client(path, "model-a", trace).call("review", "test", "test")
    assert answer["approved"] is True
    assert sent["json"]["thinking"] == {"type": "disabled"}
    assert sent["headers"]["Authorization"] == "Bearer test-secret"
    assert all("test-secret" not in p.read_text() for p in trace.iterdir())


def test_a_client_without_a_provider_file_uses_the_environment_and_keeps_its_key_out_of_traces(tmp_path, monkeypatch):
    for name, value in {"OPTLIB_BASE_URL": "https://your-provider.example/v1", "OPTLIB_MODEL": "model-a",
                        "OPTLIB_API_KEY": "environment-secret", "OPTLIB_THINKING": "disabled"}.items():
        monkeypatch.setenv(name, value)
    sent = {}

    class Response:
        ok = True
        status_code = 200

        def json(self):
            # A provider that echoes the key: the trace still holds none.
            return {"model": "model-a", "choices": [{"finish_reason": "stop", "message": {
                "content": '{"approved": true, "note": "environment-secret"}'}}]}

    monkeypatch.setattr("instance_factory.llm.requests.post", lambda url, **kwargs: sent.update(url=url, **kwargs) or Response())
    trace = tmp_path / "trace"
    client = Client(None, "", trace)
    assert (client.model, client.base_url, client.supports_thinking) == ("model-a", "https://your-provider.example/v1", True)
    assert client.call("review", "environment-secret in a prompt", "test")["approved"] is True
    assert sent["url"] == "https://your-provider.example/v1/chat/completions"
    assert sent["headers"]["Authorization"] == "Bearer environment-secret"
    assert all("environment-secret" not in path.read_text() for path in trace.iterdir())
    for name in ("OPTLIB_BASE_URL", "OPTLIB_API_KEY", "OPTLIB_MODEL", "OPTLIB_THINKING"):
        monkeypatch.delenv(name)
    with pytest.raises(ValueError, match="No model provider"):
        Client(None, "model-a", trace)


@pytest.mark.parametrize("settings, limit", [
    ('api_key = "test-secret"\nbase_url = "https://your-provider.example/v1"\n'
     'search_endpoint = "https://your-provider.example/v1/tools/search"\n', 128),
    (json.dumps({"api_key": "test-secret", "base_url": "https://your-provider.example/v1",
                 "search_endpoint": "https://your-provider.example/v1/tools/search", "search_query_limit": 64}), 64),
])
def test_a_connection_with_a_search_endpoint_searches_the_web_under_its_own_key(tmp_path, monkeypatch, settings, limit):
    path = tmp_path / "api.txt"
    path.write_text(settings)
    sent = []

    class Response:
        def __init__(self, status, body):
            self.status_code, self.ok, self.body = status, status == 200, body

        def json(self):
            return self.body

    answers = [Response(429, {}), Response(200, {"results": [
        {"title": "Berth allocation", "url": "https://uni.example.edu/berth.pdf", "snippet": "...", "date": "2019-05-01T00:00:00Z"},
        {"title": "no address"}]})]

    def post(url, **kwargs):
        sent.append((url, kwargs))
        return answers.pop(0)

    monkeypatch.setattr("instance_factory.llm.requests.post", post)
    monkeypatch.setattr("instance_factory.llm.SEARCH_PAUSES", (0, 0))
    client = Client(path, "model-a", tmp_path / "trace")
    assert client.can_search
    found = client.web_search("berth allocation " + "x" * 200, count=3)
    assert found == [{"title": "Berth allocation", "url": "https://uni.example.edu/berth.pdf", "date": "2019-05-01T00:00:00Z",
                      "snippet": "..."}]
    url, kwargs = sent[-1]
    assert url == "https://your-provider.example/v1/tools/search" and len(sent) == 2  # refused under load, then asked again
    assert kwargs["headers"]["Authorization"] == "Bearer test-secret" and len(kwargs["json"]["query"]) == limit
    assert kwargs["json"]["count"] == 3
    # A connection that names no search endpoint offers none: discovery uses the keyless indexes alone.
    path.write_text('api_key = "test-secret"\nbase_url = "https://your-provider.example/v1"\n')
    other = Client(path, "model-a", tmp_path / "trace")
    assert not other.can_search and other.web_search("berth allocation") == []


def test_truncation_is_api_error_not_generator_validation_error(tmp_path, monkeypatch):
    path = tmp_path / "api.txt"
    path.write_text('api_key = "test-secret"\nbase_url = "https://example.invalid"\n')

    class Response:
        ok = True
        status_code = 200

        def json(self):
            return {"model": "model-a", "choices": [{"finish_reason": "length", "message": {"content": "{"}}], "usage": {"total_tokens": 10}}

    monkeypatch.setattr("instance_factory.llm.requests.post", lambda *a, **kw: Response())
    trace = tmp_path / "trace"
    with pytest.raises(RuntimeError, match="API limit"):
        Client(path, "model-a", trace).call("review", "test", "test")
    assert json.loads((trace / "review.truncated.json").read_text())["finish_reason"] == "length"


def test_a_truncated_answer_keeps_the_fields_it_completed(tmp_path, monkeypatch):
    path = tmp_path / "api.txt"
    path.write_text('api_key = "test-secret"\nbase_url = "https://example.invalid"\n')
    content = ('{\n  "python_code": "def build_model(data):\\n    return None\\n",\n  "fixes": ["kept test-secret"],\n'
               '  "notes": "We must also ensure the area limit is computed correctly. After generating all areas')

    class Response:
        ok = True
        status_code = 200

        def json(self):
            return {"model": "model-a", "choices": [{"finish_reason": "length", "message": {"content": content}}]}

    monkeypatch.setattr("instance_factory.llm.requests.post", lambda *a, **kw: Response())
    trace = tmp_path / "trace"
    with pytest.raises(TruncatedOutput) as cut:
        Client(path, "model-a", trace).call("04_repair_2", "test", "test")
    assert cut.value.partial == {"python_code": "def build_model(data):\n    return None\n", "fixes": ["kept [REDACTED]"]}
    record = json.loads((trace / "04_repair_2.truncated.json").read_text())
    assert record["complete_fields"] == ["fixes", "python_code"] and record["tail"].endswith("After generating all areas")
    assert all("test-secret" not in p.read_text() for p in trace.iterdir())


@pytest.mark.parametrize("content, fields", [
    ('{"a": 1, "b": 2', {"a": 1}),
    ('{"a": 12', {}),
    ('```json\n{"python_code": "x", "fixes": ["y"', {"python_code": "x"}),
    ('{"a": "x"}', {"a": "x"}),
    ("", {}),
    ("[1, 2]", {}),
])
def test_complete_fields_take_only_values_followed_by_a_delimiter(content, fields):
    assert complete_fields(content) == fields



def test_a_thinking_call_reasons_under_the_larger_limit_and_traces_the_reasoning(tmp_path, monkeypatch):
    path = tmp_path / "api.txt"
    path.write_text(THINKING_FILE)
    sent = []

    class Response:
        ok = True
        status_code = 200

        def json(self):
            return {"model": "model-a", "usage": {"completion_tokens": 900},
                    "choices": [{"finish_reason": "stop", "message": {"content": '{"python_code": "x = 1"}',
                                                                      "reasoning_content": "Row 0 needs the first period."}}]}

    monkeypatch.setattr("instance_factory.llm.requests.post", lambda url, **kw: sent.append(kw) or Response())
    trace = tmp_path / "trace"
    client = Client(path, "model-a", trace)
    assert client.supports_thinking
    assert client.call("02_implementation", "s", "p", thinking=True) == {"python_code": "x = 1"}
    client.call("03_review_0", "s", "p")
    assert sent[0]["json"]["thinking"] == {"type": "enabled"} and sent[0]["json"]["max_tokens"] == THINKING_TOKENS
    assert sent[0]["timeout"] == (20, THINKING_TIMEOUT)
    assert sent[1]["json"]["thinking"] == {"type": "disabled"} and sent[1]["json"]["max_tokens"] == 12000
    assert sent[1]["timeout"] == (20, 600)
    assert json.loads((trace / "02_implementation.response.json").read_text())["reasoning"] == "Row 0 needs the first period."


def test_a_provider_without_a_thinking_option_refuses_a_thinking_call(tmp_path, monkeypatch):
    path = tmp_path / "api.txt"
    path.write_text('api_key = "test-secret"\nbase_url = "https://example.invalid"\n')
    monkeypatch.setattr("instance_factory.llm.requests.post", lambda *a, **kw: pytest.fail("no request expected"))
    client = Client(path, "m", tmp_path / "trace")
    assert not client.supports_thinking
    with pytest.raises(ValueError, match="no thinking option"):
        client.call("02_implementation", "s", "p", thinking=True)


def configured_client(tmp_path, **overrides):
    path = tmp_path / "credentials.json"
    path.write_text(json.dumps({"api_key": "private-test-key", "base_url": "https://example.invalid/v1",
                                "model": "custom-model", "protocol": "chat_completions", **overrides}))
    return Client(path, "ignored-model", tmp_path / "trace")


class APIResponse:
    def __init__(self, body, status=200):
        self.body = body
        self.status_code = status
        self.ok = status < 400

    def json(self):
        return self.body


def completion(content='{"approved":true}', **overrides):
    return {"choices": [{"finish_reason": "stop", "message": {"content": content}}], **overrides}


def test_compatible_connection_controls_json_mode_and_token_cap_without_model_guessing(tmp_path, monkeypatch):
    client = configured_client(tmp_path, model="model-a-compatible-name", json_mode=False,
                               max_output_tokens=1024, options={"temperature": 0.2})
    sent = []
    monkeypatch.setattr("instance_factory.llm.requests.post", lambda url, **kw: sent.append((url, kw)) or APIResponse(completion()))
    assert client.call("review", "system", "prompt", max_tokens=5000)["approved"] is True
    url, request = sent[0]
    assert url == "https://example.invalid/v1/chat/completions"
    assert request["json"]["model"] == "model-a-compatible-name"
    assert request["json"]["max_tokens"] == 1024
    assert request["json"]["temperature"] == 0.2
    assert "thinking" not in request["json"]
    assert "response_format" not in request["json"]
    assert request["allow_redirects"] is False


def test_native_anthropic_messages_and_response_blocks(tmp_path, monkeypatch):
    client = configured_client(tmp_path, protocol="anthropic_messages", model="native-model", max_output_tokens=2048)
    sent = []
    response = {"model": "native-model", "stop_reason": "end_turn", "usage": {"input_tokens": 13, "output_tokens": 8},
                "content": [{"type": "thinking", "thinking": "not part of output"},
                            {"type": "text", "text": '{"approved":'}, {"type": "text", "text": "true}"}]}
    monkeypatch.setattr("instance_factory.llm.requests.post", lambda url, **kw: sent.append((url, kw)) or APIResponse(response))
    assert client.call("review", "system text", "prompt")["approved"] is True
    url, request = sent[0]
    assert url == "https://example.invalid/v1/messages"
    assert request["headers"]["x-api-key"] == "private-test-key"
    assert request["headers"]["anthropic-version"] == "2023-06-01"
    assert "Authorization" not in request["headers"]
    assert request["json"]["system"] == "system text"
    assert request["json"]["messages"] == [{"role": "user", "content": "prompt"}]
    assert request["json"]["max_tokens"] == 2048
    assert "response_format" not in request["json"]
    trace = json.loads((tmp_path / "trace/review.response.json").read_text())
    assert trace["finish_reason"] == "end_turn" and trace["usage"]["input_tokens"] == 13
    assert all("private-test-key" not in path.read_text() for path in (tmp_path / "trace").iterdir())


def test_native_truncation_is_terminal(tmp_path, monkeypatch):
    client = configured_client(tmp_path, protocol="anthropic_messages")
    calls = []
    monkeypatch.setattr("instance_factory.llm.requests.post", lambda *a, **kw: calls.append(kw) or APIResponse({
        "stop_reason": "max_tokens", "content": [{"type": "text", "text": "{"}], "usage": {"output_tokens": 1000}}))
    with pytest.raises(RuntimeError, match="API limit"):
        client.call("review", "test", "test")
    assert len(calls) == 1
    assert json.loads((tmp_path / "trace/review.truncated.json").read_text())["finish_reason"] == "max_tokens"


@pytest.mark.parametrize("status", [400, 401, 403, 404, 307])
def test_terminal_http_errors_do_not_retry_or_echo_response(tmp_path, monkeypatch, status):
    client = configured_client(tmp_path)
    calls = []
    monkeypatch.setattr("instance_factory.llm.requests.post", lambda *a, **kw: calls.append(kw) or APIResponse({"error": "private-test-key"}, status))
    with pytest.raises(RuntimeError, match=f"API HTTP {status}") as error:
        client.call("review", "test", "test")
    assert len(calls) == 1
    assert "private-test-key" not in str(error.value)


def test_transient_error_retries_without_exposing_request_headers(tmp_path, monkeypatch):
    client = configured_client(tmp_path)
    calls = []
    monkeypatch.setattr("instance_factory.llm.time.sleep", lambda seconds: None)

    def post(*args, **kwargs):
        calls.append(kwargs)
        if len(calls) < 3:
            raise requests.RequestException("Authorization private-test-key")
        return APIResponse(completion())

    monkeypatch.setattr("instance_factory.llm.requests.post", post)
    assert client.call("review", "test", "test")["approved"] is True
    assert len(calls) == 3


def test_exhausted_retries_are_sanitized(tmp_path, monkeypatch):
    client = configured_client(tmp_path)
    monkeypatch.setattr("instance_factory.llm.time.sleep", lambda seconds: None)

    def post(*args, **kwargs):
        raise requests.RequestException("Authorization private-test-key")

    monkeypatch.setattr("instance_factory.llm.requests.post", post)
    with pytest.raises(RuntimeError) as error:
        client.call("review", "test", "test")
    assert "private-test-key" not in str(error.value)


def test_local_no_auth_omits_authorization(tmp_path, monkeypatch):
    client = configured_client(tmp_path, base_url="http://127.0.0.1:11434/v1", api_key="", allow_no_auth=True)
    sent = []
    monkeypatch.setattr("instance_factory.llm.requests.post", lambda *a, **kw: sent.append(kw) or APIResponse(completion()))
    client.call("review", "test", "test")
    assert "Authorization" not in sent[0]["headers"] and "x-api-key" not in sent[0]["headers"]


def test_echoed_secret_is_redacted_before_return_and_tracing(tmp_path, monkeypatch):
    client = configured_client(tmp_path)
    monkeypatch.setattr("instance_factory.llm.requests.post", lambda *a, **kw: APIResponse(completion('{"text":"private-test-key"}')))
    answer = client.call("review", "test", "test")
    assert answer == {"text": "[REDACTED]"}
    assert all("private-test-key" not in path.read_text() for path in (tmp_path / "trace").iterdir())


def test_answers_with_raw_newlines_or_surrounding_text_are_parsed():
    from instance_factory.llm import parse_answer
    assert parse_answer('{"python_code": "def f():\n\treturn 1\n"}') == {"python_code": "def f():\n\treturn 1\n"}
    assert parse_answer('Here is the module:\n```json\n{"fixes": ["a"]}\n```') == {"fixes": ["a"]}
    assert parse_answer('Result: {"approved": true} as requested') == {"approved": True}
    with pytest.raises(json.JSONDecodeError):
        parse_answer('{"python_code": "unterminated')


def test_unparseable_answers_are_traced_and_retried(tmp_path, monkeypatch):
    path = tmp_path / "api.txt"
    path.write_text('api_key = "test-secret"\nbase_url = "https://example.invalid"\n')
    answers = iter(['{"python_code": "unterminated', '{"approved": true}'])

    class Response:
        ok = True
        status_code = 200

        def json(self):
            return {"model": "m", "choices": [{"finish_reason": "stop", "message": {"content": next(answers)}}]}

    monkeypatch.setattr("instance_factory.llm.requests.post", lambda *a, **kw: Response())
    monkeypatch.setattr("instance_factory.llm.time.sleep", lambda seconds: None)
    trace = tmp_path / "trace"
    assert Client(path, "m", trace).call("review", "test", "test") == {"approved": True}
    assert json.loads((trace / "review.invalid_json.json").read_text())["head"] == '{"python_code": "unterminated'


def test_openai_chat_completions_caps_with_max_completion_tokens_and_sends_effort_on_thinking_calls(tmp_path, monkeypatch):
    client = configured_client(tmp_path, base_url="https://api.openai.com/v1", model="openai-model", options={"effort": "high"})
    sent = []
    monkeypatch.setattr("instance_factory.llm.requests.post", lambda url, **kw: sent.append((url, kw)) or APIResponse(completion()))
    assert client.supports_thinking
    client.call("review", "system", "prompt")
    client.call("02_implementation", "system", "prompt", thinking=True)
    (url, plain), (_, thought) = sent
    assert url == "https://api.openai.com/v1/chat/completions"
    assert plain["json"]["max_completion_tokens"] == 12000 and "max_tokens" not in plain["json"]
    assert "reasoning_effort" not in plain["json"] and "effort" not in plain["json"]
    assert thought["json"]["reasoning_effort"] == "high" and thought["json"]["max_completion_tokens"] == 65536
    assert "thinking" not in thought["json"]


def test_openai_responses_requests_json_and_reads_output_text(tmp_path, monkeypatch):
    client = configured_client(tmp_path, protocol="openai_responses", base_url="https://api.openai.com/v1",
                               model="codex-model", max_output_tokens=4096, options={"effort": "medium"})
    sent = []
    response = {"status": "completed", "model": "codex-model", "usage": {"input_tokens": 9, "output_tokens": 30},
                "output": [{"type": "reasoning", "summary": [{"type": "summary_text", "text": "Checked the model."}]},
                           {"type": "message", "role": "assistant", "content": [
                               {"type": "output_text", "text": '{"approved":'}, {"type": "output_text", "text": "true}"}]}]}
    monkeypatch.setattr("instance_factory.llm.requests.post", lambda url, **kw: sent.append((url, kw)) or APIResponse(response))
    assert client.call("review", "system text", "prompt")["approved"] is True
    assert client.call("02_implementation", "system text", "prompt", thinking=True)["approved"] is True
    (url, plain), (_, thought) = sent
    assert url == "https://api.openai.com/v1/responses"
    assert plain["headers"]["Authorization"] == "Bearer private-test-key"
    assert plain["json"] == {"model": "codex-model", "instructions": "system text", "input": "prompt",
                             "max_output_tokens": 4096, "store": False, "text": {"format": {"type": "json_object"}}}
    assert thought["json"]["reasoning"] == {"effort": "medium"} and thought["json"]["max_output_tokens"] == 65536
    trace = json.loads((tmp_path / "trace/02_implementation.response.json").read_text())
    assert trace["reasoning"] == "Checked the model." and trace["finish_reason"] == "completed"


def test_openai_responses_truncation_and_refusal_are_terminal(tmp_path, monkeypatch):
    client = configured_client(tmp_path, protocol="openai_responses")
    replies = [{"status": "incomplete", "incomplete_details": {"reason": "max_output_tokens"},
                "output": [{"type": "message", "content": [{"type": "output_text", "text": '{"python_code": "x = 1"'}]}]},
               {"status": "completed", "output": [{"type": "message", "content": [{"type": "refusal", "refusal": "No."}]}]}]
    calls = []
    monkeypatch.setattr("instance_factory.llm.requests.post", lambda *a, **kw: calls.append(kw) or APIResponse(replies[len(calls) - 1]))
    with pytest.raises(RuntimeError, match="API limit"):
        client.call("review", "test", "test")
    with pytest.raises(RuntimeError, match="declined by the provider"):
        client.call("review_2", "test", "test")
    assert len(calls) == 2


def test_anthropic_thinking_calls_use_adaptive_thinking_at_the_configured_effort(tmp_path, monkeypatch):
    client = configured_client(tmp_path, protocol="anthropic_messages", model="claude-model", options={"effort": "xhigh"})
    sent = []
    response = {"stop_reason": "end_turn", "usage": {"output_tokens": 50},
                "content": [{"type": "thinking", "thinking": "Summary of the reasoning.", "signature": "sig"},
                            {"type": "text", "text": '{"python_code": "x = 1"}'}]}
    monkeypatch.setattr("instance_factory.llm.requests.post", lambda url, **kw: sent.append((url, kw)) or APIResponse(response))
    assert client.supports_thinking
    client.call("review", "system", "prompt")
    client.call("02_implementation", "system", "prompt", thinking=True)
    (_, plain), (_, thought) = sent
    assert "thinking" not in plain["json"] and "output_config" not in plain["json"] and "effort" not in plain["json"]
    assert thought["json"]["thinking"] == {"type": "adaptive", "display": "summarized"}
    assert thought["json"]["output_config"] == {"effort": "xhigh"} and thought["json"]["max_tokens"] == 65536
    trace = json.loads((tmp_path / "trace/02_implementation.response.json").read_text())
    assert trace["reasoning"] == "Summary of the reasoning."


def test_anthropic_refusal_is_terminal(tmp_path, monkeypatch):
    client = configured_client(tmp_path, protocol="anthropic_messages")
    calls = []
    monkeypatch.setattr("instance_factory.llm.requests.post", lambda *a, **kw: calls.append(kw) or APIResponse({
        "stop_reason": "refusal", "content": [], "stop_details": {"type": "refusal", "category": "cyber"}}))
    with pytest.raises(RuntimeError, match="declined by the provider"):
        client.call("review", "test", "test")
    assert len(calls) == 1 and (tmp_path / "trace/review.refused.json").is_file()


def cli_client(tmp_path, protocol, **overrides):
    path = tmp_path / "provider.json"
    path.write_text(json.dumps({"name": "CLI", "protocol": protocol, "model": "cli-model", **overrides}))
    return Client(path, "ignored-model", tmp_path / "trace")


def test_claude_code_runs_print_mode_without_tools_or_api_keys(tmp_path, monkeypatch):
    import subprocess

    client = cli_client(tmp_path, "claude_code", options={"effort": "high"})
    monkeypatch.setenv("ANTHROPIC_API_KEY", "private-test-key")
    monkeypatch.setenv("OPTLIB_API_KEY", "environment-test-key")  # another provider's key, of no use to the client
    monkeypatch.setattr("instance_factory.llm.shutil.which", lambda name: f"/bin/{name}")
    runs = []

    def run(command, **kw):
        runs.append((command, kw))
        return subprocess.CompletedProcess(command, 0, json.dumps({
            "type": "result", "subtype": "success", "is_error": False, "stop_reason": "end_turn",
            "result": '{"python_code": "x = 1"}', "modelUsage": {
                "claude-haiku-5-5": {"inputTokens": 900, "outputTokens": 12},
                "claude-opus-5-5": {"inputTokens": 5, "outputTokens": 40, "cacheCreationInputTokens": 1000}},
            "usage": {"input_tokens": 5, "cache_creation_input_tokens": 1000, "cache_read_input_tokens": 200,
                      "output_tokens": 40, "output_tokens_details": {"thinking_tokens": 30}}}), "")

    monkeypatch.setattr("instance_factory.llm.subprocess.run", run)
    assert client.supports_thinking
    assert client.call("02_implementation", "system text", "the prompt", thinking=True) == {"python_code": "x = 1"}
    command, kw = runs[0]
    assert command[:2] == ["/bin/claude", "-p"] and command[command.index("--tools") + 1] == ""
    assert command[command.index("--system-prompt") + 1] == "system text"
    assert command[command.index("--effort") + 1] == "high" and command[command.index("--model") + 1] == "cli-model"
    assert {"--safe-mode", "--no-session-persistence"} <= set(command)
    assert kw["input"] == "the prompt" and "ANTHROPIC_API_KEY" not in kw["env"] and "OPTLIB_API_KEY" not in kw["env"]
    assert kw["env"]["CLAUDE_CODE_MAX_OUTPUT_TOKENS"] == str(THINKING_TOKENS)
    trace = json.loads((tmp_path / "trace/02_implementation.response.json").read_text())
    assert trace["model"] == "claude-opus-5-5" and trace["usage"]["input_tokens"] == 1205
    assert trace["usage"]["other_models"] == {"claude-haiku-5-5": {"input_tokens": 900, "output_tokens": 12}}
    client.call("review", "system text", "the prompt")
    assert runs[1][0][runs[1][0].index("--effort") + 1] == "high"
    assert runs[1][1]["env"]["CLAUDE_CODE_MAX_OUTPUT_TOKENS"] == "12000"


def test_a_subscription_at_its_usage_limit_waits_for_the_window_to_reset(tmp_path, monkeypatch):
    import subprocess

    client = cli_client(tmp_path, "claude_code")
    monkeypatch.setattr("instance_factory.llm.shutil.which", lambda name: f"/bin/{name}")
    monkeypatch.setattr("instance_factory.llm.time.sleep", lambda seconds: None)
    replies = [{"is_error": True, "subtype": "success", "result": "You've hit your limit · resets 3pm"},
               {"is_error": False, "stop_reason": "end_turn", "result": '{"approved": true}', "usage": {}}]
    monkeypatch.setattr("instance_factory.llm.subprocess.run", lambda command, **kw: subprocess.CompletedProcess(
        command, 1 if replies[0].get("is_error") else 0, json.dumps(replies.pop(0)), ""))
    assert client.call("review", "s", "p") == {"approved": True}
    assert json.loads((tmp_path / "trace/review.waiting.json").read_text())["waited_seconds"] == 0

    monkeypatch.setattr("instance_factory.llm.CLI_LIMIT_SECONDS", 0)
    monkeypatch.setattr("instance_factory.llm.subprocess.run", lambda command, **kw: subprocess.CompletedProcess(
        command, 1, json.dumps({"is_error": True, "result": "Claude usage limit reached"}), ""))
    with pytest.raises(RuntimeError, match="usage limit"):
        client.call("review_2", "s", "p")


def test_codex_exec_runs_read_only_and_reads_the_last_message(tmp_path, monkeypatch):
    import subprocess

    client = cli_client(tmp_path, "codex_cli", options={"effort": "medium"})
    monkeypatch.setenv("OPENAI_API_KEY", "private-test-key")
    monkeypatch.setattr("instance_factory.llm.shutil.which", lambda name: f"/bin/{name}")
    runs = []

    def run(command, **kw):
        runs.append((command, kw))
        Path(command[command.index("--output-last-message") + 1]).write_text('{"approved": true}')
        events = [{"type": "thread.started"}, {"type": "turn.completed", "usage": {"input_tokens": 70, "output_tokens": 9}}]
        return subprocess.CompletedProcess(command, 0, "\n".join(map(json.dumps, events)), "")

    monkeypatch.setattr("instance_factory.llm.subprocess.run", run)
    assert client.call("02_implementation", "system text", "the prompt", thinking=True) == {"approved": True}
    command, kw = runs[0]
    assert command[:2] == ["/bin/codex", "exec"] and command[-1] == "-"
    assert command[command.index("--sandbox") + 1] == "read-only" and 'model_reasoning_effort="medium"' in command
    assert {"--ephemeral", "--ignore-user-config", "--skip-git-repo-check", "--json"} <= set(command)
    # Without its agent tools the client cannot run commands where the workflow runs, and outside the research plan it
    # cannot reach the web: the apps server's search and the web search are both off.
    disabled = {command[index + 1] for index, part in enumerate(command) if part == "--disable"}
    assert {"shell_tool", "unified_exec", "apps"} <= disabled and disabled == set(llm.CODEX_FEATURES_OFF)
    assert 'web_search="disabled"' in command
    # Codex keeps its own instructions; the system prompt leads the message.
    assert not any(part.startswith("model_instructions_file=") for part in command)
    assert kw["input"] == "system text\n\nthe prompt" and "OPENAI_API_KEY" not in kw["env"]
    trace = json.loads((tmp_path / "trace/02_implementation.response.json").read_text())
    assert trace["usage"] == {"input_tokens": 70, "output_tokens": 9}
    # The research plan and the definition may search the web: their queries and URLs are retrieved and recorded by
    # the workflow.
    client.call("00_discovery", "system text", "the prompt")
    assert 'web_search="disabled"' not in runs[1][0] and "apps" in runs[1][0]
    client.call("01_definition_2", "system text", "the prompt")
    assert 'web_search="disabled"' not in runs[2][0]


def test_a_request_codex_passes_on_as_rejected_fails_without_retries(tmp_path, monkeypatch):
    import subprocess

    client = cli_client(tmp_path, "codex_cli", options={"effort": "light"})
    monkeypatch.setattr("instance_factory.llm.shutil.which", lambda name: f"/bin/{name}")
    rejected = json.dumps({"type": "error", "error": {"type": "invalid_request_error",
                                                      "message": "Invalid value: 'light'."}, "status": 400})
    calls = []
    monkeypatch.setattr("instance_factory.llm.subprocess.run", lambda command, **kw: calls.append(command) or subprocess.CompletedProcess(
        command, 1, json.dumps({"type": "turn.failed", "error": {"message": rejected}}), ""))
    with pytest.raises(RuntimeError, match="Invalid value: 'light'"):
        client.call("review", "s", "p")
    assert len(calls) == 1
