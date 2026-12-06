"""Keep tests independent of this machine's compute profile and sandbox support."""
import pytest

from instance_factory import compute, machine, providers, publish, retrieval, workflow

REAL_PUBLISH = publish.Publisher.publish


@pytest.fixture(autouse=True)
def no_machine_compute_profile(tmp_path_factory, monkeypatch):
    monkeypatch.setattr(compute, "PROFILE", tmp_path_factory.getbasetemp() / "no-compute-profile.json")
    # Workflow tests mock compute jobs; whether this machine allows the sandbox is tested separately.
    monkeypatch.setattr(compute, "unshare_works", lambda: True)


@pytest.fixture(autouse=True)
def no_machine_settings(tmp_path_factory, monkeypatch):
    """This machine's variables (``machine.py``) and its model provider (``providers.ENVIRONMENT``) stay out of the
    tests; each test keeps its own record of where library entries were built."""
    for name in ("CREDENTIALS", "SCRATCH", "ENVIRONMENT", "LOGIN_HOSTS", "PROVENANCE_DIR"):
        for prefix in (machine.PREFIX, machine.EARLIER_PREFIX):
            monkeypatch.delenv(prefix + name, raising=False)
    for name in ("SBATCH_ACCOUNT", "SBATCH_PARTITION", *providers.ENVIRONMENT):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("OPTLIB_PROVENANCE_DIR", str(tmp_path_factory.mktemp("provenance")))


@pytest.fixture(autouse=True)
def workflow_runs_stop_at_acceptance(monkeypatch):
    """A workflow run in a test stops at acceptance and records that it would publish; the publish stage has its own
    tests (``Publisher`` itself is untouched)."""
    calls = []
    monkeypatch.setattr(publish.Publisher, "publish", lambda self: calls.append(self.run) or {"steps": []})
    return calls


@pytest.fixture
def real_publish(monkeypatch):
    """The publish stage as it runs, for its own tests."""
    monkeypatch.setattr(publish.Publisher, "publish", REAL_PUBLISH)


@pytest.fixture(autouse=True)
def problems_come_defined(monkeypatch):
    """Workflow tests that do not test the problem definition start from a defined problem; the definition stage has
    its own tests, which turn it on in their configuration."""
    monkeypatch.setattr(workflow, "DEFINITION_DEFAULT", "off")


@pytest.fixture(autouse=True)
def indexes_answer_without_spacing(monkeypatch):
    """Tests ask fake indexes, which need no spacing between requests; the spacing has its own test."""
    monkeypatch.setattr(retrieval, "INDEX_SPACING", {})
