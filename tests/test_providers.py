"""Connection validation has no network or credential-file side effects."""

import json

import pytest

from instance_factory import providers
from instance_factory.providers import (environment_provider, load_provider, public_provider, resolve_provider,
                                        validate_provider)


def connection(**overrides):
    return {"name": "Example", "protocol": "chat_completions", "base_url": "https://example.invalid/v1",
            "model": "example-model", "api_key": "private-test-key", **overrides}


@pytest.mark.parametrize("settings", [
    {"base_url": "http://external.example/v1"}, {"base_url": "https://user:password@example.invalid"},
    {"base_url": "https://example.invalid?token=private"}, {"base_url": "https://example.invalid#private"},
    {"base_url": "https://example.invalid?"}, {"base_url": "https://example.invalid:99999"},
    {"base_url": "https://example.invalid/v1/chat/completions"}, {"base_url": "https://example.invalid\\@attacker.invalid"},
    {"base_url": "http://localhost.attacker.invalid"}, {"api_key": ""}, {"api_key": "line\nbreak"},
    {"api_key": "key with spaces"}, {"allow_no_auth": True}, {"json_mode": "true"},
    {"model": ""}, {"max_output_tokens": True}, {"max_output_tokens": 32769}, {"max_output_tokens": 255},
    {"protocol": "guess-from-model"}, {"options": {"api_key": "another-key"}},
    {"options": {"temperature": float("nan")}}, {"options": {"thinking": "enabled"}},
    {"base_url": "https://example.invalid/private-test-key"}, {"credentials": "/arbitrary/file"},
    {"base_url": "https://example.invalid/v1/responses"}, {"options": {"effort": "extreme"}},
    {"protocol": "anthropic_messages", "options": {"thinking": "disabled"}},
    {"protocol": "openai_responses", "options": {"thinking": "disabled"}},
    # The search endpoint receives the key: only on the base URL's own scheme, host and port.
    {"search_endpoint": "https://elsewhere.invalid/v1/search"}, {"search_endpoint": "http://example.invalid/v1/search"},
    {"search_endpoint": "https://example.invalid:8443/v1/search"}, {"search_endpoint": "https://example.invalid/v1/search?key=x"},
    {"search_endpoint": "https://user@example.invalid/v1/search"}, {"search_endpoint": "https://example.invalid:99999/v1"},
    {"search_endpoint": "https://example.invalid/private-test-key"}, {"search_endpoint": 7}, {"search_query_limit": 64},
    {"search_endpoint": "https://example.invalid/v1/search", "search_query_limit": 8},
    {"search_endpoint": "https://example.invalid/v1/search", "search_query_limit": "64"},
])
def test_invalid_provider_settings_are_rejected_without_echoing_secrets(settings):
    with pytest.raises(ValueError) as error:
        validate_provider(connection(**settings))
    assert "private-test-key" not in str(error.value)


def test_local_no_auth_is_explicit_and_only_compatible_protocol():
    for host in ("localhost", "127.0.0.1"):
        valid = validate_provider(connection(base_url=f"http://{host}:11434/v1", api_key="", allow_no_auth=True))
        assert valid["api_key"] == ""
        assert public_provider("local", valid)["has_api_key"] is False
    with pytest.raises(ValueError):
        validate_provider(connection(base_url="http://localhost:11434/v1", api_key=""))
    with pytest.raises(ValueError):
        validate_provider(connection(base_url="http://localhost:11434/v1", api_key="", allow_no_auth=True,
                                     protocol="anthropic_messages"))


def test_json_provider_uses_explicit_protocol_and_options(tmp_path):
    path = tmp_path / "credentials.json"
    path.write_text(json.dumps(connection(model="model-a", json_mode=False, options={})))
    config = load_provider(path, "ignored-model")
    assert config["model"] == "model-a"
    assert config["options"] == {}
    assert config["json_mode"] is False
    safe = public_provider("example", config)
    assert "api_key" not in safe and "options" not in safe
    assert safe["has_api_key"] is True
    assert "private-test-key" not in json.dumps(safe)


def test_malformed_json_credential_error_is_sanitized(tmp_path):
    path = tmp_path / "credentials.json"
    path.write_text('{"api_key": "private-test-key", BROKEN')
    with pytest.raises(ValueError, match="Invalid provider JSON file") as error:
        load_provider(path, "model")
    assert "private-test-key" not in str(error.value)


