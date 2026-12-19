#!/bin/sh
set -eu
root=$(cd "$(dirname "$0")/.." && pwd)
home=$(mktemp -d)
trap 'rm -rf "$home"' EXIT
if [ -n "${KILN_ZIP:-}" ]; then
    unzip -q "$KILN_ZIP" -d "$home"
else
    ln -s "$root" "$home/kiln"
fi
export KILN_TEST_ROOT="$root" KILN_ISOLATED_TEST=1 HOME="$home" TMPDIR="$home" XDG_CONFIG_HOME="$home/.config"
cd "$home"
blender -noaudio -b --factory-startup --python-exit-code 1 --python-expr "import sys,os;sys.path.insert(0,os.getcwd());exec(open(os.environ['KILN_TEST_ROOT']+'/tests/blender_smoke.py').read())"
