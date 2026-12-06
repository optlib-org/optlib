"""Validated model connection settings; secrets are confined to private files and the environment.

A command's model provider is, in this order: the provider file its ``--credentials`` names; else the provider of the
environment variables (``ENVIRONMENT``) when ``OPTLIB_BASE_URL``, ``OPTLIB_API_KEY`` or ``OPTLIB_PROTOCOL`` is set;
else the provider file ``OPTLIB_CREDENTIALS`` names (``machine.credentials``); else none (``resolve_provider``). The
web service's ``default`` provider follows the same order.
"""

from __future__ import annotations

import json
import math
import os
import re
from pathlib import Path
from urllib.parse import urlsplit

from . import machine

# Each protocol and the operation path the client appends to the base URL.
ENDPOINTS = {"chat_completions": "/chat/completions", "anthropic_messages": "/messages", "openai_responses": "/responses"}
# Protocols that run a vendor's own command-line client under its login (a Claude or ChatGPT subscription) instead
# of calling an API with a key; each maps to its executable.
CLI_PROTOCOLS = {"claude_code": "claude", "codex_cli": "codex"}
PROTOCOLS = set(ENDPOINTS) | set(CLI_PROTOCOLS)
PUBLIC_FIELDS = ("name", "protocol", "base_url", "model", "max_output_tokens", "json_mode", "allow_no_auth")
# Reasoning effort for the calls the workflow asks to think (implementation and repair): Anthropic adaptive thinking's
# output_config.effort, OpenAI's reasoning effort. Each model accepts its own subset.
EFFORTS = ("none", "minimal", "low", "medium", "high", "xhigh", "max")
# The model comes from the provider file, else from the run's configuration or --model; nothing chooses one.
NO_MODEL = "The provider file names no model: add a model to it, or name one with --model"
# A web search in the provider's own API, which discovery asks beside the keyless indexes, under the connection's key
# (llm.Client.web_search): ``search_endpoint``, an address on the base URL's host, and ``search_query_limit``, the
# characters a query holds there (SEARCH_QUERY_LIMIT unless set).
SEARCH_FIELDS = ("search_endpoint", "search_query_limit")
SEARCH_QUERY_LIMIT = 128
# The quoted assignments an assignment file may hold: the connection, the default of the endpoint's thinking switch
# (options.thinking) and the provider's search endpoint.
ASSIGNMENTS = ("api_key", "base_url", "model", "thinking", "search_endpoint")
# The provider of the environment: each variable and the setting of a JSON provider file it holds (OPTLIB_THINKING is
# options.thinking). These variables have no earlier STRATUM_ name.
ENVIRONMENT = {"OPTLIB_PROTOCOL": "protocol", "OPTLIB_BASE_URL": "base_url", "OPTLIB_MODEL": "model",
               "OPTLIB_API_KEY": "api_key", "OPTLIB_SEARCH_ENDPOINT": "search_endpoint",
               "OPTLIB_SEARCH_QUERY_LIMIT": "search_query_limit", "OPTLIB_THINKING": "thinking",
               "OPTLIB_MAX_OUTPUT_TOKENS": "max_output_tokens", "OPTLIB_JSON_MODE": "json_mode"}
VARIABLES = {field: variable for variable, field in ENVIRONMENT.items()}
# Any of these, set, makes the environment's provider the default over the file OPTLIB_CREDENTIALS names.
SELECTORS = ("OPTLIB_BASE_URL", "OPTLIB_API_KEY", "OPTLIB_PROTOCOL")
FROM_ENVIRONMENT = "environment"  # provider_source's answer when the environment holds the provider
NO_PROVIDER = ("No model provider: set OPTLIB_BASE_URL, OPTLIB_MODEL and OPTLIB_API_KEY (OPTLIB_PROTOCOL and "
               "OPTLIB_MODEL for claude_code or codex_cli), or name a provider file with --credentials or "
               "OPTLIB_CREDENTIALS")


class ProviderError(ValueError):
    """An invalid provider setting; ``fields`` are the settings it concerns, which a provider of the environment
    reports as their variables."""

    def __init__(self, message: str, *fields: str):
        super().__init__(message)
        self.fields = fields


class NoProvider(ValueError):
    """No provider file is named and the environment holds no provider."""


