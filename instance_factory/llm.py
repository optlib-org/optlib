"""Minimal JSON chat client. Credentials are never copied into run artifacts."""

from __future__ import annotations

import ast
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import requests

from . import codeparts
from .providers import CLI_PROTOCOLS, ENDPOINTS, openai_host, resolve_provider


# A provider whose API includes a web search names it in the connection (search_endpoint, search_query_limit):
# discovery then also searches through the model connection, under its own key. The endpoint takes a JSON query and
# count and returns ranked results (title, URL, snippet, date).
SEARCH_PAUSES = (2.0, 5.0)  # seconds before each new try of a search refused under load


class TruncatedOutput(RuntimeError):
    """The provider stopped at its output limit; the answer is incomplete.

    ``partial`` holds the top-level fields the answer completed before the cut."""

    def __init__(self, message: str, partial: dict | None = None):
        super().__init__(message)
        self.partial = partial or {}


THINKING_TOKENS = 65536  # output limit of a call with thinking: the reasoning and the answer together
THINKING_TIMEOUT = 1800  # seconds to wait for the response of a call with thinking
# A command-line client under a subscription stops at the subscription's usage limit; the call waits for the window
# to reset, trying again every CLI_LIMIT_WAIT seconds for up to CLI_LIMIT_SECONDS.
CLI_LIMIT_WAIT = 900
CLI_LIMIT_SECONDS = 6 * 3600
LIMIT_TEXT = re.compile(r"usage limit|rate limit|limit reached|hit your limit|limit will reset|resets? (?:at|in) ", re.I)
# Keys that would make a command-line client bill an API account instead of using its own login, and the key of the
# provider of the environment, which the client has no use for.
CLI_ENV_DROPPED = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "OPENAI_API_KEY", "CODEX_API_KEY", "OPTLIB_API_KEY")
# Codex features a workflow call never uses: its shell (generated code runs in compute jobs alone), the apps server
# (whose search would bypass the workflow's record of sources) and the rest of its agent tooling.
CODEX_FEATURES_OFF = ("shell_tool", "unified_exec", "apps", "multi_agent", "plugins", "image_generation", "browser_use",
                      "computer_use", "in_app_browser", "view_image", "skill_search", "tool_suggest", "goals", "sleep_tool")
# The calls that may search the web: the research plan and the problem's definition, whose queries and URLs the
# workflow retrieves and records.
SEARCHING_STAGES = ("00_discovery", "01_definition")
RETRYABLE_STATUS = (429, 500, 502, 503, 504, 529)


class Retryable(Exception):
    """A failed exchange worth another attempt."""


class UsageLimit(Exception):
    """The subscription behind a command-line client is at its usage limit."""


