#!/bin/sh
set -eu
root=$(cd "$(dirname "$0")/.." && pwd)
export KILN_RESULTS="$(mktemp -d /tmp/kiln-studio.XXXXXXXX)"
echo "Results in $KILN_RESULTS"
export HOME="$KILN_RESULTS/profile" KILN_ISOLATED_TEST=1
mkdir "$HOME"
export TMPDIR="$HOME" XDG_CONFIG_HOME="$HOME/.config"
unzip -q "$root/dist/kiln.zip" -d "$HOME"
cd "$HOME"
blender -noaudio -b --factory-startup -t 4 --python-exit-code 1 --python-expr "import sys,os;sys.path.insert(0,os.getcwd());exec(open(sys.argv[-1]).read())" -- "$root/tests/studio.py"
