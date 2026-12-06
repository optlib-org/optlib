"""Problem intake shared by the CLI and authenticated product API."""

from __future__ import annotations

import ipaddress
import json
import re
from urllib.parse import urlsplit, urlunsplit


def public_url(value: str) -> str:
    if not isinstance(value, str) or len(value) > 2048:
        raise ValueError("Source URLs must be strings of at most 2048 characters")
    value = value.strip()
    parsed = urlsplit(value)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("Sources must use public HTTP(S) URLs without embedded credentials")
    host = parsed.hostname.lower().rstrip(".")
    if host == "localhost" or host.endswith((".localhost", ".local", ".internal")) or "." not in host:
        raise ValueError("Source URLs must refer to public hosts")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        address = None
    if address is not None and not address.is_global:
        raise ValueError("Source URLs cannot refer to private or reserved addresses")
    try:
        if parsed.port not in {None, 80, 443}:
            raise ValueError("Source URLs must use port 80 or 443")
    except ValueError:
        raise ValueError("Source URLs must use port 80 or 443") from None
    if any(ord(char) < 33 for char in value):
        raise ValueError("Source URLs cannot contain whitespace or control characters")
    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, parsed.query, ""))


def validate_problem(value: dict) -> dict:
    allowed = {"title", "description", "source_urls", "data_requirements", "allow_synthetic_data", "parameters", "miplib_instance"}
    if not isinstance(value, dict) or set(value) - allowed:
        raise ValueError("Problem must be an object with supported task fields")
    result = {}
    for name, default, maximum in (("title", "Custom problem", 120), ("description", "", 16000),
                                   ("data_requirements", "", 16000)):
        text = value.get(name, default)
        if not isinstance(text, str) or len(text) > maximum or "\x00" in text:
            raise ValueError(f"{name} must be text of at most {maximum} characters")
        result[name] = text.strip()
    if not result["description"]:
        raise ValueError("A problem description, MIPLIB instance name, or paper URL is required")
    sources = value.get("source_urls", [])
    if not isinstance(sources, list) or len(sources) > 8:
        raise ValueError("Provide at most eight source URLs")
    result["source_urls"] = list(dict.fromkeys(public_url(url) for url in sources))
    synthetic = value.get("allow_synthetic_data", True)
    if type(synthetic) is not bool:
        raise ValueError("allow_synthetic_data must be boolean")
    result["allow_synthetic_data"] = synthetic
    parameters = value.get("parameters", {})
    if not isinstance(parameters, dict):
        raise ValueError("parameters must be a JSON object")
    try:
        serialized = json.dumps(parameters, allow_nan=False)
    except (ValueError, TypeError, RecursionError):
        raise ValueError("parameters must contain finite JSON values") from None
    if len(serialized.encode()) > 16384:
        raise ValueError("parameters must fit within 16 KB")
    result["parameters"] = json.loads(serialized)
    instance = value.get("miplib_instance")
    if instance is not None:
        if not isinstance(instance, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}", instance):
            raise ValueError("miplib_instance must be a valid instance identifier")
        result["miplib_instance"] = instance
    return result