class Client:
    def __init__(self, credentials: Path | None, model: str, trace_dir: Path):
        """``credentials`` is a command's --credentials file; None takes the default provider (``resolve_provider``)."""
        self.config = resolve_provider(credentials, model)
        self.key, self.base_url = self.config["api_key"], self.config["base_url"]
        self.model = self.config["model"]
        self.protocol = self.config["protocol"]
        # Per-call reasoning: a Chat Completions provider with a thinking switch (options.thinking), or a reasoning
        # effort that thinking calls send (Anthropic adaptive thinking, OpenAI reasoning models).
        self.effort = self.config["options"].get("effort")
        self.supports_thinking = (self.protocol == "chat_completions" and "thinking" in self.config["options"]) \
            or self.effort is not None
        # OpenAI's Chat Completions caps output with max_completion_tokens; its reasoning models refuse max_tokens.
        self.token_field = "max_completion_tokens" if openai_host(self.base_url) else "max_tokens"
        self.trace_dir = trace_dir
        trace_dir.mkdir(parents=True, exist_ok=True)

    @property
    def can_search(self) -> bool:
        """Whether the connection names a web search in the provider's API (``web_search``)."""
        return bool(self.key and self.config.get("search_endpoint"))

    def web_search(self, query: str, count: int = 8) -> list[dict]:
        """The provider's web results for ``query``: {title, url, date, snippet} each, best first (a title can be a
        passage of the page). The key goes only to the provider's own search endpoint, on its base URL's host, in a
        header."""
        endpoint = self.config.get("search_endpoint")
        if not endpoint or not self.key:
            return []
        body = {"query": query.strip()[:self.config["search_query_limit"]], "count": count}
        for pause in (*SEARCH_PAUSES, None):
            response = requests.post(endpoint, headers={"Authorization": "Bearer " + self.key,
                                                        "Content-Type": "application/json"},
                                     json=body, timeout=(10, 60), allow_redirects=False)
            if response.status_code in (408, 429, 500, 502, 503, 504) and pause is not None:
                time.sleep(pause)
                continue
            if not response.ok:
                raise RuntimeError(f"search HTTP {response.status_code}")  # never the request or its headers
            results = response.json().get("results") or []
            return [{"title": str(item.get("title") or ""), "url": item["url"], "date": item.get("date"),
                     "snippet": str(item.get("snippet") or "")}
                    for item in results if isinstance(item, dict) and isinstance(item.get("url"), str)]
        raise AssertionError("unreachable")

    def _redact(self, value):
        if isinstance(value, str):
            return value.replace(self.key, "[REDACTED]") if self.key else value
        if isinstance(value, dict):
            return {self._redact(k): self._redact(v) for k, v in value.items()}
        if isinstance(value, list):
            return [self._redact(v) for v in value]
        return value

    def _trace(self, filename: str, value) -> None:
        (self.trace_dir / filename).write_text(json.dumps(self._redact(value), ensure_ascii=False, indent=2))

    def call(self, stage: str, system: str, prompt: str, max_tokens: int | None = None, thinking: bool = False) -> dict:
        """One JSON answer. With thinking, the model reasons before it answers (the reasoning is traced) under the
        larger THINKING_TOKENS output limit, which the reasoning shares with the answer."""
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", stage):
            raise ValueError("Invalid API stage name")
        cap = self.config["max_output_tokens"]
        if max_tokens is not None and (type(max_tokens) is not int or max_tokens < 1):
            raise ValueError("max_tokens must be a positive integer")
        if thinking and not self.supports_thinking:
            raise ValueError("This provider has no thinking option")
        limit = THINKING_TOKENS if thinking else min(max_tokens, cap) if max_tokens is not None else cap
        send = (self._cli if self.protocol in CLI_PROTOCOLS else self._http)(stage, system, prompt, limit, thinking)
        for attempt in range(3):
            try:
                finish_reason, content, reasoning, model, usage = send()
                metadata = {"protocol": self.protocol, "model": model, "usage": usage, "finish_reason": finish_reason}
                if finish_reason in {"refusal", "content_filter"}:
                    self._trace(f"{stage}.refused.json", metadata)
                    raise RuntimeError(f"API call {stage} was declined by the provider ({finish_reason})")
                if finish_reason in {"length", "max_tokens", "max_output_tokens", "model_context_window_exceeded"}:
                    text = content if isinstance(content, str) else ""
                    partial = complete_fields(text)
                    self._trace(f"{stage}.truncated.json", {**metadata, "complete_fields": sorted(partial),
                                                            "head": text[:1500], "tail": text[-1500:]})
                    raise TruncatedOutput("LLM output truncated; increase max_tokens or simplify generation. This is an API limit, not a generator error.",
                                          partial=self._redact(partial))
                if not isinstance(content, str):
                    raise ValueError("Provider did not return text")
                try:
                    answer = parse_answer(content)
                except json.JSONDecodeError as exc:
                    self._trace(f"{stage}.invalid_json.json", {**metadata, "error": str(exc),
                                                               "head": content[:1500], "tail": content[-1500:]})
                    raise
                if not isinstance(answer, dict):
                    raise ValueError("Provider must return a JSON object")
                self._trace(f"{stage}.response.json", {**metadata, "answer": answer, **({"reasoning": reasoning} if reasoning else {})})
                return self._redact(answer)
            except (requests.RequestException, Retryable, ValueError, KeyError, IndexError, TypeError) as exc:
                if attempt == 2:
                    raise RuntimeError(f"API call {stage} failed ({type(exc).__name__})") from None
                time.sleep(3 * (attempt + 1))
        raise AssertionError("unreachable")

    def _http(self, stage: str, system: str, prompt: str, limit: int, thinking: bool):
        """The request of an HTTP protocol, traced, and the function that sends it once: (finish reason, text,
        reasoning, model, usage)."""
        headers = {"Content-Type": "application/json"}
        endpoint = self.base_url + ENDPOINTS[self.protocol]
        options = {field: value for field, value in self.config["options"].items() if field != "effort"}
        if self.protocol == "anthropic_messages":
            # Pin a documented version so provider behavior does not silently change.
            headers.update({"x-api-key": self.key, "anthropic-version": "2023-06-01"})
            payload = {"model": self.model, "system": system,
                       "messages": [{"role": "user", "content": prompt}], "max_tokens": limit, **options}
            if thinking:
                payload["thinking"] = {"type": "adaptive", "display": "summarized"}
                payload["output_config"] = {"effort": self.effort}
        else:
            if self.key:
                headers["Authorization"] = "Bearer " + self.key
            if self.protocol == "openai_responses":
                payload = {"model": self.model, "instructions": system, "input": prompt, "max_output_tokens": limit,
                           "store": False, **options}
                if self.config["json_mode"]:
                    payload["text"] = {"format": {"type": "json_object"}}
                if thinking:
                    payload["reasoning"] = {"effort": self.effort}
            else:
                payload = {"model": self.model, "messages": [{"role": "system", "content": system},
                           {"role": "user", "content": prompt}], self.token_field: limit}
                if self.config["json_mode"]:
                    payload["response_format"] = {"type": "json_object"}
                for field, value in options.items():
                    payload[field] = {"type": value} if field == "thinking" else value
                if thinking and "thinking" in options:
                    payload["thinking"] = {"type": "enabled"}
                if thinking and self.effort:
                    payload["reasoning_effort"] = self.effort
        self._trace(f"{stage}.request.json", {"protocol": self.protocol, **payload})

        def send():
            # Redirects could forward custom authentication headers to another
            # origin, especially x-api-key. Require the configured endpoint.
            response = requests.post(endpoint, headers=headers, json=payload,
                                     timeout=(20, THINKING_TIMEOUT if thinking else 600), allow_redirects=False)
            if response.status_code in (429, 500, 502, 503, 504):
                raise requests.RequestException(f"retryable API HTTP {response.status_code}")
            if not response.ok or 300 <= response.status_code < 400:
                # Do not print request objects, headers, or arbitrary provider bodies.
                raise RuntimeError(f"API HTTP {response.status_code}; check the provider endpoint, model and credentials")
            result = response.json()
            if self.protocol == "anthropic_messages":
                blocks = result["content"]
                content = "".join(block["text"] for block in blocks if block.get("type") == "text")
                reasoning = "\n".join(block.get("thinking") or "" for block in blocks
                                      if block.get("type") == "thinking").strip() or None
                return result.get("stop_reason"), content, reasoning, result.get("model", self.model), result.get("usage")
            if self.protocol == "openai_responses":
                if result.get("status") == "failed":
                    raise RuntimeError(f"API call {stage} failed at the provider: "
                                       + str((result.get("error") or {}).get("code") or "no error code"))
                finish_reason = (result.get("incomplete_details") or {}).get("reason") or result.get("status")
                output = result["output"]
                parts = [part for item in output if item.get("type") == "message" for part in item.get("content") or []]
                if any(part.get("type") == "refusal" for part in parts):
                    finish_reason = "refusal"
                content = "".join(part["text"] for part in parts if part.get("type") == "output_text")
                reasoning = "\n".join(summary.get("text") or "" for item in output if item.get("type") == "reasoning"
                                      for summary in item.get("summary") or []).strip() or None
                return finish_reason, content, reasoning, result.get("model", self.model), result.get("usage")
            choice = result["choices"][0]
            finish_reason = "refusal" if choice["message"].get("refusal") else choice.get("finish_reason")
            return (finish_reason, choice["message"]["content"], choice["message"].get("reasoning_content"),
                    result.get("model", self.model), result.get("usage"))

        return send

    def _cli(self, stage: str, system: str, prompt: str, limit: int, thinking: bool):
        """A command-line client under its own login (claude_code: Claude Code's print mode with its tools and
        customizations off and this system prompt; codex_cli: codex exec without its agent tools or user configuration,
        the system prompt leading the message), run in an empty directory, and the function that runs it once. Neither
        client can run a command: an answer is text only, and generated code runs in compute jobs alone. Only Codex's
        research-plan call may search the web. At the subscription's usage limit the run waits for the window to reset.
        Codex keeps its own instructions: in place of them, the system prompt made reviews stricter and long answers
        cost more."""
        executable = shutil.which(CLI_PROTOCOLS[self.protocol])
        if executable is None:
            raise RuntimeError(f"{CLI_PROTOCOLS[self.protocol]} is not on PATH; install it and log in")
        # These clients always reason; a configured effort sets how much on every call.
        effort = self.effort
        self._trace(f"{stage}.request.json", {"protocol": self.protocol, "model": self.model, "effort": effort,
                                              "max_output_tokens": limit, "system": system, "prompt": prompt})
        environment = {key: value for key, value in os.environ.items() if key not in CLI_ENV_DROPPED}

        def run(workdir: Path):
            if self.protocol == "claude_code":
                command = [executable, "-p", "--safe-mode", "--tools", "", "--no-session-persistence",
                           "--output-format", "json", "--model", self.model, "--system-prompt", system,
                           *(["--effort", effort] if effort else [])]
                done = subprocess.run(command, input=prompt, capture_output=True, text=True, cwd=workdir,
                                      env={**environment, "CLAUDE_CODE_MAX_OUTPUT_TOKENS": str(limit)},
                                      timeout=THINKING_TIMEOUT if thinking else 600)
                return claude_code_result(done, self.model)
            output = workdir / "answer.txt"
            command = [executable, "exec", "--model", self.model, "--sandbox", "read-only", "--skip-git-repo-check",
                       "--ephemeral", "--ignore-user-config", "--ignore-rules", "--json", "--color", "never",
                       *(part for feature in CODEX_FEATURES_OFF for part in ("--disable", feature)),
                       *([] if stage.startswith(SEARCHING_STAGES) else ["-c", 'web_search="disabled"']),
                       "--cd", str(workdir), "--output-last-message", str(output),
                       *(["-c", f'model_reasoning_effort="{effort}"'] if effort else []), "-"]
            done = subprocess.run(command, input=system + "\n\n" + prompt, capture_output=True, text=True,
                                  cwd=workdir, env=environment, timeout=THINKING_TIMEOUT if thinking else 600)
            return codex_result(done, output, self.model)

        def send():
            waited = 0
            while True:
                try:
                    with tempfile.TemporaryDirectory(prefix="optlib-cli-") as workdir:
                        return run(Path(workdir))
                except subprocess.TimeoutExpired:
                    raise Retryable("the command-line client timed out") from None
                except UsageLimit as limit:
                    if waited >= CLI_LIMIT_SECONDS:
                        raise RuntimeError(f"API call {stage}: the subscription stayed at its usage limit for "
                                           f"{waited // 3600} h ({str(limit)[:200]})") from None
                    self._trace(f"{stage}.waiting.json", {"protocol": self.protocol, "message": str(limit)[:500],
                                                          "waited_seconds": waited})
                    time.sleep(CLI_LIMIT_WAIT)
                    waited += CLI_LIMIT_WAIT

        return send


