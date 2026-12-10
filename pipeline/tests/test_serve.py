import json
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