def test_a_legacy_file_has_thinking_and_search_only_when_it_states_them(tmp_path):
    path = tmp_path / "api.txt"
    path.write_text('api_key = "private-test-key"\nbase_url = "https://example.invalid/v1"\n')
    config = load_provider(path, "model-a")
    assert config["protocol"] == "chat_completions"
    assert config["options"] == {} and "search_endpoint" not in config
    path.write_text('api_key = "private-test-key"\nbase_url = "https://example.invalid/v1"\nthinking = "disabled"\n'
                    'search_endpoint = "https://example.invalid/v1/tools/search"\n')
    config = load_provider(path, "model-a")
    assert config["options"] == {"thinking": "disabled"}
    assert config["search_endpoint"] == "https://example.invalid/v1/tools/search" and config["search_query_limit"] == 128
    path.write_text('api_key = "private-test-key"\nbase_url = "https://example.invalid/v1"\nthinking = "enabled"\n')
    with pytest.raises(ValueError, match="thinking") as error:
        load_provider(path, "model-a")
    assert "private-test-key" not in str(error.value)


def test_a_search_endpoint_is_kept_privately_with_its_query_limit(tmp_path):
    valid = validate_provider(connection(search_endpoint="https://example.invalid/v1/tools/search"))
    assert (valid["search_endpoint"], valid["search_query_limit"]) == ("https://example.invalid/v1/tools/search", 128)
    assert "search_endpoint" not in public_provider("search", valid)
    path = tmp_path / "credentials.json"
    path.write_text(json.dumps(valid))  # as the service saves a provider, and reads it again
    assert load_provider(path) == valid
    assert validate_provider(connection(search_endpoint="https://example.invalid/search",
                                        search_query_limit=400))["search_query_limit"] == 400
    assert "search_endpoint" not in validate_provider(connection())
    with pytest.raises(ValueError):
        validate_provider({"protocol": "codex_cli", "model": "gpt-model", "search_endpoint": "https://example.invalid/search"})


def test_a_provider_without_a_model_is_refused_unless_the_run_names_one(tmp_path):
    # configs/default.json names no model: the provider file names it, or the configuration or --model does.
    path = tmp_path / "credentials.json"
    settings = connection()
    del settings["model"]
    path.write_text(json.dumps(settings))
    with pytest.raises(ValueError, match="names no model"):
        load_provider(path, "")
    assert load_provider(path, "named-model")["model"] == "named-model"
    legacy = tmp_path / "api.txt"
    legacy.write_text('api_key = "private-test-key"\nbase_url = "https://example.invalid/v1"\n')
    with pytest.raises(ValueError, match="names no model") as error:
        load_provider(legacy)
    assert "private-test-key" not in str(error.value)
    assert load_provider(legacy, "named-model")["model"] == "named-model"
    legacy.write_text('api_key = "private-test-key"\nbase_url = "https://example.invalid/v1"\nmodel = "file-model"\n')
    assert load_provider(legacy)["model"] == "file-model" and load_provider(legacy, "named-model")["model"] == "file-model"


def test_responses_protocol_defaults_to_json_mode_and_effort_is_kept():
    valid = validate_provider(connection(protocol="openai_responses", base_url="https://api.openai.com/v1",
                                         options={"effort": "high", "temperature": 1.5}))
    assert valid["json_mode"] is True and valid["options"] == {"effort": "high", "temperature": 1.5}
    assert validate_provider(connection(protocol="anthropic_messages", options={"effort": "max"}))["json_mode"] is False


def test_command_line_protocols_use_the_clients_own_login():
    valid = validate_provider({"name": "Claude Code", "protocol": "claude_code", "model": "claude-opus-5-5",
                               "options": {"effort": "high"}})
    assert valid["base_url"] == "" and valid["api_key"] == "" and valid["json_mode"] is False
    assert public_provider("cli", valid)["has_api_key"] is False
    assert validate_provider({"protocol": "codex_cli", "model": "gpt-model", "options": {"effort": "ultra"}})["options"] == {
        "effort": "ultra"}
    for settings in ({"api_key": "private-test-key"}, {"base_url": "https://api.anthropic.com/v1"},
                     {"options": {"temperature": 0.5}}, {"options": {"effort": "High Effort"}}):
        with pytest.raises(ValueError) as error:
            validate_provider({"protocol": "codex_cli", "model": "gpt-model", **settings})
        assert "private-test-key" not in str(error.value)


