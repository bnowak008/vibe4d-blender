#!/bin/sh
# One fresh, empty Blender per case. No credentials, generated Python or live file.
set -eu
root=$(cd "$(dirname "$0")/.." && pwd)
out=$(mktemp -d /tmp/kiln-eval.XXXXXXXX)
echo "Results in $out"
export KILN_RESULTS="$out" KILN_ISOLATED_TEST=1
if [ "$#" -eq 0 ]; then set -- bottle garden; fi
for case_name in "$@"; do
    case "$case_name" in *[!a-z]*|'') exit 2;; esac
    export KILN_CASE="$case_name"
    home=$(mktemp -d "$out/profile.XXXXXXXX")
    export HOME="$home" TMPDIR="$home" XDG_CONFIG_HOME="$home/.config"
    unzip -q "$root/dist/kiln.zip" -d "$home"
    (cd "$home" && timeout 360 blender -b --factory-startup -t 4 --python-exit-code 1 --python-expr "import sys,os;sys.path.insert(0,os.getcwd());exec(open(sys.argv[-1]).read())" -- "$root/tests/local_benchmark.py") >"$out/$case_name.log" 2>&1 || { tail -12 "$out/$case_name.log"; exit 1; }
    cat "$out/$case_name.json"
done
