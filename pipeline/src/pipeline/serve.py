"""Local HTTP API of the pipeline sidecar: 127.0.0.1, random free port, stdlib only."""

import contextlib
import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.metadata import version
from typing import cast


class _Handler(BaseHTTPRequestHandler):
    timeout = 5  # seconds per connection: one idle socket cannot hold the server

    def do_GET(self) -> None:  # noqa: N802 (stdlib naming)
        port = cast(tuple[str, int], self.server.server_address)[1]
        # Reject DNS-rebinding: a web page in the user's browser must not read this API.
        if self.headers.get("Host") not in (f"127.0.0.1:{port}", f"localhost:{port}"):
            self.send_error(403)
            return
        if self.path != "/health":
            self.send_error(404)
            return
        body = json.dumps({"status": "ok", "version": version("pipeline")}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        pass  # keep stdout clean: its first line is the port


def make_server() -> ThreadingHTTPServer:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    server.daemon_threads = True
    return server


def _exit_on_stdin_eof() -> None:
    """The shell holds our stdin pipe open; EOF means it died, so do not outlive it."""
    if sys.stdin is None or sys.stdin.isatty():
        return

    def watch() -> None:
        with contextlib.suppress(Exception):
            sys.stdin.buffer.read()
        os._exit(0)

    threading.Thread(target=watch, daemon=True).start()


def serve() -> int:
    server = make_server()
    print(f"PORT={server.server_address[1]}", flush=True)
    _exit_on_stdin_eof()
    with contextlib.suppress(KeyboardInterrupt):
        server.serve_forever()
    return 0
