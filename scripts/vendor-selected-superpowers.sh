#!/usr/bin/env bash
# Package the selected procedures from the reviewed icodex checkout.
set -euo pipefail
cd "$(dirname "$0")/.."
python3 - "${1:?Supply the icodex checkout path}" <<'PY'
import json
from pathlib import Path
import runpy
import shutil
import sys
import tempfile

source = Path(sys.argv[1]).resolve()
loader = source / ".codex-isolated/skills/_shared/superpowers.py"
if not loader.is_file():
    raise SystemExit(f"Missing icodex loader: {loader}")
api = runpy.run_path(str(loader))
cache = api["pinned_cache"]()
manifest = json.loads((cache / ".codex-plugin/plugin.json").read_text())
provenance = json.loads((cache / ".icodex-vendor-provenance.json").read_text())
if (manifest["name"], manifest["version"], provenance["source_ref"]) != (
    "superpowers", "6.3.0", "b36e0829c6d0140e93cfef2ca599b1b07d4a7797"
):
    raise SystemExit("Expected the reviewed Superpowers 6.3.0 generation")
dest = Path(".claude-isolated/skills/_shared/superpowers")
with tempfile.TemporaryDirectory(dir=dest.parent) as stage:
    root = Path(stage)
    shutil.copyfile(cache / "LICENSE", root / "LICENSE")
    (root / "VERSION").write_text(manifest["version"] + "\n")
    (root / "SOURCE").write_text(manifest["repository"] + "\n" + provenance["source_ref"] + "\n")
    for name in api["SELECTED"]:
        folder = root / name
        shutil.copytree(cache / "skills" / name, folder, ignore=shutil.ignore_patterns("SKILL.md", "__pycache__"))
        (folder / "procedure.md").write_text(api["procedure"](cache, name))
    tests = root / "test-driven-development/writing-good-tests.md"
    tests.write_text(tests.read_text().replace(" (superpowers:writing-skills)", ""))
    for path in root.rglob("*"):
        if path.is_file():
            path.write_bytes(b"\n".join(line.rstrip() for line in path.read_bytes().splitlines()).rstrip() + b"\n")
    shutil.copytree(root, dest, dirs_exist_ok=True)
PY
