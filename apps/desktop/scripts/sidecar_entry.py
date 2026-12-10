"""PyInstaller entry point for the sidecar: same as the `pipeline` console script."""

from pipeline.cli import main

raise SystemExit(main())
