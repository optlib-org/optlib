"""Local product API and static dashboard for the instance workflow.

The HTTP process only orchestrates work. Generation and solver validation run in
compute jobs on the configured backend (local processes with a CPU cap, or Slurm). Credentials, traces, and filesystem paths are
never part of the public API. Bind this service to loopback and use SSH forwarding.
"""

from __future__ import annotations

import copy
import ast
import datetime as dt
import fcntl
import gzip
import hashlib
import hmac
import io
import json
import math
import mimetypes
import os
from pathlib import Path
import re
import secrets
import shutil
import signal
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.cookies import SimpleCookie, CookieError
from urllib.parse import parse_qs, unquote, urlsplit
import uuid
import zipfile

from . import compute, flow, library, machine, parameters, site, version
from .providers import ENVIRONMENT, FROM_ENVIRONMENT, NoProvider, load_provider, provider_source, public_provider, \
    resolve_provider, validate_provider
from .problem import validate_problem

ROOT = Path(__file__).resolve().parents[1]
TERMINAL = {"complete", "failed", "cancelled", "interrupted"}
# The published page of an accepted run (publish/site): the record, the nonzero patterns and the generator folder.
PUBLISHED_ARTIFACTS = {"entry.json", "patterns.json", "library.zip"}
ARTIFACTS = {"model.mps", "model.mps.gz", "data.json", "solution.json", "manifest.json",
             "generator.py", "summary.json", "bundle.zip", "task.json", "problem.json",
             "discovery.json", "source_registry.json", "specification.json", "final_recipe.json", "review.json",
             "review_feedback.json", *PUBLISHED_ARTIFACTS}
PROVENANCE_ARTIFACTS = {"task.json", "problem.json", "discovery.json", "source_registry.json",
                        "specification.json", "final_recipe.json", "review.json", "review_feedback.json"}
PRIVATE_KEYS = {"host", "directory", "run_directory", "pid", "compute_log_tail", "traceback",
                "credentials", "api_key", "token", "raw_path", "text_path", "error"}
NO_DEFAULT = ("No default provider; add a provider, or start the service with the OPTLIB_ provider variables or "
              "OPTLIB_CREDENTIALS set")


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def read_json(path: Path, default=None):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return {} if default is None else default


def atomic_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp-" + uuid.uuid4().hex)
    temporary.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")
    os.chmod(temporary, 0o600)
    temporary.replace(path)


def public_value(value):
    """Reduce file-oriented records to safely displayable, JSON-native values."""
    if isinstance(value, dict):
        return {k: public_value(v) for k, v in value.items() if k not in PRIVATE_KEYS}
    if isinstance(value, list):
        return [public_value(item) for item in value]
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, str) and machine.local_path(value):
        return "local artifact"
    return value


class APIError(Exception):
    def __init__(self, status: int, message: str):
        self.status = status
        super().__init__(message)