def _cli_provider(value: dict, protocol: str, name: str, model: str) -> dict:
    """A command-line client under its own login: no endpoint or key; effort is its only option."""
    given = [key for key in ("base_url", "api_key", "allow_no_auth", *SEARCH_FIELDS) if value.get(key)]
    if given:
        raise ProviderError("A command-line protocol uses the client's own login: leave base_url, api_key and "
                            "search_endpoint empty", *given)
    max_tokens = value.get("max_output_tokens", 12000)
    if type(max_tokens) is not int or not 256 <= max_tokens <= 32768:
        raise ProviderError("max_output_tokens must be an integer between 256 and 32768", "max_output_tokens")
    options = value.get("options", {})
    if not isinstance(options, dict) or set(options) - {"effort"}:
        raise ProviderError("A command-line protocol takes only the effort option", *_option_fields(options))
    # Each client checks its own levels (Codex models add their own, such as ultra).
    if "effort" in options and not (isinstance(options["effort"], str) and re.fullmatch(r"[a-z][a-z-]{0,19}", options["effort"])):
        raise ProviderError("effort must be a reasoning level name such as low, medium or high", "options")
    return {"name": name, "protocol": protocol, "base_url": "", "model": model, "api_key": "",
            "max_output_tokens": max_tokens, "json_mode": False, "allow_no_auth": False, "options": dict(options)}


def openai_host(base_url: str) -> bool:
    """OpenAI's own API (or Azure OpenAI), whose Chat Completions takes max_completion_tokens."""
    host = urlsplit(base_url).hostname or ""
    return host == "api.openai.com" or host.endswith(".openai.azure.com")


def _option_fields(options) -> tuple[str, ...]:
    """The settings an invalid ``options`` concerns: also ``thinking`` when it holds one, which the environment sets."""
    return ("options", "thinking") if isinstance(options, dict) and "thinking" in options else ("options",)


def _text(value, label: str, maximum: int, field: str) -> str:
    if (not isinstance(value, str) or not value.strip() or len(value) > maximum
            or any(ord(c) < 32 or ord(c) == 127 for c in value)):
        raise ProviderError(f"{label} must contain 1–{maximum} printable characters", field)
    return value.strip()


def _search(value: dict, base_url: str) -> dict:
    """The provider's search settings, empty without an endpoint. The endpoint receives the connection's key, so it
    must share the base URL's scheme, host and port, and has no query or fragment."""
    endpoint, limit = value.get("search_endpoint"), value.get("search_query_limit")
    if endpoint is None:
        if limit is not None:
            raise ProviderError("search_query_limit needs a search_endpoint", "search_query_limit")
        return {}
    endpoint = _text(endpoint, "Search endpoint", 2048, "search_endpoint")
    parsed, base = urlsplit(endpoint), urlsplit(base_url)
    try:
        same = (parsed.scheme, parsed.hostname, parsed.port) == (base.scheme, base.hostname, base.port)
    except ValueError:
        same = False
    if (not same or parsed.username is not None or parsed.password is not None or parsed.query or parsed.fragment
            or "?" in endpoint or "#" in endpoint or "\\" in endpoint or any(c.isspace() for c in endpoint)):
        raise ProviderError("The search endpoint must be an address on the base URL's host, without query or fragment",
                            "search_endpoint")
    limit = SEARCH_QUERY_LIMIT if limit is None else limit
    if type(limit) is not int or not 16 <= limit <= 4096:
        raise ProviderError("search_query_limit must be an integer between 16 and 4096", "search_query_limit")
    return {"search_endpoint": endpoint, "search_query_limit": limit}