def claude_code_result(done: subprocess.CompletedProcess, model: str):
    """(finish reason, text, reasoning, model, usage) of one ``claude -p --output-format json`` run."""
    try:
        result = json.loads(done.stdout)
    except json.JSONDecodeError:
        raise Retryable(f"claude exited with {done.returncode} without a JSON result") from None
    if result.get("is_error"):
        text = str(result.get("result") or result.get("subtype") or "")
        if LIMIT_TEXT.search(text):
            raise UsageLimit(text)
        if result.get("api_error_status") in RETRYABLE_STATUS or result.get("subtype") == "error_during_execution":
            raise Retryable(text[:300])
        raise RuntimeError("Claude Code call failed: " + text[:300])
    raw = result.get("usage") or {}
    read, written = raw.get("cache_read_input_tokens") or 0, raw.get("cache_creation_input_tokens") or 0
    usage = {"input_tokens": (raw.get("input_tokens") or 0) + read + written, "output_tokens": raw.get("output_tokens"),
             "cache_read_input_tokens": read, "cache_creation_input_tokens": written,
             "thinking_tokens": (raw.get("output_tokens_details") or {}).get("thinking_tokens")}
    # usage is the answering model's; Claude Code also makes small calls of its own (a Haiku model), kept apart.
    models = {name: item for name, item in (result.get("modelUsage") or {}).items() if isinstance(item, dict)}
    used = next((name for name, item in models.items() if item.get("outputTokens") == raw.get("output_tokens")
                 and item.get("inputTokens") == raw.get("input_tokens")), model)
    others = {name: {"input_tokens": (item.get("inputTokens") or 0) + (item.get("cacheReadInputTokens") or 0)
                     + (item.get("cacheCreationInputTokens") or 0), "output_tokens": item.get("outputTokens")}
              for name, item in models.items() if name != used}
    if others:
        usage["other_models"] = others
    return result.get("stop_reason"), result.get("result"), None, used, usage