# A provider in environment variables, as .env.example lists them.
ENVIRONMENT = {"OPTLIB_BASE_URL": "https://example.invalid/v1", "OPTLIB_MODEL": "model-a",
               "OPTLIB_API_KEY": "private-test-key"}


def test_every_environment_variable_sets_its_provider_setting():
    provider = environment_provider("", ENVIRONMENT)
    assert provider == {"name": "Default provider", "protocol": "chat_completions", "base_url": "https://example.invalid/v1",
                        "model": "model-a", "api_key": "private-test-key", "max_output_tokens": 12000, "json_mode": True,
                        "allow_no_auth": False, "options": {}}
    every = {**ENVIRONMENT, "OPTLIB_PROTOCOL": "chat_completions", "OPTLIB_SEARCH_ENDPOINT": "https://example.invalid/v1/search",
             "OPTLIB_SEARCH_QUERY_LIMIT": "256", "OPTLIB_THINKING": "disabled", "OPTLIB_MAX_OUTPUT_TOKENS": "16000",
             "OPTLIB_JSON_MODE": "false"}
    assert set(every) == set(providers.ENVIRONMENT)
    provider = environment_provider("", every)
    assert (provider["search_endpoint"], provider["search_query_limit"], provider["options"], provider["max_output_tokens"],
            provider["json_mode"]) == ("https://example.invalid/v1/search", 256, {"thinking": "disabled"}, 16000, False)
    # The same values in a JSON provider file give the same provider.
    assert provider == validate_provider({"name": "Default provider", "protocol": "chat_completions",
                                          "base_url": "https://example.invalid/v1", "model": "model-a",
                                          "api_key": "private-test-key", "search_endpoint": "https://example.invalid/v1/search",
                                          "search_query_limit": 256, "options": {"thinking": "disabled"},
                                          "max_output_tokens": 16000, "json_mode": False})
    native = environment_provider("", {**ENVIRONMENT, "OPTLIB_PROTOCOL": "anthropic_messages", "OPTLIB_JSON_MODE": "1"})
    assert native["protocol"] == "anthropic_messages" and native["json_mode"] is True
    assert environment_provider("", {**ENVIRONMENT, "OPTLIB_PROTOCOL": "anthropic_messages"})["json_mode"] is False
    # A command-line client under its own login needs only the protocol and the model.
    login = environment_provider("", {"OPTLIB_PROTOCOL": "claude_code", "OPTLIB_MODEL": "model-a"})
    assert (login["protocol"], login["model"], login["base_url"], login["api_key"]) == ("claude_code", "model-a", "", "")
    # Without OPTLIB_MODEL the configuration's model or --model names it, as for a provider file.
    assert environment_provider("named-model", {**ENVIRONMENT, "OPTLIB_MODEL": " "})["model"] == "named-model"
    assert environment_provider("named-model", ENVIRONMENT)["model"] == "model-a"


