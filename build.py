"""Package the Blender add-on and record the identity of the exact archive."""

import ast
import hashlib
import json
import shutil
import subprocess
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MODULES = ("api", "engine", "fonts", "llm", "operators", "packages", "ui", "utils")


def runtime_files():
    yield Path("__init__.py")
    for name in ("LICENSE", "NOTICE"):
        if (ROOT / name).is_file():
            yield Path(name)
    for module in MODULES:
        for file in sorted((ROOT / module).rglob("*")):
            path = file.relative_to(ROOT)
            if (
                not file.is_file()
                or file.is_symlink()
                or path == Path("operators/dev_reload.py")
                or any(
                    part.startswith(".") or part == "__pycache__" for part in path.parts
                )
                or file.suffix in {".pyc", ".pyo", ".swp", ".swo"}
                or file.name.endswith("~")
            ):
                continue
            yield path


def version():
    tree = ast.parse((ROOT / "__init__.py").read_text(encoding="utf-8"))
    for stmt in tree.body:
        if (
            isinstance(stmt, ast.Assign)
            and getattr(stmt.targets[0], "id", "") == "bl_info"
        ):
            return ".".join(map(str, ast.literal_eval(stmt.value)["version"]))
    raise ValueError("Missing bl_info")


def provenance():
    def git(*args):
        return subprocess.check_output(
            ["git", *args], cwd=ROOT, stderr=subprocess.DEVNULL, text=True
        ).strip()

    try:
        return git("rev-parse", "HEAD"), bool(git("status", "--porcelain"))
    except (OSError, subprocess.CalledProcessError):
        return None, None


def build_addon():
    output = ROOT / "dist"
    output.mkdir(exist_ok=True)
    release = version()
    commit, dirty = provenance()
    revision = "g" + commit[:10] if commit else "source"
    archive = output / (
        "kiln-" + release + "+" + revision + (".dirty" if dirty else "") + ".zip"
    )
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as package:
        for path in runtime_files():
            package.write(ROOT / path, "kiln/" + path.as_posix())
    shutil.copyfile(archive, output / "kiln.zip")
    info = {
        "archive": archive.name,
        "version": release,
        "sha": commit,
        "dirty": dirty,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
    }
    (output / "BUILD_INFO.json").write_text(
        json.dumps(info, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Built {archive.name} and dist/kiln.zip ({archive.stat().st_size:,} bytes)")


if __name__ == "__main__":
    build_addon()