def codex_result(done: subprocess.CompletedProcess, output: Path, model: str):
    """(finish reason, text, reasoning, model, usage) of one ``codex exec --json`` run."""
    events = []
    for line in done.stdout.splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(event, dict):
            events.append(event)
    failure = next((event for event in events if event.get("type") in ("turn.failed", "error")), None)
    if failure is not None:
        text = str((failure.get("error") or {}).get("message") or failure.get("message") or "")
        if LIMIT_TEXT.search(text):
            raise UsageLimit(text)
        try:  # an API error the client passes on as JSON: a request the API rejects fails again unchanged
            error = json.loads(text)
        except json.JSONDecodeError:
            error = None
        if isinstance(error, dict) and isinstance(error.get("status"), int) and 400 <= error["status"] < 500 \
                and error["status"] != 429:
            raise RuntimeError("Codex call failed: " + str((error.get("error") or {}).get("message") or text)[:300])
        raise Retryable(text[:300])
    content = output.read_text() if output.is_file() else ""
    if done.returncode != 0 or not content.strip():
        raise Retryable(f"codex exited with {done.returncode} without a final message")
    usage = next((event["usage"] for event in reversed(events) if isinstance(event.get("usage"), dict)), None)
    return "completed", content, None, model, usage


def parse_answer(content: str):
    """The JSON value of a model answer. Code fences and text around the outermost object are ignored, and raw
    control characters inside strings (unescaped newlines and tabs in code) are accepted."""
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", content.strip())
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError as error:
        start, end = cleaned.find("{"), cleaned.rfind("}")
        for text in (cleaned, cleaned[start:end + 1] if 0 <= start < end else None):
            if text is not None:
                try:
                    return json.loads(text, strict=False)
                except json.JSONDecodeError:
                    pass
        raise error


