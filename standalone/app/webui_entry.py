from __future__ import annotations

import argparse
import json
import mimetypes
import os
import subprocess
import sys
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

import webview
from webview.dom import DOMEventHandler

from .config import APP_AUTHOR, APP_DISPLAY_NAME, APP_VERSION, SettingsStore
from .jobs import JobManager
from .models import ExportOptions


def resource_root() -> Path:
    return Path(__file__).resolve().parent


def data_root() -> Path:
    configured = os.environ.get("PSD_EXPORTER_DATA_DIR")
    if configured:
        return Path(configured)
    return resource_root().parent / ".local"


class AppApi:
    def __init__(self, settings: SettingsStore, manager: JobManager):
        self.settings = settings
        self.manager = manager

    def get_state(self) -> dict[str, Any]:
        return {
            "product": {
                "name": APP_DISPLAY_NAME,
                "version": APP_VERSION,
                "author": APP_AUTHOR,
            },
            "options": self.settings.load().to_dict(),
            **self.manager.snapshot(),
        }

    def save_options(self, data: Any) -> dict[str, Any]:
        options = ExportOptions.from_mapping(data)
        self.settings.save(options)
        return {"options": options.to_dict()}

    def submit_drop(self, paths: list[str]) -> dict[str, Any]:
        options = self.settings.load()
        job_ids = self.manager.submit(paths, options)
        return {"accepted": len(job_ids), "jobIds": job_ids}

    def cancel_pending(self) -> dict[str, int]:
        return {"cancelled": self.manager.cancel_pending()}

    def clear_finished(self) -> dict[str, int]:
        clear = getattr(self.manager, "clear_finished", None)
        return {"cleared": clear() if clear else 0}

    def open_output(self, path: str) -> dict[str, Any]:
        target = Path(path)
        if not target.is_dir():
            return {"ok": False, "error": "输出文件夹不存在"}
        try:
            os.startfile(str(target))
        except AttributeError:
            subprocess.Popen(["explorer", str(target)])
        except OSError as exc:
            return {"ok": False, "error": str(exc)}
        return {"ok": True}


class AppServer:
    def __init__(self, web_root: Path | None = None):
        self.web_root = (web_root or self.default_web_root()).resolve()
        self.session_id = str(uuid.uuid4())
        self.first_frame_ready = False
        self.httpd: ThreadingHTTPServer | None = None
        self.thread: threading.Thread | None = None

    @staticmethod
    def default_web_root() -> Path:
        return resource_root() / "web"

    @property
    def url(self) -> str:
        if self.httpd is None:
            raise RuntimeError("Server is not started")
        return f"http://127.0.0.1:{self.httpd.server_port}"

    def start(self) -> None:
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                parsed = urlparse(self.path)
                if parsed.path == "/health":
                    self._json({"ok": True, "sessionId": owner.session_id})
                    return
                if parsed.path == "/ready":
                    self._json({"ready": True, "sessionId": owner.session_id})
                    return
                if parsed.path == "/first-frame":
                    self._json(
                        {
                            "firstFrameReady": owner.first_frame_ready,
                            "sessionId": owner.session_id,
                        }
                    )
                    return
                self._static(parsed.path)

            def do_POST(self):
                if urlparse(self.path).path == "/first-frame":
                    owner.first_frame_ready = True
                    self._json({"firstFrameReady": True, "sessionId": owner.session_id})
                    return
                self.send_error(404)

            def _json(self, payload):
                content = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(content)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(content)

            def _static(self, request_path):
                relative = unquote(request_path.lstrip("/")) or "index.html"
                if relative == "favicon.png" and owner.web_root == owner.default_web_root().resolve():
                    target = (resource_root().parent / "assets" / "icon_32.png").resolve()
                    allowed_root = resource_root().parent / "assets"
                else:
                    target = (owner.web_root / relative).resolve()
                    allowed_root = owner.web_root
                try:
                    target.relative_to(allowed_root)
                except ValueError:
                    self.send_error(403)
                    return
                if not target.is_file():
                    self.send_error(404)
                    return
                content = target.read_bytes()
                content_type = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
                self.send_response(200)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(content)))
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                self.wfile.write(content)

            def log_message(self, format, *args):
                return

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.httpd.serve_forever, name="webui-http", daemon=True)
        self.thread.start()

    def stop(self) -> None:
        if self.httpd is not None:
            self.httpd.shutdown()
            self.httpd.server_close()
        if self.thread is not None:
            self.thread.join(2)


def _write_handshake(path: Path, server: AppServer) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps({"port": server.httpd.server_port, "sessionId": server.session_id}),
        encoding="utf-8",
    )
    os.replace(temporary, path)


def run_app(handshake_file: Path | None = None, smoke_seconds: float | None = None) -> None:
    server = AppServer()
    server.start()
    manager = JobManager()
    api = AppApi(SettingsStore(data_root() / "config" / "settings.json"), manager)
    if handshake_file is not None:
        _write_handshake(handshake_file, server)

    icon = resource_root().parent / "assets" / "app.ico"
    window = webview.create_window(
        APP_DISPLAY_NAME,
        server.url,
        js_api=api,
        width=1040,
        height=760,
        min_size=(760, 600),
        hidden=True,
        background_color="#f4f4f0",
        text_select=False,
    )

    def on_loaded():
        def on_drop(event):
            files = event.get("dataTransfer", {}).get("files", [])
            paths = [entry.get("pywebviewFullPath") for entry in files]
            paths = [path for path in paths if path]
            if paths:
                api.submit_drop(paths)

        document = window.dom.document
        document.events.dragover += DOMEventHandler(lambda _: None, prevent_default=True)
        document.events.drop += DOMEventHandler(on_drop, prevent_default=True)
        window.show()
        if smoke_seconds is not None:
            threading.Timer(smoke_seconds, window.destroy).start()

    def on_closed():
        manager.shutdown()
        server.stop()

    window.events.loaded += on_loaded
    window.events.closed += on_closed
    webview.start(icon=str(icon) if icon.exists() else None, debug=False)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--handshake-file", type=Path)
    parser.add_argument("--smoke-seconds", type=float)
    args = parser.parse_args()
    run_app(args.handshake_file, args.smoke_seconds)


if __name__ == "__main__":
    main()
