#!/usr/bin/env bash
# Build dist/bioroffice.brxt, dist/bioroffice-<version>.brxt and dist/SHA256SUMS
# from the extension/ directory.
# A .brxt is a ZIP with manifest.json, README.md, pyproject.toml, and src/ at
# the archive root. We also ship bin/ (the OfficeCLI engine), skills/, the
# extension's LICENSE and NOTICE, and OfficeCLI's LICENSE, NOTICE and
# THIRD-PARTY-NOTICES.txt under licenses/OfficeCLI/ (Apache-2.0 section 4).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
EXT="$ROOT/extension"
DIST="$ROOT/dist"
OUT="$DIST/bioroffice.brxt"

for required in manifest.json README.md pyproject.toml src LICENSE NOTICE \
    licenses/OfficeCLI/LICENSE licenses/OfficeCLI/NOTICE licenses/OfficeCLI/THIRD-PARTY-NOTICES.txt; do
  [ -e "$EXT/$required" ] || { echo "missing $EXT/$required" >&2; exit 1; }
done

# manifest.json, pyproject.toml and the package must name one version, and the
# launcher's pinned digest must match the bundled binary.
VERSION="$(python3 - "$EXT" <<'PY'
import hashlib, json, pathlib, re, sys
ext = pathlib.Path(sys.argv[1])
manifest = json.loads((ext / "manifest.json").read_text())["version"]
pyproject = re.search(r'^version = "([^"]+)"', (ext / "pyproject.toml").read_text(), re.M).group(1)
init = re.search(r'__version__ = "([^"]+)"', (ext / "src/bioroffice/__init__.py").read_text()).group(1)
if len({manifest, pyproject, init}) != 1:
    sys.exit(f"versions disagree: manifest {manifest}, pyproject {pyproject}, __init__ {init}")
cli = (ext / "src/bioroffice/cli.py").read_text()
pinned = re.search(r'"officecli-mac-arm64": "([0-9a-f]{64})"', cli).group(1)
actual = hashlib.sha256((ext / "bin/officecli-mac-arm64").read_bytes()).hexdigest()
if pinned != actual:
    sys.exit(f"bin/officecli-mac-arm64 is {actual}, cli.py pins {pinned}")
print(manifest)
PY
)"

python3 - "$EXT" "$OUT" <<'PY'
import sys, zipfile, pathlib

ext, out = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
out.parent.mkdir(parents=True, exist_ok=True)

EXCLUDE_DIRS = {".venv", "__pycache__", ".git", ".pytest_cache", "dist"}
EXCLUDE_FILES = {".DS_Store", "uv.lock"}

with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
    for path in sorted(ext.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(ext)
        if EXCLUDE_DIRS & set(rel.parts) or rel.name in EXCLUDE_FILES:
            continue
        zi = zipfile.ZipInfo.from_file(path, rel.as_posix())
        zi.compress_type = zipfile.ZIP_DEFLATED
        # Preserve the unix mode (incl. executable bit) for unzip tools that honor it.
        zi.external_attr = (path.stat().st_mode & 0xFFFF) << 16
        zf.writestr(zi, path.read_bytes())

print(f"wrote {out} ({out.stat().st_size / 1e6:.1f} MB)")
PY

# Sanity-check required entries in the archive
python3 - "$OUT" <<'PY'
import sys, zipfile
names = set(zipfile.ZipFile(sys.argv[1]).namelist())
required = ["manifest.json", "README.md", "pyproject.toml", "LICENSE", "NOTICE",
            "licenses/OfficeCLI/LICENSE", "licenses/OfficeCLI/NOTICE",
            "licenses/OfficeCLI/THIRD-PARTY-NOTICES.txt", "bin/officecli-mac-arm64"]
missing = [r for r in required if r not in names]
if not any(n.startswith("src/") for n in names):
    missing.append("src/")
if missing:
    sys.exit(f"BRXT INVALID — missing: {missing}")
print("BRXT structure OK:", sorted(n for n in names if "/" not in n))
PY

cp "$OUT" "$DIST/bioroffice-$VERSION.brxt"
( cd "$DIST" && shasum -a 256 bioroffice.brxt "bioroffice-$VERSION.brxt" > SHA256SUMS && cat SHA256SUMS )