def complete_fields(content: str) -> dict:
    """The top-level fields of a JSON object cut off at the output limit whose values were completed before the
    cut. A value counts as complete when the comma or brace after it was written."""
    text = re.sub(r"^```(?:json)?\s*", "", content.strip())
    if not text.startswith("{"):
        return {}
    decoder, space = json.JSONDecoder(strict=False), re.compile(r"\s*")
    fields, index = {}, 1
    try:
        while True:
            index = space.match(text, index).end()
            name, index = decoder.raw_decode(text, index)
            index = space.match(text, index).end()
            if not isinstance(name, str) or text[index:index + 1] != ":":
                return fields
            value, index = decoder.raw_decode(text, space.match(text, index + 1).end())
            index = space.match(text, index).end()
            if text[index:index + 1] not in (",", "}"):
                return fields
            fields[name] = value
            if text[index] == "}":
                return fields
            index += 1
    except json.JSONDecodeError:
        return fields


OPERATORS = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/"}


def alias_mutations(code: str) -> list[str]:
    """In-place updates of names that alias an existing model object inside build_model.

    ``lhs = y[i]; lhs += s`` mutates the PySCIPOpt variable ``y[i]`` itself, so every
    later constraint and the objective that use ``y[i]`` silently gain ``s``.
    """
    tree = ast.parse(code)
    functions = {node.name: node for node in tree.body if isinstance(node, ast.FunctionDef)}
    try:
        reachable, _ = codeparts.closure(code, "build_model")
    except ValueError:
        return []
    problems = []
    for name in reachable:
        events = []
        for node in ast.walk(functions[name]):
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                events.append((node.lineno, node.col_offset, "assign", node.targets[0].id,
                               isinstance(node.value, (ast.Name, ast.Subscript, ast.Attribute))))
            elif isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name):
                events.append((node.lineno, node.col_offset, "update", node.target.id, OPERATORS.get(type(node.op), "?")))
        aliases = {}
        for line, _, kind, variable, detail in sorted(events):
            if kind == "assign":
                if detail:
                    aliases[variable] = line
                else:
                    aliases.pop(variable, None)
            elif variable in aliases:
                problems.append(
                    f"Line {line}: `{variable} {detail}= ...` in {name} modifies `{variable}`, which line {aliases[variable]} "
                    f"assigned an existing variable or stored expression. In PySCIPOpt this mutates that object, so every "
                    f"later constraint and objective term using it changes too. Write `{variable} = {variable} {detail} ...` "
                    f"or build the expression with quicksum.")
                aliases.pop(variable)
    return problems


