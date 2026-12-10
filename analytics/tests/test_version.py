from importlib.metadata import version

import analytics


def test_version_matches_package_metadata() -> None:
    assert analytics.__version__ == version("analytics")
