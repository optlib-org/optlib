"""Run browser checks against the real local API and the hosted-style sample app."""

from __future__ import annotations

from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import subprocess
import sys
import threading

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from instance_factory import machine
from instance_factory.providers import ENVIRONMENT
from instance_factory.server import FactoryApp, make_server

PLACEHOLDER_PROVIDER = {"OPTLIB_PROTOCOL": "chat_completions", "OPTLIB_BASE_URL": "https://models.example.test/v1",
                        "OPTLIB_MODEL": "qa-model", "OPTLIB_API_KEY": "qa-placeholder-key"}


def placeholder_provider() -> None:
    """The checks never call a model: the service's default provider is a placeholder in this process's environment,
    in place of any provider variable or provider file of this machine."""
    for name in (*ENVIRONMENT, "OPTLIB_CREDENTIALS", "STRATUM_CREDENTIALS"):
        os.environ.pop(name, None)
    os.environ.update(PLACEHOLDER_PROVIDER)


def main() -> int:
    if not os.environ.get("SLURM_JOB_ID"):
        raise RuntimeError("Run browser checks on a compute node using scripts/check_product.sbatch")
    output = machine.scratch() / "product-qa"
    output.mkdir(parents=True, exist_ok=True)
    placeholder_provider()
    app = FactoryApp(root=ROOT, state_dir=output / "state", runs_dir=output / "runs")
    live = make_server(app, port=0, web_dir=ROOT / "web/dist/local")

    class QuietStatic(SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

    showcase = ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietStatic, directory=str(ROOT / "web/dist/local")))
    pages_root = output / "pages-host"
    pages_root.mkdir(exist_ok=True)
    pages_prefix = machine.setting("BASE_PATH", "/optlib/").strip("/")
    if not pages_prefix or any(part in {".", ".."} for part in pages_prefix.split("/")):
        raise ValueError("Browser checks require a non-root repository path in OPTLIB_BASE_PATH")
    mount = pages_root / pages_prefix
    mount.parent.mkdir(parents=True, exist_ok=True)
    if not mount.exists():
        mount.symlink_to(ROOT / "web/dist/pages", target_is_directory=True)
    pages = ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietStatic, directory=str(pages_root)))
    servers = [live, showcase, pages]
    for server in servers:
        threading.Thread(target=server.serve_forever, daemon=True).start()
    environment = os.environ.copy()
    environment.update({
        "OPTLIB_QA_BASE_URL": f"http://127.0.0.1:{live.server_port}",
        "OPTLIB_QA_SHOWCASE_URL": f"http://127.0.0.1:{showcase.server_port}",
        "OPTLIB_QA_PAGES_URL": f"http://127.0.0.1:{pages.server_port}/{pages_prefix}/",
        "OPTLIB_QA_TOKEN": (output / "state/access-token").read_text().strip(),
        "OPTLIB_QA_OUTPUT_DIR": str(output / "test-results"),
        "OPTLIB_QA_SCREENSHOT_DIR": str(output),
    })
    try:
        return subprocess.run(["npm", "run", "test:browser"], cwd=ROOT / "web", env=environment).returncode
    finally:
        for server in servers:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    raise SystemExit(main())