def _describe(node: ast.stmt, code: str) -> str:
    snippet = (ast.get_source_segment(code, node) or "").splitlines()[0][:80]
    hints = {ast.Try: "remove the try/except and import allowed modules directly; they are installed",
             ast.If: "remove module-level conditionals such as `if __name__ == '__main__':`; the harness calls the functions",
             ast.ClassDef: "replace the class with functions and plain dicts",
             ast.For: "move loops into functions", ast.While: "move loops into functions",
             ast.With: "remove the with-block; no files or contexts are allowed"}
    hint = next((text for kind, text in hints.items() if isinstance(node, kind)), "move this code into a function")
    return f"line {node.lineno} `{snippet}` ({type(node).__name__}): {hint}"


SEED_NAMES = {"seed", "random_seed", "rng_seed", "random_state", "seed_value", "base_seed"}


def _profile_seed(node) -> bool:
    """profile['seed'] or profile.get('seed', ...): the seed must come from the function argument."""
    def is_profile(value):
        return isinstance(value, ast.Name) and value.id == "profile"

    def is_seed(value):
        return isinstance(value, ast.Constant) and isinstance(value.value, str) and value.value.lower() in SEED_NAMES

    if isinstance(node, ast.Subscript) and is_profile(node.value):
        return is_seed(node.slice)
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in {"get", "pop", "setdefault"}
            and is_profile(node.func.value) and node.args):
        return is_seed(node.args[0])
    return False


SOLUTION_FUNCTIONS = ("solution_from_model", "model_from_solution")
CHECKER_FUNCTIONS = ("check_solution", "solution_objective", "random_solutions")  # the problem checker's


