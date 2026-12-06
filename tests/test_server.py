"""Product API boundaries and lifecycle; external API and scheduler are mocked."""

import copy
import gzip
import http.client
import io
import json
from pathlib import Path
import shutil
import threading
from types import SimpleNamespace
import zipfile

import pytest

from instance_factory import server, version


@pytest.fixture
def app(tmp_path, monkeypatch):
    repository = Path(__file__).resolve().parents[1]
    root = tmp_path / "project"
    (root / "configs").mkdir(parents=True)
    shutil.copy2(repository / "configs/default.json", root / "configs/default.json")
    (root / "web/dist/local").mkdir(parents=True)
    (root / "web/dist/local/index.html").write_text("<!doctype html><title>Instance Factory</title>")
    monkeypatch.setattr(server.shutil, "which", lambda command: "/test/bin/" + command)
    # The machine's Slurm account and partition, which the shipped configuration leaves to the machine.
    monkeypatch.setenv("SBATCH_ACCOUNT", "example-account")
    monkeypatch.setenv("SBATCH_PARTITION", "example-partition")
    return server.FactoryApp(root=root, runs_dir=tmp_path / "runs", credentials=provider_file(tmp_path))


def provider_file(tmp_path):
    """The service's provider file (serve --credentials), outside the repository."""
    path = tmp_path / "provider.txt"
    path.write_text('api_key = "test-secret-never-returned"\nbase_url = "https://example.invalid/v1"\n'
                    'model = "test-model"\n')
    return path


def bare_app(tmp_path):
    """A service started without --credentials: its default provider comes from the environment."""
    return server.FactoryApp(root=tmp_path / "project", state_dir=tmp_path / "bare-state", runs_dir=tmp_path / "runs")


ENVIRONMENT_PROVIDER = {"OPTLIB_BASE_URL": "https://models.example.invalid/v1", "OPTLIB_MODEL": "model-a",
                        "OPTLIB_API_KEY": "environment-secret-never-returned"}


