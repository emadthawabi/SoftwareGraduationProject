"""Render the frontend in Node against the real app on the test database."""
import shutil
import socket
import subprocess
import threading
import time
from contextlib import contextmanager
from pathlib import Path

import httpx
import pytest
import uvicorn

from tests.conftest import PASSWORD

SCRIPT = Path(__file__).resolve().parents[2] / "frontend" / "tests" / "render_smoke.mjs"
ROUTES = ["#dashboard"]

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is not installed")


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@contextmanager
def live_server():
    """Run the app with uvicorn in a background thread and give its base URL."""
    from app.main import app

    port = free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    base_url = f"http://127.0.0.1:{port}"
    try:
        wait_until_up(base_url)
        yield base_url
    finally:
        server.should_exit = True
        thread.join(timeout=10)


def wait_until_up(base_url):
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        try:
            if httpx.get(f"{base_url}/api/health", trust_env=False).status_code == 200:
                return
        except httpx.TransportError:
            time.sleep(0.05)
    raise RuntimeError("The test server did not start")


def run_smoke(routes, email="admin@example.com"):
    """Render the routes as this user; fail with the script's output if any of them breaks.

    The calling test needs the `seed` fixture (or one built on it, such as `admin_client`).
    To test pages with data, create it through `admin_client` first, then call this.
    """
    with live_server() as base_url:
        result = subprocess.run(
            ["node", str(SCRIPT), "--base", base_url, "--email", email, "--password", PASSWORD,
             "--routes", ",".join(routes)],
            capture_output=True, text=True, timeout=120,
        )
    assert result.returncode == 0, f"render smoke test failed:\n{result.stdout}\n{result.stderr}"


def test_pages_render(seed):
    run_smoke(ROUTES)
