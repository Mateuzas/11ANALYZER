from importlib.metadata import version

import pytest
from pipeline.cli import main


def test_cli_prints_package_version_and_returns_zero(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == 0
    assert capsys.readouterr().out.strip() == f"pipeline {version('pipeline')}"