@pytest.fixture
def client(app):
    httpd = server.make_server(app, port=0)
    worker = threading.Thread(target=httpd.serve_forever, daemon=True)
    worker.start()

    def request(method, path, body=None, headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", httpd.server_port, timeout=5)
        raw = json.dumps(body) if body is not None else None
        request_headers = {"Content-Type": "application/json", "Authorization": "Bearer " + app.access_token,
                           **(headers or {})}
        connection.request(method, path, raw, request_headers)
        response = connection.getresponse()
        content = response.read()
        result = {"status": response.status, "headers": dict(response.getheaders()), "body": content}
        if response.getheader("Content-Type", "").startswith("application/json"):
            result["json"] = json.loads(content)
        connection.close()
        return result

    yield request
    httpd.shutdown()
    httpd.server_close()
    worker.join(timeout=3)


class FakeProcess:
    counter = 90000000

    def __init__(self, cmd, **kwargs):
        self.cmd = cmd
        self.kwargs = kwargs
        self.pid = FakeProcess.counter
        FakeProcess.counter += 1
        self.returncode = None

    def poll(self):
        return self.returncode

    def wait(self, timeout=None):
        self.returncode = -15
        return self.returncode


@pytest.fixture
def processes(monkeypatch):
    launched = []

    def spawn(cmd, **kwargs):
        process = FakeProcess(cmd, **kwargs)
        launched.append(process)
        return process

    monkeypatch.setattr(server.subprocess, "Popen", spawn)
    return launched


def custom_problem(**overrides):
    return {"title": "Reentrant production planning", "description": "Plan production lots with reentrant stages and shared equipment.",
            "source_urls": ["https://example.org/production-model.pdf"],
            "data_requirements": "Generate varying lot sizes and correlated resource demand.",
            "allow_synthetic_data": True, "parameters": {"lots": 12, "stages": ["etch", "deposit", "etch"]},
            **overrides}


def run_request(**overrides):
    """A request for the full workflow on a custom problem."""
    return {"mode": "run", "problem": custom_problem(), **overrides}


def test_run_detail_reports_recorded_metrics_without_private_data(app, client, processes):
    run_id, _ = accepted_custom_run(app, processes)
    response = client("GET", f"/api/runs/{run_id}")
    assert response["status"] == 200
    detail = response["json"]
    assert detail["run"]["variables"] == 7
    assert detail["run"]["constraints"] == 9
    assert detail["run"]["can_cancel"] is False
    assert detail["instances"][0]["objective"] == pytest.approx(12.0)
    assert detail["events"] == []  # Do not invent an execution trace for a run that recorded none.
    assert b"test-secret" not in response["body"]
    assert str(app.root).encode() not in response["body"]


def test_health_exposes_presence_not_credential_values(app, client):
    response = client("GET", "/api/health")
    assert response["json"]["api_available"] is True
    assert response["json"]["can_launch"] is True
    assert response["json"]["csrf_token"] == app.csrf_token
    assert response["json"]["version"] == version.release()["version"]
    assert b"test-secret" not in response["body"]
    assert app.access_token.encode() not in response["body"]
    assert "Access-Control-Allow-Origin" not in response["headers"]


def test_private_api_requires_access_token_but_homepage_and_schema_are_public(client):
    for route in ("/api/health", "/api/runs", "/api/providers"):
        assert client("GET", route, headers={"Authorization": ""})["status"] == 401
    for route in ("/", "/docs", "/quick-start", "/api/openapi.json"):
        assert client("GET", route, headers={"Authorization": ""})["status"] == 200
    for route in ("/api.txt", "/.factory/access-token", "/../api.txt"):
        assert client("GET", route, headers={"Authorization": ""})["status"] == 404


def test_bootstrap_sets_cookie_redirects_and_never_logs_token(app, client, capsys):
    response = client("GET", "/?access_token=" + app.access_token, headers={"Authorization": ""})
    assert response["status"] == 303
    assert response["headers"]["Location"] == "/"
    cookie = response["headers"]["Set-Cookie"]
    assert "HttpOnly" in cookie and "SameSite=Strict" in cookie
    authenticated = client("GET", "/api/health", headers={"Authorization": "", "Cookie": cookie.split(";")[0]})
    assert authenticated["status"] == 200
    assert app.access_token not in capsys.readouterr().err
    assert (app.state_dir / "access-token").stat().st_mode & 0o777 == 0o600
    assert client("GET", "/?access_token=invalid", headers={"Authorization": ""})["status"] == 401


@pytest.mark.parametrize("headers", [
    {"Host": "attacker.example"},
    {"Host": "localhost.attacker.example"},
    {"Host": "localhost@attacker.example"},
    {"Origin": "https://attacker.example"},
    {"Origin": "null"},
    {"Sec-Fetch-Site": "cross-site"},
])
def test_cross_site_and_rebinding_requests_are_rejected(client, headers):
    assert client("GET", "/api/health", headers=headers)["status"] == 403


def test_mutations_require_csrf_token_and_json(app, client, processes):
    assert client("POST", "/api/runs", {})["status"] == 403
    assert client("POST", "/api/runs", {}, {"X-Factory-Token": "wrong"})["status"] == 403
    result = client("POST", "/api/runs", {}, {"X-Factory-Token": app.csrf_token, "Content-Type": "text/plain"})
    assert result["status"] == 415
    assert processes == []


def test_post_launches_existing_workflow_and_persists_configuration(app, client, processes):
    result = client("POST", "/api/runs", run_request(name="My problem", seeds=[42]),
                    {"X-Factory-Token": app.csrf_token})
    assert result["status"] == 201
    run = result["json"]["run"]
    assert run["state"] == "starting"
    assert run["variables"] is None and run["dimensions_basis"] == "pending"
    assert run["seeds"] == [42]
    process = processes[0]
    assert process.cmd[:5] == [server.sys.executable, "-u", "-m", "instance_factory", "run"]
    assert "--generator" not in process.cmd
    assert process.kwargs["start_new_session"] is True
    saved = server.read_json(app.state_dir / run["id"] / "config.json")
    assert saved["slurm"]["account"] == "example-account" and saved["slurm"]["partition"] == "example-partition"
    assert saved["slurm"]["cpus"] == 2
    assert saved["seeds"] == [42]
    assert server.read_json(app.registry_path)["runs"][run["id"]]["pid"] == process.pid


def test_api_mode_uses_private_immutable_credential_snapshot(app, processes):
    result = app.create_run(run_request())
    cmd = processes[0].cmd
    snapshot = app.state_dir / result["run"]["id"] / "credentials.json"
    assert cmd[cmd.index("--credentials") + 1] == str(snapshot)
    assert snapshot.stat().st_mode & 0o777 == 0o600
    assert server.read_json(snapshot)["api_key"] == "test-secret-never-returned"
    assert snapshot.parent.stat().st_mode & 0o777 == 0o700
    app.credentials.write_text('api_key = "changed-secret"\nbase_url = "https://example.invalid/v1"\n')
    assert server.read_json(snapshot)["api_key"] == "test-secret-never-returned"
    assert not snapshot.is_relative_to(app.runs_dir)
    assert "test-secret" not in " ".join(cmd)
    assert result["run"]["mode"] == "run"
    assert result["run"]["provider_id"] == "default"


def provider_payload(**overrides):
    return {"name": "Native provider", "protocol": "anthropic_messages", "base_url": "https://example.invalid/v1",
            "model": "native-model", "api_key": "new-provider-secret", "max_output_tokens": 8192,
            "json_mode": False, **overrides}


def test_provider_creation_stores_secret_privately_and_returns_metadata_only(app, client):
    response = client("POST", "/api/providers", provider_payload(), {"X-Factory-Token": app.csrf_token})
    assert response["status"] == 201
    provider = response["json"]["provider"]
    assert provider["name"] == "Native provider" and provider["has_api_key"] is True
    assert "api_key" not in provider
    assert b"new-provider-secret" not in response["body"]
    config_path = app.providers_dir / (provider["id"] + ".json")
    assert config_path.stat().st_mode & 0o777 == 0o600
    assert config_path.parent.stat().st_mode & 0o777 == 0o700
    assert server.read_json(config_path)["api_key"] == "new-provider-secret"
    listed = client("GET", "/api/providers")
    assert {item["id"] for item in listed["json"]["providers"]} == {"default", provider["id"]}
    assert b"new-provider-secret" not in listed["body"] and b"test-secret" not in listed["body"]
    restarted = server.FactoryApp(root=app.root, runs_dir=app.runs_dir)
    assert provider in restarted.list_providers()["providers"]


def test_provider_writes_require_authentication_and_csrf(app, client):
    assert client("POST", "/api/providers", provider_payload())["status"] == 403
    assert client("POST", "/api/providers", provider_payload(),
                  {"Authorization": "", "X-Factory-Token": app.csrf_token})["status"] == 401
    assert not list(app.providers_dir.glob("*.json"))


def test_provider_selection_controls_agent_model_and_private_snapshot(app, client, processes):
    provider = app.create_provider(provider_payload())["provider"]
    result = client("POST", "/api/runs", run_request(provider_id=provider["id"]),
                    {"X-Factory-Token": app.csrf_token})
    assert result["status"] == 201
    run_id = result["json"]["run"]["id"]
    private = app.state_dir / run_id
    config = server.read_json(private / "config.json")
    assert config["model"] == "native-model"
    assert config["provider"] == provider
    assert "new-provider-secret" not in json.dumps(config)
    assert server.read_json(private / "credentials.json")["protocol"] == "anthropic_messages"
    command = processes[0].cmd
    assert command[command.index("--credentials") + 1] == str(private / "credentials.json")
    assert result["json"]["run"]["provider_id"] == provider["id"]
    assert "new-provider-secret" not in json.dumps(app.detail(run_id))
    # Later edits to the saved provider cannot alter an already launched run.
    server.atomic_json(app.providers_dir / (provider["id"] + ".json"), provider_payload(api_key="replacement-secret"))
    assert server.read_json(private / "credentials.json")["api_key"] == "new-provider-secret"


def test_provider_configured_without_a_default_provider_can_launch(app, processes):
    app.credentials.unlink()
    assert app.health()["api_available"] is False
    provider = app.create_provider(provider_payload())["provider"]
    assert app.health()["api_available"] is True
    result = app.create_run(run_request(provider_id=provider["id"]))
    assert result["run"]["provider_id"] == provider["id"]


@pytest.mark.parametrize("payload", [
    {"mode": "generate", "provider_id": "default"},
    run_request(provider_id="../../api.txt"), run_request(provider_id=None),
])
def test_provider_selection_rejects_paths_and_wrong_mode(app, processes, payload):
    with pytest.raises(server.APIError) as error:
        app.create_run(payload)
    assert error.value.status == 400 and not processes


def test_unknown_provider_and_invalid_default_provider_do_not_start_run(app, processes):
    with pytest.raises(server.APIError) as error:
        app.create_run(run_request(provider_id="provider-" + "a" * 24))
    assert error.value.status == 404
    app.credentials.write_text('api_key = "private-invalid-key"\n')
    assert app.health()["api_available"] is False
    with pytest.raises(server.APIError) as error:
        app.create_run(run_request())
    assert error.value.status == 409 and "private-invalid-key" not in str(error.value)
    assert not processes


def test_the_default_provider_comes_from_the_environment_without_its_key(tmp_path, app, client, processes, monkeypatch):
    for name, value in ENVIRONMENT_PROVIDER.items():
        monkeypatch.setenv(name, value)
    service = bare_app(tmp_path)
    assert service.credentials is None
    listed = service.list_providers()["providers"]
    assert [(item["id"], item["name"], item["model"], item["base_url"], item["has_api_key"]) for item in listed] == [
        ("default", "Default provider", "model-a", "https://models.example.invalid/v1", True)]
    assert "environment-secret" not in json.dumps(listed) and service.health()["api_available"] is True
    run = service.create_run(run_request())["run"]
    private = service.state_dir / run["id"]
    command, environment = processes[0].cmd, processes[0].kwargs["env"]
    # The key goes to the run's private snapshot alone: not the command, its environment, the run's configuration or
    # what the API returns.
    assert server.read_json(private / "credentials.json")["api_key"] == "environment-secret-never-returned"
    assert command[command.index("--credentials") + 1] == str(private / "credentials.json")
    assert "environment-secret" not in " ".join(command)
    assert not set(environment) & set(server.ENVIRONMENT) and "environment-secret" not in json.dumps(environment)
    config = server.read_json(private / "config.json")
    assert config["model"] == "model-a" and config["provider"]["has_api_key"] is True
    assert "environment-secret" not in json.dumps(config) and "environment-secret" not in json.dumps(service.detail(run["id"]))
    # A provider file named at the start (serve --credentials) comes before the environment.
    assert app.list_providers()["providers"][0]["model"] == "test-model"


def test_without_a_provider_the_service_asks_for_one(tmp_path, app, processes, monkeypatch):
    service = bare_app(tmp_path)
    assert service.list_providers() == {"providers": []} and service.health()["api_available"] is False
    with pytest.raises(server.APIError, match="No default provider") as error:
        service.create_run(run_request())
    assert error.value.status == 404 and not processes
    # OPTLIB_CREDENTIALS names a provider file when the environment holds no provider.
    monkeypatch.setenv("OPTLIB_CREDENTIALS", str(app.credentials))
    assert service.list_providers()["providers"][0]["model"] == "test-model"
    monkeypatch.setenv("OPTLIB_CREDENTIALS", str(tmp_path / "missing.json"))
    with pytest.raises(server.APIError, match="No default provider"):
        service.create_run(run_request())


def test_an_invalid_environment_provider_names_its_variable_without_the_key(tmp_path, app, processes, monkeypatch):
    for name, value in {**ENVIRONMENT_PROVIDER, "OPTLIB_BASE_URL": "http://models.example.invalid/v1"}.items():
        monkeypatch.setenv(name, value)
    service = bare_app(tmp_path)
    assert service.list_providers() == {"providers": []}
    with pytest.raises(server.APIError, match="OPTLIB_BASE_URL: Base URL must use HTTPS") as error:
        service.create_run(run_request())
    assert error.value.status == 409 and "environment-secret" not in str(error.value) and not processes


def test_provider_input_cannot_read_or_write_arbitrary_files(app, client):
    result = client("POST", "/api/providers", provider_payload(credentials="/arbitrary/file"),
                    {"X-Factory-Token": app.csrf_token})
    assert result["status"] == 400 and not list(app.providers_dir.glob("*.json"))
    assert b"new-provider-secret" not in result["body"]


def test_the_library_endpoint_lists_every_collection_and_the_entries_of_each(app, client):
    repository = Path(__file__).resolve().parents[1]
    (app.root / "library").mkdir()
    shutil.copy2(repository / "library/collections.json", app.root / "library/collections.json")
    for collection, family in (("convex-qp", "portfolio"), ("milp", "knapsack")):
        entry = app.root / "library" / collection / family / "abc123"
        entry.mkdir(parents=True)
        (entry / "metadata.json").write_text(json.dumps({"id": f"{family}/abc123", "family_id": family,
                                                         "collection": collection}))
    result = client("GET", "/api/library")
    assert result["status"] == 200
    assert [item["id"] for item in result["json"]["collections"]] == ["milp", "convex-qp", "nonconvex-qp", "miqp", "qubo", "sdp"]
    assert [(item["collection"], item["family_id"]) for item in result["json"]["entries"]] == [
        ("milp", "knapsack"), ("convex-qp", "portfolio")]
    assert result["json"]["collections"][5]["files"][1]["name"] == "model.dat-s"


def test_public_openapi_is_static_and_documents_provider_secret_and_csrf(app, client):
    result = client("GET", "/api/openapi.json", headers={"Authorization": ""})
    schema = result["json"]
    assert result["status"] == 200 and schema["openapi"] == "3.0.3"
    assert set(schema["paths"]) >= {"/api/providers", "/api/runs", "/api/health", "/api/runs/{run_id}/cancel"}
    assert schema["components"]["schemas"]["ProviderCreate"]["properties"]["api_key"]["writeOnly"] is True
    assert "api_key" not in schema["components"]["schemas"]["Provider"]["properties"]
    assert schema["paths"]["/api/providers"]["post"]["security"][0] == {"bearerAuth": [], "csrfToken": []}
    assert app.access_token.encode() not in result["body"] and app.csrf_token.encode() not in result["body"]
    assert b"test-secret" not in result["body"]


@pytest.mark.parametrize("settings", [
    {"seeds": []}, {"seeds": [1, 1]}, {"seeds": [True]}, {"seeds": list(range(9))},
    {"seeds": [-1]}, {"profile": {"nx": 4}},
    {"solve_time_limit": 121}, {"mode": "shell"}, {"credentials": "/arbitrary/file"},
    {"generator": "/arbitrary/file"}, {"name": "bad\nname"},
])
def test_run_parameters_are_bounded_before_subprocess_launch(app, processes, settings):
    with pytest.raises(server.APIError) as error:
        app.create_run(run_request(**settings))
    assert error.value.status == 400
    assert processes == []


def test_concurrent_workflows_are_limited(app, processes):
    app.create_run(run_request(seeds=[1]))
    app.create_run(run_request(seeds=[2]))
    with pytest.raises(server.APIError, match="Two workflows") as error:
        app.create_run(run_request(seeds=[3]))
    assert error.value.status == 409
    assert len(processes) == 2


def test_missing_api_or_scheduler_prevents_launch(app, processes, monkeypatch):
    app.credentials.unlink()
    with pytest.raises(server.APIError, match="No default provider"):
        app.create_run(run_request())
    monkeypatch.setattr(server.shutil, "which", lambda command: None)
    app.base_config["compute"] = {"backend": "slurm"}  # a scheduler that is not installed here
    with pytest.raises(server.APIError, match="Compute is unavailable here .*needs sbatch"):
        app.create_run(run_request())
    assert app.health()["compute_backend"] == "slurm" and app.health()["can_launch"] is False
    assert processes == []


def test_restarted_server_marks_orphan_workflow_interrupted(app, processes):
    run_id = app.create_run(run_request())["run"]["id"]
    restarted = server.FactoryApp(root=app.root, runs_dir=app.runs_dir)
    run = restarted.detail(run_id)["run"]
    assert run["state"] == "interrupted"
    assert "orchestrator stopped" in run["message"]
    assert server.read_json(app.registry_path)["runs"][run_id]["state"] == "interrupted"


def test_partial_and_private_events_do_not_leak_diagnostics(app, processes):
    run_id = app.create_run(run_request())["run"]["id"]
    directory = Path(app.registry["runs"][run_id]["path"])
    directory.mkdir()
    (directory / "events.jsonl").write_text(json.dumps({
        "stage": "failed", "time_utc": "2026-01-01T00:00:00Z", "error": "private traceback /home/private",
    }) + '\n{"stage":')
    detail = app.detail(run_id)
    assert detail["run"]["state"] == "failed"
    assert len(detail["events"]) == 1
    assert "private traceback" not in json.dumps(detail)
    assert "error" not in detail["events"][0]


def test_cancellation_stops_only_recorded_managed_jobs(app, processes, monkeypatch):
    run_id = app.create_run(run_request())["run"]["id"]
    directory = Path(app.registry["runs"][run_id]["path"])
    server.atomic_json(directory / "attempt_0/job.json", {"job_id": "12345"})
    operations = []
    monkeypatch.setattr(server.os, "killpg", lambda pid, sig: operations.append(("killpg", pid)))

    def command(args, **kwargs):
        operations.append(args)
        return SimpleNamespace(returncode=0, stdout="12345|CANCELLED|0:15\n" if args[0] == "sacct" else "", stderr="")

    monkeypatch.setattr(server.subprocess, "run", command)
    result = app.cancel_run(run_id)
    assert result["run"]["state"] == "cancelled"
    assert ["scancel", "12345"] in operations
    assert operations[0] == ("killpg", processes[0].pid)
    assert ["squeue", "-h", "-j", "12345", "-o", "%i|%T"] in operations
    assert result["run"]["jobs"] == {"12345": "CANCELLED"}
    assert any(isinstance(item, list) and item[0] == "sacct" for item in operations)


def test_only_accepted_custom_runs_are_listed_as_read_only_archives(app):
    # The second archive is a run of the removed mining adapter.
    for name, instance in (("custom-run", "custom"), ("adapter-run", "reblock115")):
        archive = app.root / "results" / name
        archive.mkdir(parents=True)
        server.atomic_json(archive / "summary.json", {"success": True, "slurm_success": True})
        server.atomic_json(archive / "config.json", {"instance": instance, "seeds": [1]})
    restarted = server.FactoryApp(root=app.root, runs_dir=app.runs_dir)
    runs = restarted.list_runs()["runs"]
    assert [(run["name"], run["mode"], run["family"]) for run in runs] == [("Custom Run", "archive", "custom_milp")]
    with pytest.raises(server.APIError) as error:
        restarted.cancel_run(runs[0]["id"])
    assert error.value.status == 409


def test_unconfirmed_cancellation_is_not_reported_as_cancelled(app, processes, monkeypatch):
    run_id = app.create_run(run_request())["run"]["id"]
    directory = Path(app.registry["runs"][run_id]["path"])
    server.atomic_json(directory / "attempt_0/job.json", {"job_id": "12345"})
    monkeypatch.setattr(server.os, "killpg", lambda pid, sig: None)
    monkeypatch.setattr(server.subprocess, "run", lambda *args, **kwargs: SimpleNamespace(returncode=1, stdout="", stderr="Unavailable"))
    result = app.cancel_run(run_id)
    assert result["run"]["state"] == "interrupted"
    assert "not yet confirmed" in result["run"]["message"]
    assert result["run"]["can_cancel"] is True


def test_bundle_contains_only_allowlisted_files(app, processes):
    run_id, directory = accepted_custom_run(app, processes)
    snapshot = directory / "evidence/source_00.txt"
    snapshot.write_text("Production model text.")
    server.atomic_json(directory / "evidence/index.json", [{"url": "https://example.org/production-model.pdf",
                                                           "raw_path": str(snapshot), "text_path": str(snapshot)}])
    content, mime, filename = app.artifact(run_id, "bundle.zip", 42)
    assert mime == "application/zip" and filename.endswith(".zip")
    with zipfile.ZipFile(io.BytesIO(content)) as bundle:
        assert set(bundle.namelist()) == {"data.json", "solution.json", "manifest.json", "model.mps.gz", "generator.py", "summary.json",
                                          "problem.json", "discovery.json", "source_registry.json", "specification.json",
                                          "final_recipe.json", "evidence/index.json"}
        assert b"NAME" in gzip.decompress(bundle.read("model.mps.gz"))[:1000]
        assert b"test-secret" not in b"".join(bundle.read(name) for name in bundle.namelist())
        evidence = json.loads(bundle.read("evidence/index.json"))
        assert evidence and all(record["snapshot_included"] is False and "raw_path" not in record and "text_path" not in record
                                for record in evidence)


@pytest.mark.parametrize("path", [
    "/api/runs/run-1/artifacts/api.txt", "/api/runs/run-1/artifacts/../../api.txt",
    "/api/runs/run-1/artifacts/%2e%2e%2fapi.txt", "/api/runs/%2e%2e", "/%2e%2e/api.txt", "/.factory/runs.json",
])
def test_unlisted_and_traversal_downloads_are_rejected(client, path):
    assert client("GET", path)["status"] == 404


def test_instance_json_symlink_cannot_read_outside_bundle(app, processes, tmp_path):
    run_id, directory = accepted_custom_run(app, processes)
    private = tmp_path / "private.json"
    private.write_text('{"secret":"do-not-return"}')
    data = directory / "attempt_0/instances/seed_42/data.json"
    data.unlink()
    data.symlink_to(private)
    with pytest.raises(server.APIError, match="Artifact not found"):
        app.instance(run_id, 42)


def test_static_dashboard_is_served_and_external_bind_is_rejected(app, client):
    response = client("GET", "/")
    assert response["status"] == 200 and b"Instance Factory" in response["body"]
    with pytest.raises(ValueError, match="SSH forwarding"):
        server.make_server(app, host="0.0.0.0")


def completed_run(app, processes):
    """An accepted run whose summary records its instance directories and whose archive writes final_recipe.json."""
    run_id, directory = accepted_custom_run(app, processes)
    (directory / "final_recipe.json").unlink()
    summary = server.read_json(directory / "summary.json")
    server.atomic_json(directory / "summary.json", {
        **summary, "started_at": "2026-11-07T00:00:00Z",
        "instances": [{"seed": 42, "directory": str(directory / "attempt_0/instances/seed_42")}]})
    return run_id, directory


def test_accepted_run_is_archived_atomically_and_scratch_is_retained(app, processes):
    run_id, scratch = completed_run(app, processes)
    original_generator = (scratch / "generator.py").read_bytes()
    processes[0].returncode = 0
    app.maintain()
    assert run_id not in app.processes
    destination = app.durable_dir / run_id
    record = app.registry["runs"][run_id]
    assert record["state"] == "complete" and record["storage"] == "durable"
    assert Path(record["path"]) == destination
    assert scratch.exists()
    assert (destination / "generator.py").read_bytes() == original_generator
    assert (destination / "attempt_0/instances/seed_42/data.json").read_bytes() == (scratch / "attempt_0/instances/seed_42/data.json").read_bytes()
    archived = server.read_json(destination / "summary.json")
    assert archived["instances"][0]["directory"] == str(destination / "attempt_0/instances/seed_42")
    assert server.read_json(destination / "final_recipe.json")["generator_sha256"] == archived["generator_sha256"]
    assert not list(app.durable_dir.glob(".*.archiving-*"))
    assert app.detail(run_id)["run"]["storage"] == "durable"


def test_archive_failure_preserves_scratch_and_retries_after_restart(app, processes, monkeypatch):
    run_id, scratch = completed_run(app, processes)
    original_copy = server.shutil.copytree

    def fail_copy(*args, **kwargs):
        raise OSError("Storage temporarily unavailable")

    monkeypatch.setattr(server.shutil, "copytree", fail_copy)
    detail = app.detail(run_id)
    assert detail["run"]["state"] == "complete"
    assert detail["run"]["storage"] == "scratch"
    assert "Archive pending" in detail["run"]["message"]
    assert Path(app.registry["runs"][run_id]["path"]) == scratch
    assert scratch.exists() and not (app.durable_dir / run_id).exists()
    monkeypatch.setattr(server.shutil, "copytree", original_copy)
    restarted = server.FactoryApp(root=app.root, runs_dir=app.runs_dir)
    restarted.maintain()
    assert restarted.detail(run_id)["run"]["storage"] == "durable"
    assert scratch.exists()


def test_one_damaged_run_does_not_block_other_archives(app, processes):
    broken = app.create_run(run_request())["run"]["id"]
    run_id, _ = completed_run(app, processes)
    broken_path = Path(app.registry["runs"][broken]["path"])
    broken_path.mkdir()
    (broken_path / "summary.json").write_text("[]")
    app.maintain()
    assert "Unable to refresh" in app.registry["runs"][broken]["message"]
    assert app.registry["runs"][run_id]["storage"] == "durable"


def accepted_custom_run(app, processes):
    """Recorded generic acceptance fixture; no model API, generation or solving."""
    run_id = app.create_run({"mode": "run", "problem": custom_problem(), "seeds": [42]})["run"]["id"]
    directory = Path(app.registry["runs"][run_id]["path"])
    directory.mkdir()
    shutil.copy2(app.state_dir / run_id / "config.json", directory / "config.json")
    generator = 'def generate_data(seed, profile):\n    """Seeded production data."""\n    return {"seed": seed}\n\ndef build_model(data):\n    return None\n'
    (directory / "generator.py").write_text(generator)
    checksum = server.hashlib.sha256(generator.encode()).hexdigest()
    server.atomic_json(directory / "problem.json", custom_problem())
    server.atomic_json(directory / "specification.json", {"family": "reentrant_production", "objective": "minimize setup costs"})
    server.atomic_json(directory / "source_registry.json", [{"url": "https://example.org/production-model.pdf", "title": "Production model"}])
    server.atomic_json(directory / "discovery.json", {"verified_sources": ["https://example.org/production-model.pdf"],
                                                   "raw_path": "/private/source.pdf"})
    server.atomic_json(directory / "evidence/index.json", [])
    server.atomic_json(directory / "final_recipe.json", {"generator_sha256": checksum, "validation_scope": "generic algebraic checks"})
    instance = directory / "attempt_0/instances/seed_42"
    instance.mkdir(parents=True)
    data = {"host": "machine-01", "directory": str(directory), "token": 7, "error": 0.25,
            "lots": [{"id": 1, "demand": 4}]}
    # Deliberate formatting makes byte-for-byte preservation observable.
    (instance / "data.json").write_text(json.dumps(data, separators=(",", ":")) + "\n")
    (instance / "solution.json").write_text('{"assignments":{"lot_1":1},"error":0,"objective":12.0}\n')
    (instance / "model.mps.gz").write_bytes(gzip.compress(b"NAME generic-fixture\nENDATA\n"))
    server.atomic_json(instance / "manifest.json", {
        "seed": 42, "dimensions": {"variables": 7, "constraints": 9},
        "data_sha256": server.hashlib.sha256((instance / "data.json").read_bytes()).hexdigest(),
        "solver_result": {"solver_status": "optimal", "valid": True, "objective": 12.0, "gap": 0.0},
        "validation": {"scope": "generic algebraic checks", "domain_validation": "not_available"},
        "difficulty": {"tier": "medium", "solve_seconds": 14.2},
        "feasibility": {"certified": True, "basis": ["witness", "incumbent"], "witness_objective": 12.0},
    })
    server.atomic_json(directory / "summary.json", {
        "success": True, "slurm_success": True, "accepted_attempt": 0, "job_id": "12345",
        "generator_sha256": checksum, "synthetic_data": True, "family": "custom_milp",
        "validation": {"scope": "generic algebraic checks", "domain_validation": "not_available"},
    })
    return run_id, directory


def test_custom_problem_launch_accepts_unregistered_types_and_preserves_parameters(app, client, processes):
    problem = custom_problem(parameters={"host": "tool-01", "stages": ["coat", "etch", "coat"], "lots": 500})
    result = client("POST", "/api/runs", {"mode": "run", "problem": problem, "seeds": [17]},
                    {"X-Factory-Token": app.csrf_token})
    assert result["status"] == 201
    run = result["json"]["run"]
    assert run["family"] == "custom_milp" and run["problem_title"] == problem["title"]
    assert run["variables"] is None and run["constraints"] is None
    assert run["visualization"] == {"kind": "generic"}
    assert run["dimensions_basis"] == "pending"
    saved = server.read_json(app.state_dir / run["id"] / "config.json")
    assert saved["instance"] == "custom" and saved["family"] == "custom_milp"
    assert saved["profile"] == problem["parameters"] and "nx" not in saved["profile"]
    assert saved["problem"] == problem
    detail = app.detail(run["id"])
    assert detail["config"]["problem"] == problem
    assert detail["config"]["profile"]["host"] == "tool-01"
    assert detail["artifacts"] == []
    assert "--credentials" in processes[0].cmd and "--generator" not in processes[0].cmd


@pytest.mark.parametrize("payload", [
    {}, {"seeds": [1]}, {"mode": "run"}, {"mode": "run", "seeds": [1]},
    {"mode": "generate", "problem": custom_problem()},
    {"mode": "run", "problem": custom_problem(), "profile": {"nx": 4}},
    {"mode": "run", "problem": custom_problem(description="")},
    {"mode": "run", "problem": custom_problem(parameters={"bad": float("nan")})},
    {"mode": "run", "problem": custom_problem(source_urls=["http://127.0.0.1/private"])},
    {"mode": "run", "generator_run_id": "run-1"},
    {"mode": "generate", "generator_run_id": "../../api.txt"},
    {"mode": "generate", "generator_run_id": "run-1", "provider_id": "default"},
    {"mode": "generate", "generator_run_id": "run-1", "profile": {"nx": 4}},
])
def test_custom_intake_rejects_invalid_mode_parameters_and_unsafe_sources(app, processes, payload):
    with pytest.raises(server.APIError) as error:
        app.create_run(payload)
    assert error.value.status == 400 and not processes


def test_generic_results_use_actual_dimensions_and_explicit_validation_scope(app, processes):
    run_id, _ = accepted_custom_run(app, processes)
    detail = app.detail(run_id)
    assert detail["run"]["variables"] == 7 and detail["run"]["constraints"] == 9
    assert detail["run"]["dimensions_basis"] == "observed_first_instance"
    assert detail["run"]["can_reuse_generator"] is True
    assert detail["summary"]["validation"]["domain_validation"] == "not_available"
    assert detail["instances"][0]["validation"]["scope"] == "generic algebraic checks"
    assert detail["instances"][0]["tier"] == "medium"
    assert detail["instances"][0]["feasibility"] == {"certified": True, "basis": ["witness", "incumbent"], "witness_invalid": False}
    assert detail["source_registry"][0]["title"] == "Production model"
    assert "raw_path" not in detail["discovery"]
    assert {"problem.json", "discovery.json", "source_registry.json", "specification.json"} <= set(detail["artifacts"])
    assert app.instance(run_id, 42)["visualization"] == {"kind": "generic"}


def test_generic_data_and_solution_fields_and_bytes_survive_archive_and_export(app, processes):
    run_id, scratch = accepted_custom_run(app, processes)
    source = scratch / "attempt_0/instances/seed_42"
    originals = {name: (source / name).read_bytes() for name in ("data.json", "solution.json")}
    app.detail(run_id)  # Archive accepted scratch artifacts.
    instance = app.instance(run_id, 42)
    assert instance["data"]["host"] == "machine-01" and instance["data"]["token"] == 7
    assert instance["data"]["directory"] == str(scratch) and instance["data"]["error"] == 0.25
    assert instance["solution"]["error"] == 0
    for name, original in originals.items():
        assert app.artifact(run_id, name, 42)[0] == original
    assert server.hashlib.sha256(originals["data.json"]).hexdigest() == instance["manifest"]["data_sha256"]
    content = app.artifact(run_id, "bundle.zip", 42)[0]
    with zipfile.ZipFile(io.BytesIO(content)) as bundle:
        assert bundle.read("data.json") == originals["data.json"]
        assert bundle.read("solution.json") == originals["solution.json"]
        assert {"problem.json", "discovery.json", "final_recipe.json"} <= set(bundle.namelist())
        assert "validation_scope" in json.loads(bundle.read("final_recipe.json"))
        assert not any("credentials" in name or "agent_trace" in name or name.endswith(".pdf") for name in bundle.namelist())


def test_accepted_custom_generator_reuse_preserves_problem_without_provider_calls(app, processes):
    source_id, _ = accepted_custom_run(app, processes)
    result = app.create_run({"name": "Fresh instances", "mode": "generate", "generator_run_id": source_id,
                             "seeds": [71, 72], "solve_time_limit": 15})
    run = result["run"]
    assert run["family"] == "custom_milp" and run["generator_run_id"] == source_id
    config = server.read_json(app.state_dir / run["id"] / "config.json")
    assert config["problem"] == custom_problem() and config["profile"] == custom_problem()["parameters"]
    assert config["seeds"] == [71, 72] and config["solve_time_limit"] == 15
    assert "provider" not in config and run["provider_id"] is None
    assert not (app.state_dir / run["id"] / "credentials.json").exists()
    command = processes[-1].cmd
    assert "--credentials" not in command
    assert command[command.index("--generator") + 1] == str(Path(app.registry["runs"][source_id]["path"]) / "generator.py")


def test_generator_reuse_rejects_unaccepted_or_tampered_sources(app, processes):
    pending = app.create_run(run_request())["run"]["id"]
    with pytest.raises(server.APIError, match="accepted run"):
        app.create_run({"mode": "generate", "generator_run_id": pending})
    source_id, source = accepted_custom_run(app, processes)
    (source / "generator.py").write_text("# changed after acceptance\n")
    with pytest.raises(server.APIError, match="differs"):
        app.create_run({"mode": "generate", "generator_run_id": source_id})
    assert len(processes) == 2


def test_generator_reuse_requires_a_run_of_a_custom_problem(app, processes):
    source_id, source = accepted_custom_run(app, processes)
    config = server.read_json(source / "config.json")
    server.atomic_json(source / "config.json", {**config, "instance": "reblock115"})  # the removed mining adapter
    with pytest.raises(server.APIError, match="cannot be reused") as error:
        app.create_run({"mode": "generate", "generator_run_id": source_id})
    assert error.value.status == 409 and len(processes) == 1
    assert app.detail(source_id)["run"]["can_reuse_generator"] is False


def test_the_public_contract_offers_custom_problems_only(app):
    catalog = app.catalog()
    assert catalog["accepts_custom_problem"] is True
    assert catalog["capabilities"]["accepted_generator_reuse"] is True
    assert "examples" not in catalog and "families" not in catalog and "profile" not in catalog["defaults"]
    schemas = server.openapi_document()["components"]["schemas"]
    assert "problem" in schemas["RunCreate"]["properties"]
    assert "generator_run_id" in schemas["RunCreate"]["properties"]
    assert "profile" not in schemas["RunCreate"]["properties"] and "Profile" not in schemas
    assert schemas["Run"]["properties"]["variables"]["nullable"] is True


def test_generator_reuse_changes_only_declared_parameters_within_validated_ranges(app, processes):
    source_id, source = accepted_custom_run(app, processes)
    server.atomic_json(source / "parameter_schema.json", [
        {"name": "lots", "type": "integer", "default": 12, "minimum": 4, "maximum": 60, "role": "size", "adjustable": True},
        {"name": "stages", "type": "string", "default": ["etch", "deposit", "etch"], "role": "other", "adjustable": False}])
    run = app.create_run({"mode": "generate", "generator_run_id": source_id, "parameters": {"lots": 40}, "seeds": [5]})["run"]
    config = server.read_json(app.state_dir / run["id"] / "config.json")
    assert config["profile"]["lots"] == 40 and config["problem"]["parameters"]["stages"] == ["etch", "deposit", "etch"]
    assert {k: v for k, v in config["problem"].items() if k != "parameters"} == {k: v for k, v in custom_problem().items() if k != "parameters"}
    for parameters, message in (({"lots": 61}, "outside"), ({"unknown": 1}, "not declared"), ({"stages": ["etch"]}, "fixed")):
        with pytest.raises(server.APIError, match=message):
            app.create_run({"mode": "generate", "generator_run_id": source_id, "parameters": parameters})
    with pytest.raises(server.APIError, match="generator_run_id"):
        app.create_run({"mode": "generate", "parameters": {"lots": 5}})
    assert "parameters" in server.openapi_document()["components"]["schemas"]["RunCreate"]["properties"]
    assert "/api/library" in server.openapi_document()["paths"]
