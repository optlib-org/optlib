"""The release of OPTLIB, read from ``version.json`` at the root of the repository, which the website reads too."""

from __future__ import annotations

import json
from pathlib import Path

VERSION_FILE = Path(__file__).resolve().parents[1] / "version.json"


def release(path: Path = VERSION_FILE) -> dict[str, str]:
    """The release: its version number and its stage, such as ``{"version": "0.1.0", "stage": "beta"}``."""
    data = json.loads(path.read_text())
    return {"version": str(data["version"]), "stage": str(data["stage"])}
