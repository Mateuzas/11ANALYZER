"""CLI entry point of the pipeline: no args prints the version, `serve` runs the sidecar."""

import sys
from collections.abc import Sequence
from importlib.metadata import version


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args == ["serve"]:
        from pipeline.serve import serve

        return serve()
    print(f"pipeline {version('pipeline')}")
    return 0