def openapi_document() -> dict:
    """Public machine-readable contract; contains no local runtime settings."""
    def obj(properties=None, required=(), **extra):
        result = {"type": "object", "properties": properties or {}, **extra}
        if required:
            result["required"] = list(required)
        return result

    def ref(name):
        return {"$ref": "#/components/schemas/" + name}

    def response(schema, description="Successful response"):
        return {"description": description, "content": {"application/json": {"schema": schema}}}

    def operation(summary, schema, *, write=False, body=None, parameters=None, created=False):
        result = {"summary": summary, "responses": {
            "201" if created else "200": response(schema),
            "400": response(ref("Error"), "Invalid request"),
            "401": response(ref("Error"), "Access token required"),
            "403": response(ref("Error"), "Invalid localhost/origin or CSRF header"),
            "404": response(ref("Error"), "Resource not found"),
            "409": response(ref("Error"), "Configuration, lifecycle or concurrency conflict"),
            "500": response(ref("Error"), "Local server failure"),
            "503": response(ref("Error"), "Compute backend unavailable"),
        }}
        result["security"] = ([{"bearerAuth": [], "csrfToken": []}, {"sessionCookie": [], "csrfToken": []}]
                              if write else [{"bearerAuth": []}, {"sessionCookie": []}])
        if body is not None:
            result["requestBody"] = {"required": True, "content": {"application/json": {"schema": body}}}
            result["responses"].update({"413": response(ref("Error"), "Body exceeds 64 KB"),
                                       "415": response(ref("Error"), "Expected application/json")})
        if parameters:
            result["parameters"] = parameters
        return result

    string = {"type": "string"}
    integer = {"type": "integer"}
    boolean = {"type": "boolean"}
    nullable_string = {"type": "string", "nullable": True}
    provider_properties = {
        "name": {"type": "string", "minLength": 1, "maxLength": 80},
        "protocol": {"type": "string", "enum": ["chat_completions", "anthropic_messages", "openai_responses",
                                                 "claude_code", "codex_cli"],
                     "description": "claude_code and codex_cli run the Claude Code or Codex command-line client under "
                                    "its own login (a subscription) on the service host; the others call an API."},
        "base_url": {"type": "string", "maxLength": 2048,
                     "description": "API root, without /chat/completions, /messages or /responses. HTTPS required except localhost/127.0.0.1. Empty for claude_code and codex_cli."},
        "model": {"type": "string", "minLength": 1, "maxLength": 160},
        "max_output_tokens": {"type": "integer", "minimum": 256, "maximum": 32768, "default": 12000},
        "json_mode": {"type": "boolean", "description": "Request JSON-object output (chat_completions: response_format; openai_responses: text.format). Native Messages uses JSON instructions."},
        "allow_no_auth": {"type": "boolean", "default": False,
                          "description": "Only local chat_completions endpoints may omit an API key."},
    }
    run = obj({key: string for key in ("id", "name", "mode", "state", "storage", "family")})
    run["properties"]["seed_count"] = integer
    run["properties"].update({key: {"type": "integer", "nullable": True} for key in ("variables", "constraints")})
    run["properties"].update({"created_at": nullable_string, "provider_id": nullable_string,
                             "generator_run_id": nullable_string, "problem_title": nullable_string,
                             "can_reuse_generator": boolean, "dimensions_basis": string,
                             "visualization": obj({"kind": {"type": "string", "enum": ["generic"]}}),
                             "message": nullable_string, "seeds": {"type": "array", "items": integer},
                             "job_ids": {"type": "array", "items": string},
                             "jobs": {"type": "object", "additionalProperties": string},
                             "synthetic_data": {"type": "boolean", "nullable": True},
                             **{key: boolean for key in ("managed", "can_cancel")}})
    schemas = {
        "Error": obj({"error": string}, ["error"]),
        "Provider": obj({"id": string, **provider_properties, "has_api_key": boolean},
                        ["id", *provider_properties, "has_api_key"]),
        "ProviderCreate": obj({**provider_properties,
            "api_key": {"type": "string", "writeOnly": True, "maxLength": 4096,
                        "description": "Required except explicit local no-auth connections. Never returned."},
            "search_endpoint": {"type": "string", "writeOnly": True, "maxLength": 2048,
                                "description": "The provider's web search, on the base URL's host. Source discovery "
                                               "also searches there under the same key. Not for claude_code or "
                                               "codex_cli."},
            "search_query_limit": {"type": "integer", "writeOnly": True, "minimum": 16, "maximum": 4096,
                                   "default": 128, "description": "Characters a search query holds; needs "
                                                                  "search_endpoint."},
            "options": obj({"temperature": {"type": "number", "minimum": 0, "maximum": 2,
                                               "description": "Maximum 1 for native Messages; support depends on the selected model."},
                            "top_p": {"type": "number", "minimum": 0, "maximum": 1},
                            "thinking": {"type": "string", "enum": ["disabled"],
                                         "description": "chat_completions only: the provider's thinking switch, off."},
                            "effort": {"type": "string", "enum": ["none", "minimal", "low", "medium", "high", "xhigh", "max"],
                                       "description": "Reasoning effort of implementation and repair calls: adaptive "
                                                      "thinking on anthropic_messages, reasoning effort on OpenAI "
                                                      "models. Each model accepts its own subset."}},
                           additionalProperties=False),
        }, ["model"], additionalProperties=False),
        "Problem": obj({
            "title": {"type": "string", "maxLength": 120, "default": "Custom problem"},
            "description": {"type": "string", "minLength": 1, "maxLength": 16000,
                            "description": "Any problem description; no registered family is required. The workflow constructs a MILP when possible."},
            "source_urls": {"type": "array", "maxItems": 8,
                            "items": {"type": "string", "format": "uri", "maxLength": 2048},
                            "description": "Optional public HTTP(S) papers, instance records or model sources."},
            "miplib_instance": {"type": "string", "maxLength": 100, "pattern": "^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$"},
            "data_requirements": {"type": "string", "maxLength": 16000},
            "allow_synthetic_data": {"type": "boolean", "default": True},
            "parameters": obj(description="Problem-specific finite JSON parameters; at most 16 KB serialized."),
        }, ["description"], additionalProperties=False),
        "RunCreate": obj({
            "name": {"type": "string", "minLength": 1, "maxLength": 80},
            "mode": {"type": "string", "enum": ["generate", "run"], "default": "generate",
                     "description": "run: the full agent workflow for problem; generate: new instances from the "
                                    "accepted generator of generator_run_id."},
            "provider_id": {"type": "string", "pattern": "^(default|provider-[a-f0-9]{24})$",
                            "description": "Only valid with mode=run. Defaults to default: the service's provider from its "
                                           "environment variables or provider file."},
            "problem": ref("Problem"),
            "generator_run_id": {"type": "string", "pattern": "^[A-Za-z0-9_-]{1,80}$",
                                 "description": "Required with mode=generate. Reuse a validated run; preserves its problem. Omit provider_id and problem."},
            "parameters": obj(description="Only with generator_run_id: change parameters declared in the accepted run's parameter_schema, within their validated ranges."),
            "seeds": {"type": "array", "minItems": 1, "maxItems": 8, "uniqueItems": True,
                      "items": {"type": "integer", "minimum": 0, "maximum": 2147483647}},
            "solve_time_limit": {"type": "integer", "minimum": 5, "maximum": 120, "default": 30},
        }, additionalProperties=False),
        "Run": run,
        "RunEnvelope": obj({"run": ref("Run")}, ["run"]),
        "Instance": obj({"seed": integer, "variables": integer, "constraints": integer,
                         "objective": {"type": "number", "nullable": True},
                         "gap": {"type": "number", "nullable": True},
                         "solve_seconds": {"type": "number", "nullable": True},
                         "status": nullable_string, "valid": boolean, "optimality_proven": boolean,
                         "data_sha256": nullable_string, "validation": obj(),
                         "tier": {"type": "string", "nullable": True,
                                  "enum": ["trivial", "easy", "medium", "hard", "unsolved", "not_solved", None],
                                  "description": "Difficulty tier relative to the run's solve time limit"},
                         "feasibility": {"type": "object", "nullable": True, "description": "Per-instance feasibility certificate",
                                         "properties": {"certified": boolean, "witness_invalid": boolean,
                                                        "basis": {"type": "array", "items": {"type": "string", "enum": ["witness", "incumbent"]}}}}}),
        "RunDetail": obj({"run": ref("Run"), "events": {"type": "array", "items": obj()},
                          "instances": {"type": "array", "items": ref("Instance")},
                          "config": obj({"instance": string, "family": string, "problem": ref("Problem"),
                                         "profile": obj(), "seeds": {"type": "array", "items": integer},
                                         "solve_time_limit": integer, "generator_run_id": string}),
                          "specification": obj(), "summary": obj(), "source_registry": {}, "discovery": {},
                          "artifacts": {"type": "array", "items": {"type": "string", "enum": sorted(ARTIFACTS)}}},
                         ["run", "events", "instances", "config", "specification", "summary"]),
        "Health": obj({"mode": string, "can_launch": boolean, "api_available": boolean,
                       "csrf_token": string, "scheduler_available": boolean, "family": string,
                       "max_active_runs": integer, "version": string, "accepts_custom_problem": boolean}),
    }
    run_parameter = {"name": "run_id", "in": "path", "required": True, "schema": string}
    seed_parameter = {"name": "seed", "in": "path", "required": True,
                      "schema": {"type": "integer", "minimum": 0}}
    paths = {
        "/api/openapi.json": {"get": {"summary": "Read the public API schema", "security": [],
                                      "responses": {"200": response(obj())}}},
        "/api/health": {"get": operation("Read backend availability and CSRF token", ref("Health"))},
        "/api/catalog": {"get": operation("Read custom-workflow capabilities, examples, defaults, limits and declared flow", obj())},
        "/api/providers": {
            "get": operation("List saved connections without their API keys", obj({"providers": {"type": "array", "items": ref("Provider")}}, ["providers"])),
            "post": operation("Save a provider connection without making a model call", obj({"provider": ref("Provider")}, ["provider"]),
                              write=True, body=ref("ProviderCreate"), created=True),
        },
        "/api/runs": {
            "get": operation("List archived and managed runs", obj({"runs": {"type": "array", "items": ref("Run")}}, ["runs"])),
            "post": operation("Start a generation or full agent workflow", ref("RunEnvelope"),
                              write=True, body=ref("RunCreate"), created=True),
        },
        "/api/runs/{run_id}": {"get": operation("Read status, events, accepted instances and provenance", ref("RunDetail"), parameters=[run_parameter])},
        "/api/runs/{run_id}/instances/{seed}": {"get": operation("Read accepted instance data, solution and manifest",
            obj({**{key: obj() for key in ("data", "solution", "manifest")},
                 "visualization": obj({"kind": {"type": "string", "enum": ["generic"]}})},
                ["data", "solution", "manifest", "visualization"]), parameters=[run_parameter, seed_parameter])},
        "/api/library": {"get": operation("List the collections of the local library and their accepted generators with schema, validation and difficulty curve",
                                          obj({"collections": {"type": "array", "items": obj()},
                                               "entries": {"type": "array", "items": obj()}}, ["collections", "entries"]))},
        "/api/runs/{run_id}/cancel": {"post": operation("Stop a managed workflow and verify its recorded compute jobs", ref("RunEnvelope"),
                                                       write=True, body=obj(), parameters=[run_parameter])},
    }
    artifact = operation("Download an accepted artifact or provenance bundle", obj(), parameters=[run_parameter,
        {"name": "artifact", "in": "path", "required": True, "schema": {"type": "string", "enum": sorted(ARTIFACTS)}},
        {"name": "seed", "in": "query", "required": False, "schema": {"type": "integer", "minimum": 0},
         "description": "Defaults to the first accepted instance."}])
    artifact["responses"]["200"] = {"description": "Artifact attachment", "headers": {"Content-Disposition": {"schema": string}},
        "content": {mime: {"schema": {"type": "string", "format": "binary"}}
                    for mime in ("application/zip", "application/gzip", "application/json", "text/plain")}}
    paths["/api/runs/{run_id}/artifacts/{artifact}"] = {"get": artifact}
    return {"openapi": "3.0.3", "info": {"title": "OPTLIB Instance Factory API", "version": version.release()["version"],
            "description": "Independent local API. Use a server access token as Bearer authentication, then obtain X-Factory-Token from GET /api/health for writes. Provider API keys are separate server-only secrets. Static hosting prepares requests only; live workflows require this local backend through localhost SSH forwarding."},
            "servers": [{"url": "http://127.0.0.1:8765", "description": "Local backend or SSH-forwarded port; use the port printed by your server."}],
            "paths": paths, "components": {"schemas": schemas, "securitySchemes": {
                "bearerAuth": {"type": "http", "scheme": "bearer", "description": "Local server access token; not a model API key."},
                "sessionCookie": {"type": "apiKey", "in": "cookie", "name": "factory_session"},
                "csrfToken": {"type": "apiKey", "in": "header", "name": "X-Factory-Token"},
            }}}