def validate_provider(value: dict) -> dict:
    """Normalize a connection without interpolating private values into errors."""
    if not isinstance(value, dict):
        raise ValueError("Expected a provider JSON object")
    if set(value) - {*PUBLIC_FIELDS, *SEARCH_FIELDS, "api_key", "options"}:
        raise ValueError("Unsupported provider settings")
    protocol = value.get("protocol", "chat_completions")
    if not isinstance(protocol, str) or protocol not in PROTOCOLS:
        raise ProviderError("Protocol must be one of " + ", ".join(sorted(PROTOCOLS)), "protocol")
    name = _text(value.get("name", "Custom provider"), "Name", 80, "name")
    model = _text(value.get("model"), "Model", 160, "model")
    if protocol in CLI_PROTOCOLS:
        return _cli_provider(value, protocol, name, model)
    base_url = _text(value.get("base_url"), "Base URL", 2048, "base_url").rstrip("/")
    try:
        parsed = urlsplit(base_url)
        local = parsed.hostname in {"localhost", "127.0.0.1"}
        if (not parsed.hostname or parsed.username is not None or parsed.password is not None
                or parsed.query or parsed.fragment or "?" in base_url or "#" in base_url
                or "\\" in base_url or any(c.isspace() for c in base_url)
                or parsed.scheme not in {"http", "https"}
                or (parsed.scheme == "http" and not local)
                or (parsed.port is not None and not 1 <= parsed.port <= 65535)):
            raise ValueError
    except ValueError:
        raise ProviderError("Base URL must use HTTPS without credentials, query or fragment; HTTP is allowed only on "
                            "localhost", "base_url") from None
    if parsed.path.endswith(tuple(ENDPOINTS.values())):
        raise ProviderError("Use an API base URL, without the /chat/completions, /messages or /responses endpoint",
                            "base_url")
    allow_no_auth = value.get("allow_no_auth", False)
    json_mode = value.get("json_mode", protocol != "anthropic_messages")
    if type(allow_no_auth) is not bool or type(json_mode) is not bool:
        raise ProviderError("allow_no_auth and json_mode must be booleans",
                            *(key for key, item in (("allow_no_auth", allow_no_auth), ("json_mode", json_mode))
                              if type(item) is not bool))
    if allow_no_auth and not (local and protocol == "chat_completions"):
        raise ProviderError("No-auth mode is available only for a local chat-completions endpoint", "allow_no_auth")
    api_key = value.get("api_key", "")
    if (not isinstance(api_key, str) or len(api_key) > 4096 or not api_key.isascii()
            or any(ord(c) < 33 or ord(c) > 126 for c in api_key)):
        raise ProviderError("API key must contain at most 4096 non-space ASCII characters", "api_key")
    if not api_key and not allow_no_auth:
        raise ProviderError("An API key is required for this provider", "api_key")
    max_tokens = value.get("max_output_tokens", 12000)
    if type(max_tokens) is not int or not 256 <= max_tokens <= 32768:
        raise ProviderError("max_output_tokens must be an integer between 256 and 32768", "max_output_tokens")
    options = value.get("options", {})
    if not isinstance(options, dict) or set(options) - {"temperature", "top_p", "thinking", "effort"}:
        raise ProviderError("Options may contain only temperature, top_p, thinking and effort", "options")
    for field in ("temperature", "top_p"):
        if field in options:
            item = options[field]
            maximum = 2 if field == "temperature" and protocol != "anthropic_messages" else 1
            if (type(item) not in {int, float} or not math.isfinite(item) or not 0 <= item <= maximum):
                raise ProviderError(f"{field} is outside the supported range", "options")
    if "thinking" in options and options["thinking"] != "disabled":
        raise ProviderError("The supported thinking option is disabled", "thinking")
    if "thinking" in options and protocol != "chat_completions":
        raise ProviderError("The thinking option is for Chat Completions endpoints; set effort for Anthropic or OpenAI "
                            "reasoning", "thinking", "protocol")
    if "effort" in options and options["effort"] not in EFFORTS:
        raise ProviderError("effort must be one of " + ", ".join(EFFORTS), "options")
    search = _search(value, base_url)
    # These fields are not secret. Refuse accidental pasting of the secret into them.
    public = {"name": name, "model": model, "base_url": base_url, "search_endpoint": search.get("search_endpoint", "")}
    pasted = [field for field, item in public.items() if api_key and api_key in item]
    if pasted:
        raise ProviderError("Do not include the API key in public provider settings", *pasted)
    return {"name": name, "protocol": protocol, "base_url": base_url, "model": model,
            "api_key": api_key, "max_output_tokens": max_tokens, "json_mode": json_mode,
            "allow_no_auth": allow_no_auth, "options": dict(options), **search}


