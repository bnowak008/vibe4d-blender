#!/bin/sh
# Run against the installable archive, including its Blender registration hooks.
set -eu
cd "$(dirname "$0")/.."
python3 -m unittest discover -s tests
python3 build.py
KILN_ZIP="$PWD/dist/kiln.zip" sh tests/blender_smoke.sh