class FactoryApp:
    """Stateful application behind both HTTP endpoints and integration tests."""

    def __init__(self, root: Path = ROOT, state_dir: Path | None = None,
                 runs_dir: Path | None = None, credentials: Path | None = None):
        self.root = Path(root).resolve()
        self.state_dir = Path(state_dir or self.root / ".factory").resolve()
        self.runs_dir = Path(runs_dir or machine.scratch() / "product-runs").resolve()
        self.durable_dir = (self.root / "results/product-runs").resolve()
        self.state_dir.mkdir(parents=True, exist_ok=True)
        os.chmod(self.state_dir, 0o700)
        self.registry_path = self.state_dir / "runs.json"
        self.registry = read_json(self.registry_path, {"runs": {}})
        if not isinstance(self.registry, dict) or not isinstance(self.registry.get("runs"), dict):
            raise ValueError("Invalid product run registry; preserve the file and restore a valid registry")
        self.lock = threading.RLock()
        self.cancel_in_progress: set[str] = set()
        self.processes: dict[str, subprocess.Popen] = {}
        self.csrf_token = secrets.token_urlsafe(32)
        token_file = self.state_dir / "access-token"
        if token_file.exists():
            self.access_token = token_file.read_text().strip()
            if not re.fullmatch(r"[A-Za-z0-9_-]{40,100}", self.access_token):
                raise ValueError("Invalid local access-token file")
        else:
            self.access_token = secrets.token_urlsafe(40)
            descriptor = os.open(token_file, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            with os.fdopen(descriptor, "w") as stream:
                stream.write(self.access_token + "\n")
        os.chmod(token_file, 0o600)
        # The default provider: this provider file (serve --credentials), else the service's environment
        # (providers.resolve_provider).
        self.credentials = Path(credentials) if credentials else None
        self.providers_dir = self.state_dir / "providers"
        self.providers_dir.mkdir(exist_ok=True)
        os.chmod(self.providers_dir, 0o700)
        self.base_config = read_json(self.root / "configs/default.json")
        if self.base_config:
            # This machine's compute profile (configs/compute.local.json): local CPUs or a scheduler.
            profile = self.root / "configs" / "compute.local.json"
            compute.apply_profile(self.base_config, compute.load_profile(profile) if profile.is_file() else {})
        self.archives = {}
        # Historic results are read-only and must be completed local run bundles of a custom problem.
        for path in sorted((self.root / "results").glob("*")):
            if (path.is_dir() and read_json(path / "summary.json").get("success")
                    and read_json(path / "config.json").get("instance") == "custom"):
                key = "archive-" + hashlib.sha256(path.name.encode()).hexdigest()[:12]
                self.archives[key] = path.resolve()

    def health(self) -> dict:
        available = compute.availability(self.base_config) if self.base_config else {
            "available": False, "backend": None, "reason": "No base configuration"}
        return {"mode": "live", "can_launch": bool(available["available"] and self.base_config),
                "api_available": bool(self.list_providers()["providers"]), "csrf_token": self.csrf_token,
                # The field name predates other backends: true when the configured compute backend can launch here.
                "scheduler_available": bool(available["available"]), "compute_backend": available["backend"],
                "compute_reason": available["reason"], "family": "custom_milp",
                "accepts_custom_problem": True, "max_active_runs": 2, "version": version.release()["version"]}

    def _provider(self, provider_id: str) -> dict:
        if not isinstance(provider_id, str) or not re.fullmatch(r"(?:default|provider-[a-f0-9]{24})", provider_id):
            raise APIError(404, "Provider not found")
        model = self.base_config.get("model", "")
        if provider_id == "default":
            source = provider_source(self.credentials)
            try:
                return resolve_provider(self.credentials, model)
            except (NoProvider, FileNotFoundError):
                raise APIError(404, NO_DEFAULT) from None
            except ValueError as exc:
                if source == FROM_ENVIRONMENT:  # the message names the variables, never their values
                    raise APIError(409, f"The service's default provider is invalid: {exc}") from None
                raise APIError(409, "Provider configuration is invalid; check its private server-side settings") from None
            except OSError:
                raise APIError(409, "Provider configuration is invalid; check its private server-side settings") from None
        path = self.providers_dir / f"{provider_id}.json"
        if path.is_symlink():
            raise APIError(409, "Provider configuration cannot be a symbolic link")
        try:
            return load_provider(path, model)
        except FileNotFoundError:
            raise APIError(404, "Provider not found") from None
        except (OSError, ValueError):
            raise APIError(409, "Provider configuration is invalid; check its private server-side settings") from None

    def list_providers(self) -> dict:
        with self.lock:
            ids = ["default", *(path.stem for path in sorted(self.providers_dir.glob("provider-*.json")))]
            records = []
            for provider_id in ids:
                try:
                    records.append(public_provider(provider_id, self._provider(provider_id)))
                except APIError:
                    continue
            return {"providers": records}

    def create_provider(self, payload: dict) -> dict:
        try:
            config = validate_provider(payload)
        except ValueError as exc:
            raise APIError(400, str(exc)) from None
        with self.lock:
            if len(list(self.providers_dir.glob("provider-*.json"))) >= 50:
                raise APIError(409, "At most 50 provider configurations are supported")
            provider_id = "provider-" + uuid.uuid4().hex[:24]
            atomic_json(self.providers_dir / f"{provider_id}.json", config)
        return {"provider": public_provider(provider_id, config)}

    def catalog(self) -> dict:
        return {"accepts_custom_problem": True,
                "capabilities": {"custom_problem": True, "source_urls": True, "miplib_instance": True,
                                 "synthetic_data": True, "accepted_generator_reuse": True,
                                 "model_format": "MILP", "export_formats": ["MPS", "JSON"],
                                 "custom_domain_validation": "not_available"},
                "defaults": {"mode": "generate", "seeds": [20261110], "solve_time_limit": 30},
                "limits": {"max_active_runs": 2, "max_seeds": 8, "max_solve_seconds": 120,
                           "max_problem_description_chars": 16000, "max_source_urls": 8,
                           "max_data_requirements_chars": 16000, "max_parameter_bytes": 16384},
                "flow": flow.definition()}

    def library_index(self) -> dict:
        """Every collection of the local library (``library/collections.json``) and the entries of each."""
        found = site.collections(self.root / "library")
        return {"collections": found,
                "entries": [item for collection in found for item in library.entries(self.root / "library" / collection["id"])]}

    def _persist(self):
        atomic_json(self.registry_path, self.registry)

    def _location(self, run_id: str) -> tuple[Path, dict | None]:
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", run_id):
            raise APIError(404, "Run not found")
        if run_id in self.archives:
            return self.archives[run_id], None
        record = self.registry["runs"].get(run_id)
        if not record:
            raise APIError(404, "Run not found")
        path = Path(record["path"]).resolve()
        # Registry data are trusted local state, but never follow an accidental escape.
        if not (path.is_relative_to(self.runs_dir) or path.is_relative_to(self.durable_dir)):
            raise APIError(500, "Run storage is outside the configured run directory")
        return path, record

    def _archive_completed(self, run_id: str, directory: Path, record: dict) -> None:
        """Publish an accepted scratch bundle atomically without removing its source."""
        if directory.is_relative_to(self.durable_dir):
            if record.get("storage") != "durable":
                record["storage"] = "durable"
                self._persist()
            return
        summary = read_json(directory / "summary.json")
        if not summary.get("success") or not summary.get("slurm_success"):
            return
        destination = self.durable_dir / run_id
        staging = self.durable_dir / ("." + run_id + ".archiving-" + uuid.uuid4().hex)
        try:
            self.durable_dir.mkdir(parents=True, exist_ok=True)
            if destination.exists():
                archived = read_json(destination / "summary.json")
                matching = all(archived.get(key) == summary.get(key) for key in
                               ("job_id", "started_at", "generator_sha256"))
                if not archived.get("success") or not archived.get("slurm_success") or not matching:
                    raise ValueError("Existing archive does not match this accepted run")
            else:
                shutil.copytree(directory, staging)
                # Structured references point at the final destination before rename;
                # raw logs remain historical records of their original execution.
                for path in staging.rglob("*.json"):
                    if path.name in {"data.json", "solution.json", "config.json", "problem.json"}:
                        continue
                    original = path.read_text()
                    path.write_text(original.replace(str(directory), str(destination)))
                for index in staging.rglob("evidence/index.json"):
                    records = json.loads(index.read_text())
                    for evidence in records:
                        if evidence.get("snapshot_included") is False:
                            continue
                        for field in ("raw_path", "text_path"):
                            filename = Path(evidence[field]).name
                            if not (index.parent / filename).is_file():
                                raise ValueError("Archived source evidence is incomplete")
                            evidence[field] = str(destination / index.parent.relative_to(staging) / filename)
                    index.write_text(json.dumps(records, indent=2) + "\n")
                module = ast.parse((staging / "generator.py").read_text())
                recipe = next((ast.get_docstring(node) for node in module.body
                               if isinstance(node, ast.FunctionDef) and node.name == "generate_data"), None)
                if not (staging / "final_recipe.json").is_file():
                    atomic_json(staging / "final_recipe.json", {
                        "generator_sha256": summary["generator_sha256"],
                        "synthetic_data": summary.get("synthetic_data", True),
                        "implementation_recipe": recipe,
                        "source_of_truth": "generator.py and per-instance data.json",
                        "note": "The specification is the initial plan; this recipe comes from the accepted generator.",
                    })
                if hashlib.sha256((staging / "generator.py").read_bytes()).hexdigest() != summary.get("generator_sha256"):
                    raise ValueError("Staged generator checksum differs from the accepted run")
                staging.rename(destination)
            if hashlib.sha256((destination / "generator.py").read_bytes()).hexdigest() != summary.get("generator_sha256"):
                raise ValueError("Archived generator checksum differs from the accepted run")
            previous = copy.deepcopy(record)
            record.update({"path": str(destination), "storage": "durable", "archived_at": now()})
            record.pop("message", None)
            try:
                self._persist()
            except OSError:
                record.clear()
                record.update(previous)
                raise
        except (OSError, ValueError, KeyError, SyntaxError):
            if staging.exists():
                shutil.rmtree(staging, ignore_errors=True)
            record["storage"] = "scratch"
            record["message"] = "Archive pending: the validated result remains in scratch. The server will retry durable storage."
            try:
                self._persist()
            except OSError:
                pass

    def maintain(self) -> None:
        """Refresh detached workers and archive successes even with no browser open."""
        with self.lock:
            for run_id in list(self.registry["runs"]):
                try:
                    directory, record = self._location(run_id)
                    self._refresh(run_id, directory, record)
                except (OSError, APIError, ValueError, KeyError, TypeError, AttributeError):
                    # One damaged or temporarily unavailable run must not prevent
                    # other completed runs from reaching durable storage.
                    record = self.registry["runs"].get(run_id)
                    if isinstance(record, dict):
                        record["message"] = "Unable to refresh this run. Inspect its local files; the server will retry."
                        try:
                            self._persist()
                        except OSError:
                            pass

    def _events(self, directory: Path) -> list[dict]:
        events = []
        allowed = {"schema_version", "event_id", "time_utc", "stage", "scope", "instance", "action",
                   "agent", "model", "attempt", "job_id", "state", "exit_code", "source", "accepted_attempt"}
        for path in [directory / "events.jsonl", *sorted(directory.glob("attempt_*/events.jsonl"))]:
            if not path.exists():
                continue
            for line in path.read_text(errors="replace").splitlines():
                try:
                    record = json.loads(line)
                    if not isinstance(record, dict) or not isinstance(record.get("stage"), str):
                        continue
                    item = {k: public_value(v) for k, v in record.items() if k in allowed}
                    if record["stage"] == "failed":
                        item["message"] = "Workflow stopped. Review the local diagnostic files for details."
                    item["stream"] = str(path.relative_to(directory))
                    events.append(item)
                except ValueError:
                    continue
        return sorted(events, key=lambda e: e.get("time_utc", ""))[-2000:]

    def _alive(self, run_id: str, record: dict) -> bool:
        process = self.processes.get(run_id)
        if process is not None:
            return process.poll() is None
        pid = record.get("pid")
        if not isinstance(pid, int) or pid <= 1:
            return False
        try:
            parts = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
            # Match the exact workflow and run path before trusting a reused PID.
            return b"instance_factory" in parts and str(Path(record["path"])).encode() in parts
        except OSError:
            return False

    def _jobs(self, directory: Path) -> dict[str, str]:
        jobs = {}
        for path in [*directory.glob("attempt_*/job.json"), *directory.glob("attempt_*/*/job.json"),
                     *directory.glob("attempt_*/*/*/job.json")]:
            job = read_json(path).get("job_id")
            if isinstance(job, (str, int)) and re.fullmatch(r"[0-9]+|local-[0-9a-f]{12}", str(job)):
                jobs[str(job)] = "submitted"
        for event in self._events(directory):
            job = str(event.get("job_id", ""))
            if event.get("stage") == "job_state" and job in jobs:
                jobs[job] = event.get("state", "unknown")
        for attempt in directory.glob("attempt_*"):
            for fields in compute.accounting_rows(attempt):
                name = fields[0] if fields[0] in jobs else fields[0].rsplit("_", 1)[0]
                if len(fields) >= 3 and name in jobs:
                    jobs[name] = fields[1]
        return jobs

    def _refresh(self, run_id: str, directory: Path, record: dict) -> None:
        process = self.processes.get(run_id)
        if process is not None and process.poll() is not None:
            # Reap completed children even when a successful summary bypasses
            # the process-liveness branch below.
            self.processes.pop(run_id, None)
        summary = read_json(directory / "summary.json")
        previous = record.get("state")
        if summary.get("success") and previous not in {"cancelling", "cancelled"}:
            # Accepted; the publish stage may still be running in the same process.
            stages = [e["stage"] for e in self._events(directory) if e["stream"] == "events.jsonl"]
            publishing = "publish_started" in stages and "published" not in stages and self._alive(run_id, record)
            record["state"] = "publishing" if publishing else "complete"
        elif previous == "cancelling" and run_id not in self.cancel_in_progress:
            record["state"] = "interrupted"
            record["message"] = "Cancellation was interrupted. Retry cancellation to verify the recorded jobs."
        elif previous not in TERMINAL and previous != "cancelling":
            events = self._events(directory)
            root_events = [e for e in events if e["stream"] == "events.jsonl"]
            stage = root_events[-1]["stage"] if root_events else "starting"
            if stage == "failed":
                record["state"] = "failed"
            elif self._alive(run_id, record):
                record["state"] = stage
            else:
                record["state"] = "interrupted"
                record["message"] = "The orchestrator stopped before acceptance. Recorded compute jobs may still need cancellation."
        if record.get("state") != previous:
            record["updated_at"] = now()
            self._persist()
        if record.get("state") == "complete":
            self._archive_completed(run_id, directory, record)

    def _instance_dirs(self, directory: Path) -> dict[int, Path]:
        summary = read_json(directory / "summary.json")
        attempt = summary.get("accepted_attempt")
        if not summary.get("success") or type(attempt) is not int or attempt < 0:
            return {}
        base = directory / f"attempt_{attempt}" / "instances"
        result = {}
        for path in sorted(base.glob("seed_*")):
            if re.fullmatch(r"seed_[0-9]+", path.name) and path.resolve().is_relative_to(directory):
                if (path / "manifest.json").is_file():
                    result[int(path.name[5:])] = path
        return result

    def _instance_row(self, seed: int, path: Path) -> dict:
        manifest = read_json(path / "manifest.json")
        solver = manifest.get("solver_result", manifest.get("audit", {}))
        dimensions = manifest.get("dimensions", {})
        return {"seed": seed, "variables": dimensions.get("variables"),
                "constraints": dimensions.get("constraints"), "objective": solver.get("objective"),
                "gap": public_value(solver.get("gap")), "status": solver.get("solver_status", "unknown"),
                "valid": bool(solver.get("valid", solver.get("has_incumbent", False))),
                "optimality_proven": solver.get("solver_status") == "optimal",
                "data_sha256": manifest.get("data_sha256"), "solve_seconds": solver.get("solve_seconds"),
                "tier": (manifest.get("difficulty") or {}).get("tier"),
                "feasibility": ({"certified": bool(feasibility.get("certified")),
                                 "basis": [str(item) for item in feasibility.get("basis") or []],
                                 "witness_invalid": bool(feasibility.get("witness_invalid"))}
                                if isinstance(feasibility := manifest.get("feasibility"), dict) else None),
                "validation": public_value(manifest.get("validation", {}))}

    def _run_config(self, run_id: str, directory: Path) -> dict:
        config = read_json(directory / "config.json")
        if not config and run_id in self.registry["runs"]:
            config = read_json(self.state_dir / run_id / "config.json")
        return config

    def _public_run(self, run_id: str) -> dict:
        directory, record = self._location(run_id)
        if record:
            self._refresh(run_id, directory, record)
            directory, record = self._location(run_id)
        summary = read_json(directory / "summary.json")
        config = self._run_config(run_id, directory)
        seeds = config.get("seeds", [])
        variables = constraints = None
        instances = self._instance_dirs(directory)
        if instances:
            first = read_json(next(iter(instances.values())) / "manifest.json")
            dimensions = first.get("dimensions", {})
            variables, constraints = dimensions.get("variables"), dimensions.get("constraints")
        jobs = self._jobs(directory)
        if record:
            jobs.update(record.get("job_states", {}))
        state = record["state"] if record else ("complete" if summary.get("success") else "unknown")
        return {"id": run_id, "name": record["name"] if record else directory.name.replace("-", " ").title(),
                "mode": record.get("mode", "generate") if record else "archive",
                "state": state, "created_at": record.get("created_at") if record else summary.get("started_at"),
                "seed_count": len(seeds), "seeds": seeds, "variables": variables, "constraints": constraints,
                "dimensions_basis": "observed_first_instance" if instances else "pending",
                "job_ids": list(jobs), "jobs": jobs, "managed": bool(record),
                "can_cancel": bool(record and state not in {"complete", "cancelled"} and
                                   (state not in TERMINAL or jobs)),
                "message": record.get("message") if record else None,
                "storage": record.get("storage", "scratch") if record else "durable",
                "provider_id": record.get("provider_id") if record else None,
                "generator_run_id": config.get("generator_run_id"),
                "can_reuse_generator": bool(summary.get("success") and summary.get("slurm_success")
                                           and config.get("instance") == "custom"
                                           and (directory / "generator.py").is_file()),
                "problem_title": (config.get("problem") or {}).get("title"),
                "visualization": {"kind": "generic"},
                "synthetic_data": summary.get("synthetic_data"),
                "family": "custom_milp"}

    def list_runs(self) -> dict:
        with self.lock:
            ids = [*self.archives, *self.registry["runs"]]
            runs = [self._public_run(key) for key in ids]
            return {"runs": sorted(runs, key=lambda item: item["created_at"] or "", reverse=True)}

    def detail(self, run_id: str) -> dict:
        with self.lock:
            run = self._public_run(run_id)
            directory, _ = self._location(run_id)
            config = self._run_config(run_id, directory)
            summary = read_json(directory / "summary.json")
            summary_keys = {"success", "slurm_success", "accepted_attempt", "synthetic_data", "synthetic_data_permitted", "source_instance",
                            "generator_sha256", "software", "validation", "started_at", "finished_at",
                            "family", "problem_title", "validation_scope", "domain_validation"}
            instance_dirs = self._instance_dirs(directory)
            available = []
            if instance_dirs:
                available = ["model.mps", "model.mps.gz", "data.json", "solution.json", "manifest.json",
                             "generator.py", "summary.json", "bundle.zip"]
                available.extend(name for name in sorted(PROVENANCE_ARTIFACTS)
                                 if (directory / name).is_file() and (directory / name).resolve().is_relative_to(directory))
            return {"run": run, "events": self._events(directory),
                    "instances": [self._instance_row(seed, path) for seed, path in instance_dirs.items()],
                    "config": {k: copy.deepcopy(config[k]) for k in ("profile", "seeds", "solve_time_limit", "problem",
                               "instance", "family", "generator_run_id") if k in config},
                    "specification": public_value(read_json(directory / "specification.json")),
                    "source_registry": public_value(read_json(directory / "source_registry.json")),
                    "discovery": public_value(read_json(directory / "discovery.json")), "artifacts": available,
                    "published": self._published(directory),
                    "summary": public_value({k: v for k, v in summary.items() if k in summary_keys})}

    def instance(self, run_id: str, seed: int) -> dict:
        directory, _ = self._location(run_id)
        path = self._instance_dirs(directory).get(seed)
        if not path:
            raise APIError(404, "Accepted instance not found")
        if any(not (path / f"{name}.json").resolve().is_relative_to(directory)
               for name in ("data", "solution", "manifest")):
            raise APIError(404, "Artifact not found")
        return {"data": read_json(path / "data.json"), "solution": read_json(path / "solution.json"),
                "manifest": public_value(read_json(path / "manifest.json")),
                "visualization": {"kind": "generic"}}

    def _reuse_config(self, run_id: str) -> tuple[dict, Path]:
        if not isinstance(run_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", run_id):
            raise APIError(400, "Invalid generator_run_id")
        directory, record = self._location(run_id)
        if record:
            self._refresh(run_id, directory, record)
            directory, record = self._location(run_id)
        summary = read_json(directory / "summary.json")
        if (summary.get("success") is not True or summary.get("slurm_success") is not True or
                (record and record.get("state") != "complete")):
            raise APIError(409, "Only an accepted run can supply a reusable generator")
        generator = directory / "generator.py"
        required = [generator, directory / "specification.json", directory / "source_registry.json",
                    directory / "evidence/index.json"]
        if any(not path.is_file() or not path.resolve().is_relative_to(directory) for path in required):
            raise APIError(409, "The accepted generator or its source provenance is incomplete")
        if hashlib.sha256(generator.read_bytes()).hexdigest() != summary.get("generator_sha256"):
            raise APIError(409, "The generator differs from the version accepted by this run")
        config = self._run_config(run_id, directory)
        if not isinstance(config, dict) or config.get("instance") != "custom":
            raise APIError(409, "The accepted run configuration cannot be reused")
        config = copy.deepcopy(config)
        config.pop("provider", None)
        config["generator_run_id"] = run_id
        return config, generator

    def _validate_request(self, payload: dict) -> dict:
        if not isinstance(payload, dict):
            raise APIError(400, "Expected a JSON object")
        allowed = {"name", "mode", "seeds", "solve_time_limit", "provider_id", "problem", "generator_run_id", "parameters"}
        if set(payload) - allowed:
            raise APIError(400, "Unsupported run settings")
        name = payload.get("name", "New instance batch")
        if not isinstance(name, str) or not name.strip() or len(name) > 80 or any(ord(c) < 32 for c in name):
            raise APIError(400, "Name must contain 1–80 printable characters")
        mode = payload.get("mode", "generate")
        if not isinstance(mode, str) or mode not in {"generate", "run"}:
            raise APIError(400, "Mode must be generate or run")
        provider_id = payload.get("provider_id", "default") if mode == "run" else None
        if mode != "run" and "provider_id" in payload:
            raise APIError(400, "provider_id applies only to the full agent workflow (mode run)")
        if mode == "run" and (not isinstance(provider_id, str) or
                not re.fullmatch(r"(?:default|provider-[a-f0-9]{24})", provider_id)):
            raise APIError(400, "Invalid provider_id")
        if "problem" in payload and mode != "run":
            raise APIError(400, "A new problem requires mode run; reuse an accepted generator with generator_run_id")
        if "generator_run_id" in payload and mode != "generate":
            raise APIError(400, "generator_run_id applies only to mode generate")
        if "parameters" in payload and "generator_run_id" not in payload:
            raise APIError(400, "parameters changes an accepted generator; use it with generator_run_id")
        if mode == "run" and "problem" not in payload:
            raise APIError(400, "Mode run builds a generator for a new problem; describe it in problem")
        if mode == "generate" and "generator_run_id" not in payload:
            raise APIError(400, "Mode generate reuses an accepted generator; name its run in generator_run_id")
        seeds = payload.get("seeds", [20261110])
        if (not isinstance(seeds, list) or not 1 <= len(seeds) <= 8 or
                any(type(seed) is not int or not 0 <= seed <= 2**31 - 1 for seed in seeds) or len(set(seeds)) != len(seeds)):
            raise APIError(400, "Use 1–8 distinct integer seeds between 0 and 2147483647")
        generator = None
        config = copy.deepcopy(self.base_config)
        if "generator_run_id" in payload:
            config, generator = self._reuse_config(payload["generator_run_id"])
            if "parameters" in payload:
                schema_file = generator.parent / "parameter_schema.json"
                schema = (read_json(schema_file) if schema_file.is_file() else
                          parameters.normalize(read_json(generator.parent / "specification.json", {}).get("parameter_schema"),
                                               config.get("problem", {}).get("parameters", {})))
                try:
                    changed = parameters.validate_profile(schema, payload["parameters"])
                except ValueError as exc:
                    raise APIError(400, str(exc)) from None
                config["problem"] = {**config["problem"], "parameters": {**config["problem"].get("parameters", {}), **changed}}
                config["profile"] = copy.deepcopy(config["problem"]["parameters"])
        else:
            try:
                problem = validate_problem(payload["problem"])
            except ValueError as exc:
                raise APIError(400, str(exc)) from None
            config.update({"instance": "custom", "family": "custom_milp", "problem": problem,
                           "profile": copy.deepcopy(problem["parameters"])})
        solve = payload.get("solve_time_limit", 30)
        if type(solve) is not int or not 5 <= solve <= 120:
            raise APIError(400, "Solve limit must be an integer between 5 and 120 seconds")
        config.update({"seeds": seeds, "solve_time_limit": solve})
        minutes = min(30, max(5, math.ceil((len(seeds) * solve + 180) / 60)))
        compute.set_resources(config, time=f"00:{minutes:02d}:00", cpus=1, memory="1G")
        return {"name": name.strip(), "mode": mode, "config": config, "provider_id": provider_id,
                "generator": generator}

    def create_run(self, payload: dict) -> dict:
        with self.lock:
            validated = self._validate_request(payload)
            health = self.health()
            if not health["can_launch"]:
                raise APIError(503, f"Compute is unavailable here ({health['compute_reason']}). Configure "
                                    "configs/compute.local.json and run `python -m instance_factory compute check`.")
            provider = self._provider(validated["provider_id"]) if validated["mode"] == "run" else None
            for key, record in self.registry["runs"].items():
                self._refresh(key, Path(record["path"]), record)
            unresolved = sum(record.get("state") not in TERMINAL or
                             (record.get("state") == "interrupted" and bool(self._jobs(Path(record["path"]))))
                             for record in self.registry["runs"].values())
            if unresolved >= 2:
                raise APIError(409, "Two workflows are active. Wait for a run or cancel it before starting another.")
            run_id = "run-" + dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
            self.runs_dir.mkdir(parents=True, exist_ok=True)
            directory = self.runs_dir / run_id
            metadata_dir = self.state_dir / run_id
            metadata_dir.mkdir(mode=0o700)
            if provider is not None:
                validated["config"]["model"] = provider["model"]
                validated["config"]["provider"] = public_provider(validated["provider_id"], provider)
                # Private immutable snapshot; never put credentials in run storage.
                atomic_json(metadata_dir / "credentials.json", provider)
            config_path = metadata_dir / "config.json"
            atomic_json(config_path, validated["config"])
            record = {"id": run_id, "name": validated["name"], "mode": validated["mode"],
                      "state": "starting", "created_at": now(), "path": str(directory), "pid": None,
                      "provider_id": validated["provider_id"]}
            self.registry["runs"][run_id] = record
            self._persist()
            cmd = [sys.executable, "-u", "-m", "instance_factory", validated["mode"],
                   "--config", str(config_path), "--run-dir", str(directory), "--wait-timeout", "7200"]
            if validated["mode"] == "generate":
                cmd.extend(["--generator", str(validated["generator"])])
            else:
                cmd.extend(["--credentials", str(metadata_dir / "credentials.json")])
            # The workflow reads its provider from the snapshot alone; the environment's provider stays here.
            environment = {key: value for key, value in os.environ.items() if key not in ENVIRONMENT}
            environment["PYTHONPATH"] = str(self.root)
            environment["PYTHONDONTWRITEBYTECODE"] = "1"
            try:
                with (metadata_dir / "orchestrator.log").open("ab") as log:
                    process = subprocess.Popen(cmd, cwd=self.root, env=environment,
                                               stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
                self.processes[run_id] = process
                record["pid"] = process.pid
                self._persist()
            except OSError:
                record["state"] = "failed"
                record["message"] = "Unable to start the workflow process. Check the local server logs."
                self._persist()
                raise APIError(500, record["message"]) from None
            # Config may not yet have been written by the new subprocess.
            response = self._public_run(run_id)
            return {"run": response}

    def cancel_run(self, run_id: str) -> dict:
        with self.lock:
            directory, record = self._location(run_id)
            if not record:
                raise APIError(409, "Archived runs cannot be cancelled")
            self._refresh(run_id, directory, record)
            if record["state"] in {"complete", "cancelled"}:
                raise APIError(409, "This run has already finished")
            record["state"] = "cancelling"
            self.cancel_in_progress.add(run_id)
            record["message"] = "Stopping orchestration and verifying cancellation of its recorded jobs."
            self._persist()
            # Stop orchestration first so it cannot submit another repair candidate.
            if self._alive(run_id, record):
                try:
                    os.killpg(record["pid"], signal.SIGTERM)
                    process = self.processes.get(run_id)
                    if process:
                        try:
                            process.wait(timeout=5)
                        except subprocess.TimeoutExpired:
                            os.killpg(record["pid"], signal.SIGKILL)
                            process.wait(timeout=2)
                except ProcessLookupError:
                    pass
            # Each backend stops its own jobs: scancel for Slurm, the recorded process groups for local tasks.
            stopped = compute.cancel(directory)
            failures, active, accounted = stopped["failures"], [], stopped["states"]
            record["job_states"] = accounted
            record["state"] = "interrupted" if failures or active else "cancelled"
            record["message"] = ("Orchestration stopped; cancellation is not yet confirmed for all jobs. Retry cancellation or inspect the compute backend."
                                 if failures or active else "Orchestration stopped; all recorded compute jobs are stopped.")
            record["updated_at"] = now()
            self.cancel_in_progress.discard(run_id)
            self._persist()
            return {"run": self._public_run(run_id)}

    @staticmethod
    def _published(directory: Path) -> dict | None:
        """The publish stage's report and, once written, the record of the page it published."""
        report = read_json(directory / "publish" / "report.json")
        if not report:
            return None
        entry = read_json(directory / "publish" / "site" / "entry.json")
        return {"steps": report.get("steps") or [], "entry": entry or None}

    def artifact(self, run_id: str, artifact: str, seed: int | None = None) -> tuple[bytes, str, str]:
        if artifact not in ARTIFACTS:
            raise APIError(404, "Artifact not found")
        directory, _ = self._location(run_id)
        if artifact in PUBLISHED_ARTIFACTS:
            site = directory / "publish" / "site"
            family = read_json(site / "entry.json").get("family")
            name = f"{family}.zip" if artifact == "library.zip" else artifact
            source = site / name
            if not family or not source.is_file() or not source.resolve().is_relative_to(directory):
                raise APIError(404, "The run has no published page")
            return (source.read_bytes(), "application/zip" if name.endswith(".zip") else "application/json",
                    name)
        instances = self._instance_dirs(directory)
        if not instances:
            raise APIError(409, "Artifacts become available after the run passes acceptance")
        if seed is None:
            seed = next(iter(instances))
        path = instances.get(seed)
        if not path:
            raise APIError(404, "Accepted instance not found")
        if artifact == "bundle.zip":
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as bundle:
                for name in ("data.json", "solution.json", "manifest.json", "model.mps.gz", "generator.py", "summary.json"):
                    content, _, filename = self.artifact(run_id, name, seed)
                    bundle.writestr(filename, content)
                for name in (*sorted(PROVENANCE_ARTIFACTS), "evidence/index.json"):
                    source = directory / name
                    if not source.is_file() or not source.resolve().is_relative_to(directory):
                        continue
                    value = read_json(source) if name == "problem.json" else public_value(read_json(source))
                    if name == "evidence/index.json" and isinstance(value, list):
                        for item in value:
                            if isinstance(item, dict):
                                item["snapshot_included"] = False
                    bundle.writestr(name, json.dumps(value, indent=2, allow_nan=False))
            return buffer.getvalue(), "application/zip", f"{run_id}-seed-{seed}.zip"
        if artifact in PROVENANCE_ARTIFACTS:
            source = directory / artifact
            if not source.is_file() or not source.resolve().is_relative_to(directory):
                raise APIError(404, "Artifact not found")
            data = read_json(source) if artifact == "problem.json" else public_value(read_json(source))
            return json.dumps(data, indent=2, allow_nan=False).encode(), "application/json", artifact
        if artifact in {"data.json", "solution.json"}:
            source = path / artifact
            if not source.is_file() or not source.resolve().is_relative_to(directory):
                raise APIError(404, "Artifact not found")
            # Arbitrary problem schemas may legitimately contain fields such as
            # host, token or error. Preserve source bytes and recorded hashes.
            return source.read_bytes(), "application/json", artifact
        if artifact == "manifest.json":
            data = self.instance(run_id, seed)[artifact[:-5]]
            if artifact == "manifest.json":
                for key, value in {"source_evidence": "evidence/index.json", "source_registry": "source_registry.json",
                                   "agent_specification": "specification.json", "specification": "specification.json",
                                   "final_recipe": "final_recipe.json", "validation_summary": "summary.json"}.items():
                    if key in data:
                        data[key] = value
            return json.dumps(data, indent=2, allow_nan=False).encode(), "application/json", artifact
        if artifact == "summary.json":
            data = self.detail(run_id)["summary"]
            return json.dumps(data, indent=2, allow_nan=False).encode(), "application/json", artifact
        selected = directory / "generator.py" if artifact == "generator.py" else path / artifact
        if not selected.resolve().is_relative_to(directory):
            raise APIError(404, "Artifact not found")
        if artifact == "model.mps.gz" and not selected.exists():
            source = path / "model.mps"
            if not source.resolve().is_relative_to(directory) or not source.exists():
                raise APIError(404, "Artifact not found")
            content = gzip.compress(source.read_bytes(), mtime=0)
        elif artifact == "model.mps" and not selected.exists():
            source = path / "model.mps.gz"
            if not source.resolve().is_relative_to(directory) or not source.exists():
                raise APIError(404, "Artifact not found")
            content = gzip.decompress(source.read_bytes())
        elif selected.is_file():
            content = selected.read_bytes()
        else:
            raise APIError(404, "Artifact not found")
        mime = "application/gzip" if artifact.endswith(".gz") else "text/plain; charset=utf-8"
        return content, mime, artifact


class ProductServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def server_close(self):
        super().server_close()
        if hasattr(self, "state_lock"):
            self.state_lock.close()


def make_server(app: FactoryApp, host: str = "127.0.0.1", port: int = 8765,
                web_dir: Path | None = None) -> ProductServer:
    if host not in {"127.0.0.1", "localhost"}:
        raise ValueError("Bind the product to 127.0.0.1 or localhost; use SSH forwarding for remote access")
    web = Path(web_dir or app.root / "web/dist/local").resolve()

    class Handler(BaseHTTPRequestHandler):
        server_version = "OPTLIB/" + version.release()["version"]

        def setup(self):
            super().setup()
            self.connection.settimeout(15)

        def log_message(self, format, *args):
            # BaseHTTPRequestHandler's formatted request line includes the query;
            # never log it because bootstrap URLs carry a local access token.
            route = json.dumps(self.path.split("?")[0])
            sys.stderr.write(f"[{now()}] {self.command} {route}\n")

        def _headers_valid(self, write: bool = False):
            hosts = self.headers.get_all("Host", [])
            if len(hosts) != 1:
                raise APIError(403, "A localhost Host header is required")
            host_header = hosts[0]
            try:
                parsed = urlsplit("http://" + host_header)
                if (parsed.hostname not in {"localhost", "127.0.0.1"} or parsed.username or parsed.password
                        or parsed.path or parsed.query or parsed.fragment):
                    raise ValueError
                if parsed.port is not None and not 1 <= parsed.port <= 65535:
                    raise ValueError
            except ValueError:
                raise APIError(403, "This service accepts localhost requests only") from None
            origin = self.headers.get("Origin")
            if origin and origin != "http://" + host_header:
                raise APIError(403, "Cross-origin requests are not accepted")
            if self.headers.get("Sec-Fetch-Site") == "cross-site":
                raise APIError(403, "Cross-site requests are not accepted")
            if write:
                token = self.headers.get("X-Factory-Token", "")
                if not token.isascii() or not hmac.compare_digest(token, app.csrf_token):
                    raise APIError(403, "Refresh the dashboard before changing a run")

        def _authenticated(self):
            authorization = self.headers.get("Authorization", "")
            token = authorization[7:] if authorization.startswith("Bearer ") else ""
            if not token:
                try:
                    cookies = SimpleCookie()
                    cookies.load(self.headers.get("Cookie", ""))
                    token = cookies["factory_session"].value if "factory_session" in cookies else ""
                except CookieError:
                    token = ""
            if not token.isascii() or not hmac.compare_digest(token, app.access_token):
                raise APIError(401, "Open the authenticated dashboard URL printed by the local server")

        def _bootstrap(self, parsed) -> bool:
            token = parse_qs(parsed.query).get("access_token", [None])[0]
            if parsed.path != "/" or token is None:
                return False
            if not token.isascii() or not hmac.compare_digest(token, app.access_token):
                raise APIError(401, "Invalid dashboard access token")
            self.send_response(303)
            self.send_header("Location", "/")
            self.send_header("Set-Cookie", f"factory_session={app.access_token}; Path=/; HttpOnly; SameSite=Strict")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return True

        def _reply(self, status: int, content: bytes, mime: str = "application/json", filename: str | None = None):
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "same-origin")
            self.send_header("X-Frame-Options", "DENY")
            if filename:
                self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(content)

        def _json(self, value, status=200):
            self._reply(status, json.dumps(value, allow_nan=False).encode())

        def do_HEAD(self):
            self.do_GET()

        def do_GET(self):
            try:
                self._headers_valid()
                parsed = urlsplit(self.path)
                if self._bootstrap(parsed):
                    return
                route = unquote(parsed.path)
                if route == "/api/openapi.json":
                    return self._json(openapi_document())
                if route.startswith("/api/"):
                    self._authenticated()
                if route == "/api/health":
                    return self._json(app.health())
                if route == "/api/catalog":
                    return self._json(app.catalog())
                if route == "/api/providers":
                    return self._json(app.list_providers())
                if route == "/api/runs":
                    return self._json(app.list_runs())
                if route == "/api/library":
                    return self._json(app.library_index())
                match = re.fullmatch(r"/api/runs/([A-Za-z0-9_-]+)", route)
                if match:
                    return self._json(app.detail(match[1]))
                match = re.fullmatch(r"/api/runs/([A-Za-z0-9_-]+)/instances/([0-9]+)", route)
                if match:
                    return self._json(app.instance(match[1], int(match[2])))
                match = re.fullmatch(r"/api/runs/([A-Za-z0-9_-]+)/artifacts/([A-Za-z0-9_.-]+)", route)
                if match:
                    query = parse_qs(parsed.query)
                    seed_string = query.get("seed", [None])[0]
                    if seed_string is not None and not re.fullmatch(r"[0-9]+", seed_string):
                        raise APIError(400, "Seed must be a nonnegative integer")
                    content, mime, filename = app.artifact(match[1], match[2], int(seed_string) if seed_string is not None else None)
                    return self._reply(200, content, mime, filename)
                if route.startswith("/api/"):
                    raise APIError(404, "API endpoint not found")
                segments = route.strip("/").split("/")
                if any(segment.startswith(".") for segment in segments if segment):
                    raise APIError(404, "Page not found")
                path = (web / route.lstrip("/")).resolve()
                if not path.is_relative_to(web):
                    raise APIError(404, "Page not found")
                if path.is_dir():
                    path = path / "index.html"
                if not path.is_file() and not Path(route).suffix:
                    path = web / "index.html"
                if not path.is_file():
                    raise APIError(404, "Dashboard assets not found. Build the web app before starting the product.")
                mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
                return self._reply(200, path.read_bytes(), mime)
            except APIError as exc:
                self._json({"error": str(exc)}, exc.status)
            except (OSError, ValueError, KeyError):
                self._json({"error": "Unable to read the requested local artifact"}, 500)

        def do_POST(self):
            try:
                self._headers_valid(write=True)
                self._authenticated()
                if self.headers.get("Transfer-Encoding"):
                    raise APIError(400, "Use a JSON request with Content-Length")
                if self.headers.get("Content-Type", "").split(";")[0].strip() != "application/json":
                    raise APIError(415, "Content-Type must be application/json")
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                except ValueError:
                    raise APIError(400, "Invalid Content-Length") from None
                if not 0 < length <= 65536:
                    raise APIError(413, "JSON request must contain at most 64 KB")
                try:
                    payload = json.loads(self.rfile.read(length))
                except ValueError:
                    raise APIError(400, "Invalid JSON request") from None
                route = urlsplit(self.path).path
                if route == "/api/providers":
                    return self._json(app.create_provider(payload), 201)
                if route == "/api/runs":
                    return self._json(app.create_run(payload), 201)
                match = re.fullmatch(r"/api/runs/([A-Za-z0-9_-]+)/cancel", route)
                if match:
                    return self._json(app.cancel_run(match[1]))
                raise APIError(404, "API endpoint not found")
            except APIError as exc:
                self._json({"error": str(exc)}, exc.status)
            except (OSError, ValueError, KeyError):
                self._json({"error": "The local server could not complete this request"}, 500)

    state_lock = (app.state_dir / "server.lock").open("a+")
    try:
        fcntl.flock(state_lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        state_lock.close()
        raise ValueError("A product server is already using this state directory") from None
    try:
        server = ProductServer((host, port), Handler)
    except BaseException:
        state_lock.close()
        raise
    server.state_lock = state_lock
    server.factory_app = app
    return server


def serve(host: str = "127.0.0.1", port: int = 8765, web_dir: Path | None = None,
          root: Path = ROOT, state_dir: Path | None = None, runs_dir: Path | None = None,
          credentials: Path | None = None) -> None:
    app = FactoryApp(root=root, state_dir=state_dir, runs_dir=runs_dir, credentials=credentials)
    server = make_server(app, host=host, port=port, web_dir=web_dir)
    stopped = threading.Event()

    def maintain():
        while not stopped.is_set():
            try:
                app.maintain()
            except (OSError, APIError, ValueError):
                # A transient filesystem error must not terminate the dashboard.
                pass
            stopped.wait(5)

    maintenance = threading.Thread(target=maintain, name="factory-maintenance", daemon=True)
    maintenance.start()
    print(f"Instance Factory is ready at http://{host}:{server.server_port}/?access_token={app.access_token}", flush=True)
    available = compute.availability(app.base_config) if app.base_config else {"backend": None, "reason": "no base configuration"}
    print(f"Use SSH port forwarding to open it from your own browser. Compute backend: {available['backend']} "
          f"({available['reason']}).", flush=True)
    try:
        default = app._provider("default")
        print(f"Default provider: {default['protocol']}, model {default['model']}.", flush=True)
    except APIError as exc:
        print(str(exc), flush=True)
    try:
        server.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        pass
    finally:
        stopped.set()
        maintenance.join()
        server.server_close()
