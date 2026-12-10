#!/bin/sh
# Freezes the `pipeline` package with PyInstaller (--onedir) into src-tauri/binaries/.
#   pipeline-dist/                  the frozen app (executable `pipeline` + `_internal/`), bundled as a resource
#   pipeline-aarch64-apple-darwin   the Tauri externalBin: a 2-line launcher that execs the frozen executable
#                                   from Contents/Resources. externalBin takes a single file, but a PyInstaller
#                                   onedir needs its `_internal/` directory beside the executable.
# Run from the repo root (make app does).
set -eu
OUT=apps/desktop/src-tauri/binaries
rm -rf "$OUT" build/sidecar
mkdir -p "$OUT"
uv run pyinstaller --noconfirm --clean --onedir --name pipeline \
  --copy-metadata pipeline \
  --distpath "$OUT/dist-tmp" \
  --workpath build/sidecar --specpath build/sidecar \
  apps/desktop/scripts/sidecar_entry.py
mv "$OUT/dist-tmp/pipeline" "$OUT/pipeline-dist"
rmdir "$OUT/dist-tmp"
printf '#!/bin/sh\nexec "${0%%/*}/../Resources/pipeline-dist/pipeline" "$@"\n' > "$OUT/pipeline-aarch64-apple-darwin"
chmod +x "$OUT/pipeline-aarch64-apple-darwin"