@pytest.mark.parametrize("settings, message", [
    ({"OPTLIB_MODEL": ""}, "OPTLIB_MODEL is not set"),
    ({"OPTLIB_BASE_URL": ""}, "OPTLIB_BASE_URL is not set: Base URL"),
    ({"OPTLIB_API_KEY": ""}, "OPTLIB_API_KEY is not set: An API key is required"),
    ({"OPTLIB_API_KEY": "key with spaces"}, "OPTLIB_API_KEY: API key must contain"),
    ({"OPTLIB_BASE_URL": "http://external.example/v1"}, "OPTLIB_BASE_URL: Base URL must use HTTPS"),
    ({"OPTLIB_BASE_URL": "https://example.invalid/v1/chat/completions"}, "OPTLIB_BASE_URL: Use an API base URL"),
    ({"OPTLIB_BASE_URL": "https://example.invalid/private-test-key"}, "OPTLIB_BASE_URL: Do not include the API key"),
    ({"OPTLIB_PROTOCOL": "guess-from-model"}, "OPTLIB_PROTOCOL: Protocol must be one of"),
    ({"OPTLIB_PROTOCOL": "claude_code"}, "OPTLIB_BASE_URL, OPTLIB_API_KEY: A command-line protocol uses the client's own login"),
    ({"OPTLIB_PROTOCOL": "codex_cli", "OPTLIB_BASE_URL": "", "OPTLIB_API_KEY": "", "OPTLIB_THINKING": "disabled"},
     "OPTLIB_THINKING: A command-line protocol takes only the effort option"),
    ({"OPTLIB_SEARCH_ENDPOINT": "https://elsewhere.invalid/v1/search"}, "OPTLIB_SEARCH_ENDPOINT: The search endpoint must"),
    ({"OPTLIB_SEARCH_QUERY_LIMIT": "64"}, "OPTLIB_SEARCH_QUERY_LIMIT: search_query_limit needs a search_endpoint"),
    ({"OPTLIB_SEARCH_ENDPOINT": "https://example.invalid/v1/search", "OPTLIB_SEARCH_QUERY_LIMIT": "8"},
     "OPTLIB_SEARCH_QUERY_LIMIT: search_query_limit must be an integer between"),
    ({"OPTLIB_SEARCH_QUERY_LIMIT": "many"}, "OPTLIB_SEARCH_QUERY_LIMIT must be an integer"),
    ({"OPTLIB_THINKING": "enabled"}, "OPTLIB_THINKING: The supported thinking option is disabled"),
    ({"OPTLIB_THINKING": "disabled", "OPTLIB_PROTOCOL": "anthropic_messages"},
     "OPTLIB_THINKING, OPTLIB_PROTOCOL: The thinking option is for Chat Completions"),
    ({"OPTLIB_MAX_OUTPUT_TOKENS": "100"}, "OPTLIB_MAX_OUTPUT_TOKENS: max_output_tokens must be"),
    ({"OPTLIB_MAX_OUTPUT_TOKENS": "-1"}, "OPTLIB_MAX_OUTPUT_TOKENS must be an integer"),
    ({"OPTLIB_JSON_MODE": "maybe"}, "OPTLIB_JSON_MODE must be true or false"),
])
def test_an_invalid_environment_provider_names_the_variable_never_the_key(settings, message):
    with pytest.raises(ValueError) as error:
        environment_provider("", {**ENVIRONMENT, **settings})
    assert str(error.value).startswith(message)
    assert "private-test-key" not in str(error.value)


def test_the_default_provider_follows_the_resolution_order(tmp_path, monkeypatch):
    explicit, named, earlier = tmp_path / "explicit.json", tmp_path / "named.json", tmp_path / "earlier.json"
    for path in (explicit, named, earlier):
        path.write_text(json.dumps(connection(model=path.stem)))
    # Nothing configured: no provider, and the message says how to set one.
    assert providers.provider_source() is None
    with pytest.raises(providers.NoProvider, match="set OPTLIB_BASE_URL, OPTLIB_MODEL and OPTLIB_API_KEY"):
        resolve_provider(None, "model-a")
    # The file OPTLIB_CREDENTIALS names, or its earlier name STRATUM_CREDENTIALS.
    monkeypatch.setenv("STRATUM_CREDENTIALS", str(earlier))
    assert resolve_provider(None)["model"] == "earlier"
    monkeypatch.setenv("OPTLIB_CREDENTIALS", str(named))
    assert resolve_provider(None)["model"] == "named"
    # OPTLIB_MODEL alone does not select the environment; it completes the provider that OPTLIB_BASE_URL,
    # OPTLIB_API_KEY or OPTLIB_PROTOCOL selects.
    monkeypatch.setenv("OPTLIB_MODEL", "model-a")
    assert resolve_provider(None)["model"] == "named"
    values = {"OPTLIB_BASE_URL": "https://example.invalid/v1", "OPTLIB_API_KEY": "private-test-key",
              "OPTLIB_PROTOCOL": "chat_completions"}
    for selector in providers.SELECTORS:
        monkeypatch.setenv(selector, values[selector])
        assert providers.provider_source() == providers.FROM_ENVIRONMENT
    assert resolve_provider(None)["model"] == "model-a"
    # An explicit --credentials file comes first.
    assert providers.provider_source(explicit) == explicit and resolve_provider(explicit)["model"] == "explicit"
    for selector in providers.SELECTORS:
        monkeypatch.delenv(selector)
    assert resolve_provider(None)["model"] == "named"


def test_the_environment_provider_keeps_its_key_out_of_public_settings(monkeypatch):
    for name, value in {**ENVIRONMENT, "OPTLIB_SEARCH_ENDPOINT": "https://example.invalid/v1/search"}.items():
        monkeypatch.setenv(name, value)
    provider = resolve_provider(None)
    assert provider["api_key"] == "private-test-key"
    public = public_provider("default", provider)
    assert public["has_api_key"] is True and "api_key" not in public and "search_endpoint" not in public
    assert "private-test-key" not in json.dumps(public)
