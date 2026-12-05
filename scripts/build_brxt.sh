#!/usr/bin/env bash
# Build dist/bioroffice.brxt, dist/bioroffice-<version>.brxt and dist/SHA256SUMS
# from extension/ and the locked BRXT project in scripts/brxt/.
# A .brxt is a ZIP with manifest.json, README.md, pyproject.toml, uv.lock, and src/ at
# the archive root. We also ship bin/ (the OfficeCLI engine), skills/, the
# extension's LICENSE and NOTICE, and OfficeCLI's LICENSE, NOTICE and
# THIRD-PARTY-NOTICES.txt under licenses/OfficeCLI/ (Apache-2.0 section 4).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
EXT="$ROOT/extension"
BRXT_PROJECT="$ROOT/scripts/brxt"
DIST="$ROOT/dist"
OUT="$DIST/bioroffice.brxt"

for required in manifest.json README.md pyproject.toml src LICENSE NOTICE \
    licenses/OfficeCLI/LICENSE licenses/OfficeCLI/NOTICE licenses/OfficeCLI/THIRD-PARTY-NOTICES.txt; do
  [ -e "$EXT/$required" ] || { echo "missing $EXT/$required" >&2; exit 1; }
done
for required in pyproject.toml uv.lock; do
  [ -f "$BRXT_PROJECT/$required" ] || { echo "missing $BRXT_PROJECT/$required" >&2; exit 1; }
done

# The developer project, BRXT project, lock and source must name one
# version. The launcher's pinned digest must also match the bundled binary.
VERSION="$(python3 - "$EXT" "$BRXT_PROJECT" <<'PY'
import hashlib, json, pathlib, re, sys

ext, brxt = map(pathlib.Path, sys.argv[1:])

def project_field(path, field):
    match = re.search(rf'^{re.escape(field)} = "([^"]+)"$', path.read_text(), re.M)
    if not match:
        sys.exit(f"{path}: missing {field}")
    return match.group(1)

manifest = json.loads((ext / "manifest.json").read_text())
developer = ext / "pyproject.toml"
runtime = brxt / "pyproject.toml"
lock = brxt / "uv.lock"
version = manifest["version"]
versions = {
    "developer project": project_field(developer, "version"),
    "Python package": project_field(ext / "src/bioroffice/__init__.py", "__version__"),
}
if any(value != version for value in versions.values()):
    sys.exit(f"versions disagree with manifest {version}: {versions}")
if project_field(developer, "name") != manifest["name"]:
    sys.exit("developer project name disagrees with the extension manifest")
python_range = project_field(developer, "requires-python")
project = re.search(r"(?ms)^\[project\][ \t]*\n(.*?)(?=^\[|\Z)", developer.read_text())
if not project or not re.search(r"(?m)^dependencies\s*=\s*\[\s*\]\s*$", project.group(1)):
    sys.exit("the BRXT project must not omit developer runtime dependencies")

# The BRXT project deliberately remains dependency-free and skips the developer
# package build. Validate its small canonical metadata without a TOML dependency.
expected_runtime = f'''[project]
name = "{manifest["name"]}"
version = "{version}"
requires-python = "{python_range}"
dependencies = []

[tool.uv]
package = false
'''
if runtime.read_text() != expected_runtime:
    sys.exit("BRXT project must match the dependency-free virtual project metadata")

_, separator, package = lock.read_text().partition("[[package]]")
expected_package = f'''name = "{manifest["name"]}"
version = "{version}"
source = {{ virtual = "." }}'''
if not separator or package.strip() != expected_package or project_field(lock, "requires-python") != python_range:
    sys.exit("BRXT lock must contain only the matching virtual project")
cli = (ext / "src/bioroffice/cli.py").read_text()
pinned = re.search(r'"officecli-mac-arm64": "([0-9a-f]{64})"', cli).group(1)
actual = hashlib.sha256((ext / "bin/officecli-mac-arm64").read_bytes()).hexdigest()
if pinned != actual:
    sys.exit(f"bin/officecli-mac-arm64 is {actual}, cli.py pins {pinned}")
print(version)
PY
)"

python3 - "$EXT" "$BRXT_PROJECT" "$OUT" <<'PY'
import sys, zipfile, pathlib

ext, brxt, out = map(pathlib.Path, sys.argv[1:])
out.parent.mkdir(parents=True, exist_ok=True)

EXCLUDE_DIRS = {".venv", "__pycache__", ".git", ".pytest_cache", "dist"}
EXCLUDE_FILES = {".DS_Store", "uv.lock"}

entries = {}
for path in ext.rglob("*"):
    if not path.is_file():
        continue
    rel = path.relative_to(ext)
    if EXCLUDE_DIRS & set(rel.parts) or rel.name in EXCLUDE_FILES:
        continue
    entries[rel.as_posix()] = path
project_files = {name: brxt / name for name in ("pyproject.toml", "uv.lock")}
entries.update(project_files)

with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
    for name, path in sorted(entries.items(), key=lambda item: pathlib.PurePosixPath(item[0])):
        zi = zipfile.ZipInfo.from_file(path, name)
        zi.compress_type = zipfile.ZIP_DEFLATED
        # Use the tracked regular-file mode even if uv created the lock under a
        # restrictive umask. Preserve modes for all other archive entries.
        mode = 0o100644 if name in project_files else path.stat().st_mode
        zi.external_attr = (mode & 0xFFFF) << 16
        zf.writestr(zi, path.read_bytes())

print(f"wrote {out} ({out.stat().st_size / 1e6:.1f} MB)")
PY

# Sanity-check required entries in the archive
python3 - "$OUT" <<'PY'
import json, sys, zipfile

with zipfile.ZipFile(sys.argv[1]) as bundle:
    names = set(bundle.namelist())
    entry_point = json.loads(bundle.read("manifest.json"))["entry_point"]
required = ["manifest.json", "README.md", "pyproject.toml", "uv.lock", entry_point, "LICENSE", "NOTICE",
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
