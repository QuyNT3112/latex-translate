"""Standalone desktop mini-app launcher for PyOverleaf (backend + frontend)."""

from __future__ import annotations

import os
import socket
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

import uvicorn
import webview

from app.main import app


class DesktopApi:
    """Native desktop bridge exposed to frontend via window.pywebview.api."""

    def __init__(self, base_url: str) -> None:
        self._base_url = base_url
        self._window: webview.Window | None = None

    def set_window(self, window: webview.Window) -> None:
        self._window = window

    def save_from_url(
        self,
        path_and_query: str,
        default_filename: str,
        file_types: list[str] | None = None,
    ) -> dict:
        """Open native Windows Save dialog and write downloaded bytes directly to disk."""
        if not self._window:
            return {"saved": False, "error": "Window not ready"}

        downloads_dir = str(Path.home() / "Downloads")
        dialog_types = tuple(file_types) if file_types else ("All files (*.*)",)
        target = self._window.create_file_dialog(
            webview.FileDialog.SAVE,
            directory=downloads_dir,
            save_filename=default_filename,
            file_types=dialog_types,
        )
        if not target:
            return {"saved": False, "cancelled": True}

        out_path = Path(target[0] if isinstance(target, (list, tuple)) else target)
        expected_ext = Path(default_filename).suffix
        if expected_ext and out_path.suffix.lower() != expected_ext.lower():
            out_path = out_path.with_suffix(expected_ext)

        url = f"{self._base_url}{path_and_query}"
        with urllib.request.urlopen(url, timeout=120) as resp:
            out_path.write_bytes(resp.read())
        return {"saved": True, "path": str(out_path)}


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
        api = DesktopApi(url)
        win = webview.create_window(
            "PyOverleaf — LaTeX Editor & PDF Studio",
            url,
            width=1360,
            height=860,
            min_size=(960, 640),
            js_api=api,
        )
        api.set_window(win)
        webview.start()
        server.should_exit = True
        server_thread.join(timeout=3.0)
    except Exception:
        webbrowser.open(url)
        server_thread.join()


if __name__ == "__main__":
    main()
