"""Export the public API contract for static documentation hosts."""

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from instance_factory.server import openapi_document

destination = ROOT / "web/public/openapi.json"
destination.parent.mkdir(parents=True, exist_ok=True)
destination.write_text(json.dumps(openapi_document(), indent=2) + "\n")
print(destination.relative_to(ROOT))
