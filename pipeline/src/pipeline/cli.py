"""Single CLI entry point of the pipeline. Stub: prints its version."""

from collections.abc import Sequence
from importlib.metadata import version


def main(argv: Sequence[str] | None = None) -> int:
    del argv  # no options yet
    print(f"pipeline {version('pipeline')}")
    return 0
