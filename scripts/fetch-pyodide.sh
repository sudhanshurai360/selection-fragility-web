#!/usr/bin/env bash
# Download a pinned Pyodide release and extract the runtime into a target dir,
# so the deployed site serves its own copy instead of a third-party CDN.
# Reproducibility / citeability: the exact bytes are fixed by $PYODIDE_VERSION.
#
# Usage: scripts/fetch-pyodide.sh <target-dir>
# The version MUST match PYODIDE_VERSION in js/engine.js.
set -euo pipefail

VER="${PYODIDE_VERSION:-v314.0.8}"      # keep in sync with js/engine.js
DEST="${1:-pyodide}"
# Pyodide publishes the full runtime as a release asset. The "full" tarball
# includes pyodide.mjs, the asm/wasm, python_stdlib.zip, pyodide-lock.json and
# every package wheel (numpy/pandas/scipy/micropip + deps) the demo needs.
URL="https://github.com/pyodide/pyodide/releases/download/${VER}/pyodide-${VER}.tar.bz2"

echo "Fetching Pyodide ${VER} -> ${DEST}"
mkdir -p "${DEST}"
tmp="$(mktemp -d)"
trap 'rm -rf "${tmp}"' EXIT

curl -fL --retry 3 -o "${tmp}/pyodide.tar.bz2" "${URL}"
tar -xjf "${tmp}/pyodide.tar.bz2" -C "${tmp}"
# the tarball extracts into a top-level "pyodide/" directory
cp -r "${tmp}/pyodide/." "${DEST}/"

echo "Self-hosted Pyodide ready in ${DEST}:"
ls -1 "${DEST}" | head -n 12