def load_provider(path: Path, default_model: str = "") -> dict:
    """Read JSON or the original quoted assignment file without executing code. The file's model comes first, then
    ``default_model`` (the configuration's model or --model); without either the provider is refused. An assignment
    file is a Chat Completions connection: quoted ``api_key`` and ``base_url``, and optionally ``model``, ``thinking``
    (``"disabled"``: the endpoint has a thinking switch, off by default, which implementation and repair calls turn
    on) and ``search_endpoint`` (the provider's web search, with the default query limit)."""
    text = Path(path).read_text()
    if text.lstrip().startswith("{"):
        try:
            value = json.loads(text)
        except ValueError:
            raise ValueError("Invalid provider JSON file") from None
        if not isinstance(value, dict):
            raise ValueError("Expected a provider JSON object")
        value = dict(value)
        value.setdefault("model", default_model)
        if not value["model"]:
            raise ValueError(NO_MODEL)
        return validate_provider(value)
    values = {}
    for name in ASSIGNMENTS:
        match = re.search(rf"^\s*{name}\s*[:=]\s*(['\"])(.*?)\1", text, re.M)
        if match:
            values[name] = match.group(2)
    if not values.get("api_key") or not values.get("base_url"):
        raise ValueError("Credential file must contain quoted api_key and base_url assignments")
    options = {"thinking": values.pop("thinking")} if "thinking" in values else {}
    values.setdefault("model", default_model)
    if not values["model"]:
        raise ValueError(NO_MODEL)
    values.update({"name": "Default provider", "protocol": "chat_completions", "options": options})
    return validate_provider(values)


def environment_selected(environ=None) -> bool:
    """Whether the environment holds the default provider: OPTLIB_BASE_URL, OPTLIB_API_KEY or OPTLIB_PROTOCOL is set."""
    environ = os.environ if environ is None else environ
    return any(environ.get(name, "").strip() for name in SELECTORS)


def _integer(variable: str, text: str) -> int:
    if not re.fullmatch(r"[0-9]{1,9}", text):
        raise ValueError(f"{variable} must be an integer")
    return int(text)


def _boolean(variable: str, text: str) -> bool:
    if text.lower() in ("true", "1"):
        return True
    if text.lower() in ("false", "0"):
        return False
    raise ValueError(f"{variable} must be true or false")


def environment_provider(default_model: str = "", environ=None) -> dict:
    """The provider the ``ENVIRONMENT`` variables hold, validated as a provider file is. The model is OPTLIB_MODEL, else
    ``default_model`` (the configuration's model or --model). An error names the variables it concerns, never a value."""
    environ = os.environ if environ is None else environ
    value: dict = {"name": "Default provider"}
    for variable, field in ENVIRONMENT.items():
        text = environ.get(variable, "").strip()
        if not text:
            continue
        if field in ("max_output_tokens", "search_query_limit"):
            value[field] = _integer(variable, text)
        elif field == "json_mode":
            value[field] = _boolean(variable, text)
        elif field == "thinking":
            value["options"] = {"thinking": text}
        else:
            value[field] = text
    value.setdefault("model", default_model)
    if not value["model"]:
        raise ValueError("OPTLIB_MODEL is not set: set it to the model ID, or name a model with --model")
    try:
        return validate_provider(value)
    except ProviderError as error:
        variables = [VARIABLES[field] for field in error.fields if field in VARIABLES]
        if not variables:
            raise ValueError(f"The provider of the environment variables is invalid: {error}") from None
        if len(variables) == 1 and not environ.get(variables[0], "").strip():
            raise ValueError(f"{variables[0]} is not set: {error}") from None
        raise ValueError(f"{', '.join(variables)}: {error}") from None


def provider_source(path: Path | None = None) -> Path | str | None:
    """Where a command's provider comes from: the file ``path`` (its ``--credentials``); else ``FROM_ENVIRONMENT`` when
    the environment holds a provider; else the file ``OPTLIB_CREDENTIALS`` names; else None."""
    if path is not None:
        return Path(path)
    if environment_selected():
        return FROM_ENVIRONMENT
    return machine.credentials()


def resolve_provider(path: Path | None = None, default_model: str = "") -> dict:
    """The provider of a command whose ``--credentials`` is ``path`` (None when not given), from the source
    ``provider_source`` names; ``NoProvider`` when there is none."""
    source = provider_source(path)
    if source is None:
        raise NoProvider(NO_PROVIDER)
    if source == FROM_ENVIRONMENT:
        return environment_provider(default_model)
    return load_provider(source, default_model)


def public_provider(provider_id: str, config: dict) -> dict:
    return {"id": provider_id, **{key: config[key] for key in PUBLIC_FIELDS},
            "has_api_key": bool(config["api_key"])}
