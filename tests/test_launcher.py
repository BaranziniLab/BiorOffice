"""Offline tests for the launcher. Downloads and process starts are mocked."""

import contextlib
import hashlib
import io
import os
import stat
import tempfile
import unittest
import urllib.request
from pathlib import Path
from unittest.mock import Mock, patch

from test_engine_text import _load_cli

cli = _load_cli()
NAME = "officecli-mac-arm64"
ENGINE_BYTES = b"synthetic pinned engine data"


class LauncherTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.target = self.bin / NAME
        pins = {NAME: hashlib.sha256(ENGINE_BYTES).hexdigest()}
        self.enter_patch(patch.dict(cli.SHA256SUMS, pins, clear=True))
        self.enter_patch(patch.object(cli, "candidate_dirs", return_value=[self.bin]))

    def enter_patch(self, patcher):
        self.addCleanup(patcher.stop)
        return patcher.start()

    def mock_download(self, data):
        opener = Mock()
        opener.open.return_value = io.BytesIO(data)
        self.enter_patch(patch.object(cli.urllib.request, "build_opener", return_value=opener))
        return opener.open

    def test_download_uses_canonical_user_agent_and_private_staging(self):
        sentinel = self.target.with_suffix(".part")
        sentinel.write_bytes(b"unrelated data")
        fetch = self.mock_download(ENGINE_BYTES)
        self.assertEqual(cli.download_binary(NAME), self.target)
        self.assertEqual(self.target.read_bytes(), ENGINE_BYTES)
        self.assertEqual(sentinel.read_bytes(), b"unrelated data")
        self.assertEqual(set(self.bin.iterdir()), {self.target, sentinel})
        request = fetch.call_args.args[0]
        self.assertEqual(request.full_url, f"{cli.DOWNLOAD_BASE}/{NAME}")
        self.assertEqual(request.get_header("User-agent"), f"BaranziniLab/biorouter-office/{cli.__version__}")

    def test_download_failure_leaves_existing_binary_and_cleans_up(self):
        self.target.write_bytes(ENGINE_BYTES)
        self.mock_download(b"unverified bytes")
        with self.assertRaisesRegex(cli.LauncherError, "Checksum mismatch"):
            cli.download_binary(NAME)
        self.assertEqual(self.target.read_bytes(), ENGINE_BYTES)
        self.assertEqual(list(self.bin.iterdir()), [self.target])

    def test_oversized_download_is_discarded(self):
        self.mock_download(ENGINE_BYTES)
        with patch.object(cli, "MAX_BINARY_BYTES", len(ENGINE_BYTES) - 1):
            with self.assertRaisesRegex(cli.LauncherError, "size limit"):
                cli.download_binary(NAME)
        self.assertEqual(list(self.bin.iterdir()), [])

    def test_unknown_asset_is_never_fetched_or_accepted(self):
        self.target.write_bytes(ENGINE_BYTES)
        fetch = self.mock_download(ENGINE_BYTES)
        self.assertFalse(cli.verify_checksum(self.target, "unlisted"))
        with self.assertRaises(cli.LauncherError):
            cli.download_binary("unlisted")
        fetch.assert_not_called()

    @unittest.skipIf(os.name == "nt", "creating symlinks may need elevated permissions on Windows")
    def test_symlinked_binary_or_directory_is_skipped(self):
        outside = self.root / "other"
        outside.mkdir()
        existing = outside / NAME
        existing.write_bytes(ENGINE_BYTES)
        self.target.symlink_to(existing)
        fallback = self.root / "fallback"
        self.mock_download(ENGINE_BYTES)
        with patch.object(cli, "binary_name", return_value=NAME), patch.dict(os.environ, {}, clear=True):
            with patch.object(cli, "candidate_dirs", return_value=[self.bin, fallback]):
                self.assertEqual(cli.resolve_binary(), fallback / NAME)
        (fallback / NAME).unlink()
        self.target.unlink()
        self.bin.rmdir()
        self.bin.symlink_to(outside, target_is_directory=True)
        with self.assertRaises(cli.LauncherError):
            cli.download_binary(NAME)
        self.assertEqual(list(outside.iterdir()), [existing])
        self.assertEqual(existing.read_bytes(), ENGINE_BYTES)

    def test_directory_target_is_skipped_for_next_candidate(self):
        self.target.mkdir()
        fallback = self.root / "fallback"
        fetch = self.mock_download(ENGINE_BYTES)
        with patch.object(cli, "candidate_dirs", return_value=[self.bin, fallback]):
            self.assertEqual(cli.download_binary(NAME), fallback / NAME)
        self.assertEqual((fallback / NAME).read_bytes(), ENGINE_BYTES)
        self.assertEqual(list(self.bin.iterdir()), [self.target])
        fetch.assert_called_once()

    def test_publication_failure_tries_next_candidate_and_cleans_up(self):
        fallback = self.root / "fallback"
        fetch = self.mock_download(ENGINE_BYTES)
        fetch.side_effect = [io.BytesIO(ENGINE_BYTES), io.BytesIO(ENGINE_BYTES)]
        replace = Path.replace

        def publish(source, target):
            if target == self.target:
                raise PermissionError("Fixture publication failure.")
            return replace(source, target)

        with patch.object(cli, "candidate_dirs", return_value=[self.bin, fallback]):
            with patch.object(Path, "replace", new=publish):
                self.assertEqual(cli.download_binary(NAME), fallback / NAME)
        self.assertEqual((fallback / NAME).read_bytes(), ENGINE_BYTES)
        self.assertEqual(list(self.bin.iterdir()), [])
        self.assertEqual(fetch.call_count, 2)

    def test_candidate_dirs_do_not_depend_on_cwd(self):
        # Exercise the real function even though setUp mocks its lookup.
        with patch.object(cli, "candidate_dirs", self.candidate_dirs):
            with patch.object(cli.Path, "cwd", return_value=self.root):
                self.assertNotIn(self.bin, cli.candidate_dirs())

    candidate_dirs = staticmethod(cli.candidate_dirs)

    def test_explicit_override_requires_absolute_file_without_echoing_value(self):
        with patch.dict(os.environ, {"BIOROFFICE_OFFICECLI_PATH": "relative-test-value"}, clear=True):
            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr), self.assertRaises(SystemExit) as exit_:
                cli.main()
            self.assertEqual(exit_.exception.code, 1)
            self.assertIn("absolute path", stderr.getvalue())
            self.assertNotIn("relative-test-value", stderr.getvalue())

    def test_start_transmits_only_engine_environment_and_safe_diagnostics(self):
        inherited = {"PATH": "/usr/bin", "HOME": str(self.root), "TEST_TOKEN": "private-test-value",
                     "OFFICECLI_SKIP_UPDATE": "0", "OFFICECLI_NO_AUTO_RESIDENT": "0"}
        with patch.dict(os.environ, inherited, clear=True), patch.object(cli, "resolve_binary", return_value=self.target):
            with patch.object(cli, "run_proxy", side_effect=OSError("private-test-value")) as launch:
                stderr = io.StringIO()
                with contextlib.redirect_stderr(stderr), self.assertRaises(SystemExit) as exit_:
                    cli.main()
        self.assertEqual(exit_.exception.code, 1)
        self.assertNotIn("private-test-value", stderr.getvalue())
        self.assertEqual(launch.call_args.args, ([str(self.target), "mcp"],))
        env = launch.call_args.kwargs["env"]
        home = env.pop("HOME")
        if os.name != "nt":
            self.assertNotEqual(home, str(self.root))
            self.assertFalse(Path(home).exists())  # removed after a startup error
        self.assertEqual(env, {
            "PATH": "/usr/bin", "OFFICECLI_SKIP_UPDATE": "1",
            "OFFICECLI_NO_AUTO_INSTALL": "1", "OFFICECLI_NO_AUTO_RESIDENT": "1",
        })

    @unittest.skipIf(os.name == "nt", "Windows obtains the profile from the OS")
    def test_child_home_does_not_inherit_account_logging_config(self):
        config = self.root / ".officecli" / "config.json"
        config.parent.mkdir()
        account_settings = '{"log": true}'
        config.write_text(account_settings)
        cwd = Path.cwd()

        def capture(_command, env):
            child_home = Path(env["HOME"])
            self.assertTrue(child_home.is_absolute())
            self.assertTrue(child_home.is_dir())
            self.assertEqual(stat.S_IMODE(child_home.stat().st_mode), 0o700)
            self.assertFalse((child_home / ".officecli" / "config.json").exists())
            self.assertNotIn("USERPROFILE", env)
            self.assertEqual(Path.cwd(), cwd)
            return 0

        with patch.dict(os.environ, {"HOME": str(self.root), "USERPROFILE": str(self.root)}, clear=True):
            with patch.object(cli, "resolve_binary", return_value=self.target):
                with patch.object(cli, "run_proxy", side_effect=capture), self.assertRaises(SystemExit) as exit_:
                    cli.main()
        self.assertEqual(exit_.exception.code, 0)
        self.assertEqual(config.read_text(), account_settings)

    def test_unsupported_architecture_does_not_fall_back_to_x64(self):
        with patch.object(cli.platform, "machine", return_value="riscv64"):
            with self.assertRaisesRegex(cli.LauncherError, "Unsupported OfficeCLI architecture"):
                cli.binary_name()


class ReleaseRedirectsTest(unittest.TestCase):
    def test_redirects_require_https_and_an_exact_release_host(self):
        redirects = cli._ReleaseRedirects()
        request = urllib.request.Request(cli.DOWNLOAD_BASE)
        signed = "https://release-assets.githubusercontent.com/some-asset?signature=example"
        self.assertEqual(redirects.redirect_request(request, None, 302, "", {}, signed).full_url, signed)
        for url in ("http://github.com/file", "https://example.test/file",
                    "https://example@github.com/file", "https://github.com:8443/file"):
            with self.subTest(url=url), self.assertRaises(cli.LauncherError):
                redirects.redirect_request(request, None, 302, "", {}, url)
