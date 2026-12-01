from __future__ import annotations

import socket
import threading
import time

import pytest

from app.app import app as flask_app
from visualtest import config as vt_config

DEMO_HOST = "127.0.0.1"
DEMO_PORT = 5055


def _port_open(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.2)
        return sock.connect_ex((host, port)) == 0


@pytest.fixture(scope="session")
def live_server() -> str:
    """Start the demo Flask app once for the whole test session.

    If something is already listening on the configured port (e.g. a
    developer running `python app/app.py` manually), that instance is
    reused instead of trying to bind again.
    """
    if not _port_open(DEMO_HOST, DEMO_PORT):
        thread = threading.Thread(
            target=lambda: flask_app.run(host=DEMO_HOST, port=DEMO_PORT, debug=False, use_reloader=False),
            daemon=True,
        )
        thread.start()

        for _ in range(100):
            if _port_open(DEMO_HOST, DEMO_PORT):
                break
            time.sleep(0.1)
        else:
            raise RuntimeError(f"Demo app did not start on {DEMO_HOST}:{DEMO_PORT} in time")

    return f"http://{DEMO_HOST}:{DEMO_PORT}"


@pytest.fixture()
def isolated_dirs(tmp_path, monkeypatch):
    """Redirect baselines/screenshots/reports to a throwaway tmp_path for
    the duration of one test, so tests never read or write the real
    project's baselines/screenshots/reports directories.
    """
    baselines = tmp_path / "baselines"
    screenshots = tmp_path / "screenshots"
    reports = tmp_path / "reports"
    archive = baselines / "_archive"

    monkeypatch.setattr(vt_config, "BASELINES_DIR", baselines)
    monkeypatch.setattr(vt_config, "SCREENSHOTS_DIR", screenshots)
    monkeypatch.setattr(vt_config, "REPORTS_DIR", reports)
    monkeypatch.setattr(vt_config, "BASELINE_ARCHIVE_DIR", archive)
    vt_config.ensure_directories()

    return {"baselines": baselines, "screenshots": screenshots, "reports": reports, "root": tmp_path}
