"""Standalone desktop mini-app launcher for PyOverleaf (backend + frontend)."""

from __future__ import annotations

import os
import socket
import sys
import threading
import time
import webbrowser

import uvicorn
import webview

from app.main import app


def _ensure_std_streams() -> None:
    """Prevent uvicorn logging crashes when running with PyInstaller --windowed."""
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")


def _find_available_port(preferred: int = 8000) -> int:
    """Return preferred port if free, otherwise pick an available local port."""
    for port in range(preferred, preferred + 20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            if sock.connect_ex(("127.0.0.1", port)) != 0:
                return port
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _wait_until_ready(port: int, timeout: float = 15.0) -> bool:
    """Wait until the local HTTP server accepts TCP connections."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            if sock.connect_ex(("127.0.0.1", port)) == 0:
                return True
        time.sleep(0.15)
    return False


def main() -> None:
    """Start FastAPI backend + frontend and open PyOverleaf in a native desktop window."""
    _ensure_std_streams()
    port = int(os.environ.get("PYOVERLEAF_PORT") or _find_available_port(8000))
    url = f"http://127.0.0.1:{port}"

    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", log_config=None)
    server = uvicorn.Server(config)

    if os.environ.get("PYOVERLEAF_NO_BROWSER") == "1":
        server.run()
        return

    server_thread = threading.Thread(target=server.run, daemon=True)
    server_thread.start()

    if not _wait_until_ready(port):
        server.should_exit = True
        return

    try:
        webview.settings["ALLOW_DOWNLOADS"] = True
        webview.create_window(
            "PyOverleaf — LaTeX Editor & PDF Studio",
            url,
            width=1360,
            height=860,
            min_size=(960, 640),
        )
        webview.start()
        server.should_exit = True
        server_thread.join(timeout=3.0)
    except Exception:
        webbrowser.open(url)
        server_thread.join()


if __name__ == "__main__":
    main()
