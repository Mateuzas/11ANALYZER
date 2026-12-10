import http.client
import json
import socket
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from collections.abc import Generator
from contextlib import contextmanager
from importlib.metadata import version

from pipeline.serve import make_server


@contextmanager
def running_server() -> Generator[int]:
    server = make_server()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        assert server.server_address[0] == "127.0.0.1"
        yield server.server_address[1]
    finally:
        server.shutdown()
        server.server_close()


def test_health_returns_ok_and_version() -> None:
    with (
        running_server() as port,
        urllib.request.urlopen(f"http://127.0.0.1:{port}/health") as resp,
    ):
        assert resp.status == 200
        assert json.load(resp) == {"status": "ok", "version": version("pipeline")}


def test_unknown_path_is_404() -> None:
    with running_server() as port:
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/nope")
        except urllib.error.HTTPError as e:
            assert e.code == 404
        else:
            raise AssertionError("expected 404")


def _get_with_host(port: int, host: str) -> int:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        conn.putrequest("GET", "/health", skip_host=True)
        conn.putheader("Host", host)
        conn.endheaders()
        return conn.getresponse().status
    finally:
        conn.close()


def test_foreign_host_header_is_403() -> None:
    with running_server() as port:
        assert _get_with_host(port, "evil.example") == 403
        assert _get_with_host(port, f"evil.example:{port}") == 403
        assert _get_with_host(port, f"localhost:{port}") == 200
        assert _get_with_host(port, f"127.0.0.1:{port}") == 200


def test_idle_connection_does_not_block_other_requests() -> None:
    with running_server() as port:
        idle = socket.create_connection(("127.0.0.1", port))
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=3) as resp:
                assert resp.status == 200
        finally:
            idle.close()


def test_serve_exits_when_stdin_closes() -> None:
    code = "from pipeline.cli import main; raise SystemExit(main(['serve']))"
    proc = subprocess.Popen(
        [sys.executable, "-c", code], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
    )
    try:
        assert proc.stdout is not None
        assert proc.stdout.readline().startswith("PORT=")
        assert proc.poll() is None  # alive while the parent holds stdin
        assert proc.stdin is not None
        proc.stdin.close()
        assert proc.wait(timeout=5) == 0
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.wait()
