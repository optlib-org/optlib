"""The release lives in version.json alone: Python reads it, and the website imports the same file."""

import json
import re
from pathlib import Path

from instance_factory import version

ROOT = Path(__file__).resolve().parents[1]


def test_the_release_is_read_from_version_json(tmp_path):
    found = version.release()
    assert found == json.loads((ROOT / "version.json").read_text())
    assert re.fullmatch(r"\d+\.\d+\.\d+", found["version"]) and found["stage"]
    other = tmp_path / "version.json"
    other.write_text(json.dumps({"version": "1.2.3", "stage": "stable"}))
    assert version.release(other) == {"version": "1.2.3", "stage": "stable"}


def test_the_website_imports_the_same_file():
    source = (ROOT / "web" / "lib" / "version.ts").read_text()
    assert "from '../../version.json'" in source


def test_every_version_number_of_the_repository_is_the_release():
    import instance_factory
    from instance_factory import library

    release = version.release()["version"]
    assert instance_factory.__version__ == release and library.WORKFLOW_VERSION == release
    assert re.search(r'^version = "([^"]+)"', (ROOT / "pyproject.toml").read_text(), re.M).group(1) == release
    assert json.loads((ROOT / "web" / "package.json").read_text())["version"] == release
    lock = json.loads((ROOT / "web" / "package-lock.json").read_text())
    assert lock["version"] == release and lock["packages"][""]["version"] == release


def test_the_service_and_its_static_schema_report_the_release():
    from instance_factory import server

    release = version.release()["version"]
    document = server.openapi_document()
    assert document["info"]["version"] == release
    # web/public/openapi.json is the export of scripts/export_api_schema.py: the same document.
    assert json.loads((ROOT / "web" / "public" / "openapi.json").read_text()) == document