def audit_code(code: str, required: tuple[str, ...] = ("generate_data", "build_model"),
               schema: list[dict] | None = None, families: dict | None = None, data_fields: bool = False,
               solution: bool = False) -> None:
    """Conservative accidental-I/O guard; the compute job adds an OS-level sandbox.

    With a parameter ``schema``, generate_data must also use every declared parameter it can be given; with declared
    ``families``, the literal name starts in the module must cover every declared family; with ``data_fields``, a
    DATA_FIELDS the module defines must be a non-empty literal dict of strings; with ``solution``, the module must
    define SOLUTION_FIELDS in that form and the functions that translate between model and problem solutions.
    """
    if solution:
        required = (*required, *(name for name in SOLUTION_FUNCTIONS if name not in required))
    tree = ast.parse(code)
    # ast.parse accepts some invalid programs ('break' outside a loop, 'return' outside a function);
    # compiling (without executing) reports them before any compute job.
    compile(tree, "generator.py", "exec")
    allowed = {"math", "random", "numpy", "pyscipopt", "typing", "collections", "itertools", "heapq", "bisect"}
    forbidden = {"eval", "exec", "compile", "open", "input", "__import__", "getattr", "setattr",
                 "delattr", "globals", "locals", "vars", "breakpoint"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] not in allowed:
                    raise ValueError(f"Disallowed generated import: {alias.name} (line {node.lineno}); allowed: {', '.join(sorted(allowed))}")
        if isinstance(node, ast.ImportFrom):
            if node.level or not node.module or node.module.split(".")[0] not in allowed:
                raise ValueError(f"Disallowed generated import: {node.module} (line {node.lineno}); allowed: {', '.join(sorted(allowed))}")
        if isinstance(node, ast.Name) and node.id in forbidden:
            raise ValueError(f"Disallowed generated operation: {node.id}")
        if _profile_seed(node):
            raise ValueError(f"generate_data reads a random seed from profile (line {node.lineno}); the profile never "
                             "contains the seed. Seed every random generator from the seed argument only, e.g. "
                             "rng = random.Random(seed), and do not declare a seed parameter")
        if isinstance(node, ast.Attribute) and (node.attr.startswith("__") or node.attr in {
            "load", "save", "savez", "loadtxt", "savetxt", "fromfile", "tofile", "memmap",
            "readProblem", "writeProblem", "optimize", "readParams", "writeParams", "redirectOutput",
        }):
            raise ValueError(f"Disallowed generated attribute: {node.attr}")
    names = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
    if not set(required).issubset(names):
        raise ValueError("Generated module needs " + " and ".join(
            {"generate_data": "generate_data(seed, profile)", "build_model": "build_model(data)",
             "solution_from_model": "solution_from_model(data, values)",
             "model_from_solution": "model_from_solution(data, solution)"}.get(name, name) for name in required))
    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            if node.decorator_list:
                raise ValueError("Generated functions must not have decorators")
            for value in [*node.args.defaults, *(v for v in node.args.kw_defaults if v is not None)]:
                try:
                    ast.literal_eval(value)
                except (ValueError, TypeError):
                    raise ValueError("Generated function defaults must be literal constants") from None
        if not isinstance(node, (ast.Import, ast.ImportFrom, ast.FunctionDef, ast.Assign, ast.AnnAssign,
                                 ast.Expr)):
            raise ValueError("Generated module may only define imports, constants, and functions; found "
                             + _describe(node, code))
        if isinstance(node, ast.Expr) and not isinstance(node.value, ast.Constant):
            raise ValueError("Generated code must not execute at module import; found " + _describe(node, code))
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            try:
                ast.literal_eval(node.value)
            except (ValueError, TypeError):
                raise ValueError("Top-level generated assignments must be literal constants; found "
                                 + _describe(node, code).replace("move this code into a function", "compute it inside a function")) from None
    if "build_model" in required:
        problems = alias_mutations(code)
        if problems:
            raise ValueError("Unsafe in-place expression update: " + " ".join(problems[:5]))
    from .lint import family_findings, findings, parameter_findings
    problems = findings(code, tree)
    unused = parameter_findings(tree, schema) if schema is not None and "generate_data" in required else []
    unnamed = family_findings(tree, families) if families else []
    undescribed = _data_fields_finding(tree) if data_fields else None
    if solution:
        unsolved = _data_fields_finding(tree, "SOLUTION_FIELDS", present=True)
        undescribed = " ".join(item for item in (undescribed, unsolved) if item) or None
    if problems or unused or unnamed or undescribed:
        raise ValueError(" ".join((["Static checks found likely run-time errors: " + " ".join(problems)] if problems else [])
                                  + (["Static checks found declared parameters that change nothing: " + " ".join(unused)]
                                     if unused else [])
                                  + (["Static checks found declared families with no matching names: " + " ".join(unnamed)]
                                     if unnamed else [])
                                  + ([undescribed] if undescribed else [])))


def _data_fields_finding(tree: ast.Module, name: str = "DATA_FIELDS", present: bool = False) -> str | None:
    """Why the module's ``name`` is malformed, or None when it is a non-empty dict of strings (or absent, unless it must
    be ``present``)."""
    for node in tree.body:
        targets = node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, ast.AnnAssign) else []
        if any(isinstance(target, ast.Name) and target.id == name for target in targets):
            try:
                value = ast.literal_eval(node.value)
            except (ValueError, TypeError):
                value = None
            if (isinstance(value, dict) and value and all(isinstance(key, str) and isinstance(text, str) and text.strip()
                                                          for key, text in value.items())):
                return None
            return (f"{name} must be a non-empty literal dict mapping each "
                    f"{'data' if name == 'DATA_FIELDS' else 'solution'} key to a one-line description (line {node.lineno}).")
    if present:
        return (f"The module must define {name}: a non-empty literal dict mapping each key of a solution of the problem to "
                "a one-line description.")
    return None  # a module without DATA_FIELDS is reported by the compute job (data_fields in results.json)
