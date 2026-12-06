"""CITATION.cff and the README's BibTeX state the release that version.json states, the one place that sets it."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_the_citation_states_the_release_of_version_json():
    release = json.loads((ROOT / "version.json").read_text())
    version = f"{release['version']}-{release['stage']}"
    citation = (ROOT / "CITATION.cff").read_text()
    assert re.search(r"^version: (\S+)$", citation, re.M).group(1) == version
    assert f"version = {{{version}}}" in (ROOT / "README.md").read_text()
