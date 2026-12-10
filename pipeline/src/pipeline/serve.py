"""Local HTTP API of the pipeline sidecar: 127.0.0.1, random free port, stdlib only."""

import contextlib
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from importlib.metadata import version


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802 (stdlib naming)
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


def make_server() -> HTTPServer:
    return HTTPServer(("127.0.0.1", 0), _Handler)


def serve() -> int:
    server = make_server()
    print(f"PORT={server.server_address[1]}", flush=True)
    with contextlib.suppress(KeyboardInterrupt):
        server.serve_forever()
    return 0
