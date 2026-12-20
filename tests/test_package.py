"""Offline release checks independent of Blender and its bpy imports."""

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path


class PackageTests(unittest.TestCase):
    def test_build_without_git_excludes_developer_files(self):
        source = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in (
                "build.py",
                "__init__.py",
                "dev_clean_install.py",
                "dev_clean_install.sh",
                "operators/dev_reload.py",
                "operators/__init__.py",
                "engine/modeling.py",
                "tests/test_turn.py",
            ):
                (root / name).parent.mkdir(exist_ok=True)
                (root / name).write_bytes((source / name).read_bytes())
            subprocess.run(
                [sys.executable, "build.py"],
                cwd=root,
                check=True,
                stdout=subprocess.PIPE,
            )
            dist = root / "dist"
            info = json.loads((dist / "BUILD_INFO.json").read_text())
            archive = (dist / "kiln.zip").read_bytes()
            self.assertEqual(archive, (dist / info["archive"]).read_bytes())
            self.assertEqual(hashlib.sha256(archive).hexdigest(), info["sha256"])
            with zipfile.ZipFile(dist / "kiln.zip") as package:
                self.assertEqual(
                    set(package.namelist()),
                    {
                        "kiln/__init__.py",
                        "kiln/operators/__init__.py",
                        "kiln/engine/modeling.py",
                    },
                )
