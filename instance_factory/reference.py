"""Retrieve the original MIPLIB instance as a structural reference for fidelity reports.

The file is evidence for comparison only. It is never given to the model, and
generated instances are not required to match its coefficients or size.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
from pathlib import Path

from .discovery import fetch_public

MIPLIB_URL = "https://miplib.zib.de/WebData/instances/{name}.mps.gz"
MAX_REFERENCE_BYTES = 64_000_000


def fetch(name: str, run: Path) -> dict:
    """Download ``name``'s MPS into ``run/reference``; failures are recorded, not raised."""
    record = {"instance": name, "url": MIPLIB_URL.format(name=name),
              "retrieved_utc": dt.datetime.now(dt.timezone.utc).isoformat()}
    if not re.fullmatch(r"[A-Za-z0-9_.+-]{1,100}", name or ""):
        record.update(status="invalid_name")
    else:
        try:
            blob, resolved, _ = fetch_public(record["url"], max_bytes=MAX_REFERENCE_BYTES)
            if blob[:2] != b"\x1f\x8b":
                raise ValueError("Reference download is not a gzip MPS file")
            path = run / "reference" / f"{name}.mps.gz"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(blob)
            record.update(status="retrieved", resolved_url=resolved, path=str(path), bytes=len(blob),
                          sha256=hashlib.sha256(blob).hexdigest())
        except Exception as exc:  # Network or availability problems must not stop the workflow.
            record.update(status="unavailable", error=f"{type(exc).__name__}: {exc}"[:500])
    (run / "reference.json").write_text(json.dumps(record, indent=2))
    return record
