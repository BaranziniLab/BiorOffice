"""Test BRXT metadata and layout using an inert engine file."""

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(
    sys.platform != "win32"
    and all(shutil.which(tool) for tool in ("bash", "python3", "shasum")),
    "the BRXT shell builder requires bash, python3 and shasum",
)
class BrxtRecipeTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.extension = self.root / "extension"
        self.runtime = self.root / "scripts" / "brxt"

        shutil.copytree(ROOT / "scripts/brxt", self.runtime)
        shutil.copyfile(ROOT / "scripts/build_brxt.sh", self.runtime.parent / "build_brxt.sh")
        for name in (
            "manifest.json",
            "pyproject.toml",
            "src/bioroffice_entry.py",
            "src/bioroffice/__init__.py",
        ):
            file = self.extension / name
            file.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / "extension" / name, file)

        binary = b"inert engine fixture; never executed\n"
        self.write("extension/bin/officecli-mac-arm64", binary.decode())
        self.write(
            "extension/src/bioroffice/cli.py",
            f'PINNED_ENGINE = {{"officecli-mac-arm64": "{hashlib.sha256(binary).hexdigest()}"}}\n',
        )
        for name in (
            "README.md", "LICENSE", "NOTICE",
            "licenses/OfficeCLI/LICENSE", "licenses/OfficeCLI/NOTICE",
            "licenses/OfficeCLI/THIRD-PARTY-NOTICES.txt",
            "src/a.py", "src/a/member.py", "src/a/pyproject.toml", "uv.lock",
        ):
            self.write(f"extension/{name}", "Fixture input\n")

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def build(self):
        return subprocess.run(
            ["bash", str(self.runtime.parent / "build_brxt.sh")],
            cwd=self.root, capture_output=True, text=True, timeout=15,
        )

    def test_brxt_uses_virtual_metadata_without_changing_developer_project(self):
        developer = self.extension / "pyproject.toml"
        original_developer_bytes = developer.read_bytes()
        (self.runtime / "uv.lock").chmod(0o600)
        result = self.build()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(developer.read_bytes(), original_developer_bytes)
        with zipfile.ZipFile(self.root / "dist/bioroffice.brxt") as archive:
            names = archive.namelist()
            self.assertEqual(names, sorted(set(names), key=PurePosixPath))
            for name in ("pyproject.toml", "uv.lock"):
                self.assertEqual(archive.read(name), (self.runtime / name).read_bytes())
                self.assertEqual(archive.getinfo(name).external_attr >> 16, 0o100644)
            self.assertEqual(archive.read("src/a/pyproject.toml"), b"Fixture input\n")
            manifest = json.loads(archive.read("manifest.json"))
            entry = manifest["entry_point"]
            self.assertEqual(entry, "src/bioroffice_entry.py")
            self.assertEqual(archive.read(entry), (self.extension / entry).read_bytes())

    def test_builder_rejects_dependency_and_lock_drift(self):
        for file, old, new, error in (
            (self.extension / "pyproject.toml", "dependencies = []",
             'dependencies = ["fixture-dependency"]', "must not omit developer runtime dependencies"),
            (self.runtime / "pyproject.toml", "package = false",
             "package = true", "dependency-free virtual project metadata"),
            (self.runtime / "uv.lock", 'virtual = "."', 'editable = "."',
             "only the matching virtual project"),
        ):
            with self.subTest(file=file.name, invalid_value=new):
                original = file.read_text()
                self.assertIn(old, original)
                file.write_text(original.replace(old, new, 1))
                try:
                    result = self.build()
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn(error, result.stderr)
                    self.assertFalse((self.root / "dist").exists())
                finally:
                    file.write_text(original)
