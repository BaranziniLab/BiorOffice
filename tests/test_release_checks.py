"""Check release test harness behavior with fixtures and mocked MCP calls."""

import base64
import contextlib
import io
import json
import queue
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
try:
    import check_skill_examples
    import functional_test
finally:
    sys.path.pop(0)


def _synthetic_png(*, width=1, height=1, depth=8, color=2, interlace=0,
                   scanlines=b"\x00\x10\x20\x30", compressed=None, palette=None):
    def chunk(kind, payload):
        body = kind + payload
        return struct.pack(">I", len(payload)) + body + struct.pack(">I", zlib.crc32(body))

    header = struct.pack(">IIBBBBB", width, height, depth, color, 0, 0, interlace)
    image = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
    if palette is not None:
        image += chunk(b"PLTE", palette)
    if compressed is None:
        compressed = zlib.compress(scanlines)
    return image + chunk(b"IDAT", compressed) + chunk(b"IEND", b"")


class ReleaseChecksTest(unittest.TestCase):
    def test_functional_runner_uses_the_bundle_entry_point(self):
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / "manifest.json").write_text(
                json.dumps({"entry_point": "src/bioroffice_entry.py"})
            )
            with patch.object(functional_test.subprocess, "Popen") as popen, \
                 patch.object(functional_test.threading, "Thread"), \
                 patch.object(functional_test.MCP, "_rpc", return_value={"result": {}}), \
                 patch.object(functional_test.MCP, "_notify"):
                functional_test.MCP(directory)
            self.assertEqual(popen.call_args.args[0], [
                "uv", "run", "--directory", directory, "src/bioroffice_entry.py",
            ])

    def test_mcp_request_timeout_is_reported(self):
        mcp = functional_test.MCP.__new__(functional_test.MCP)
        mcp._id = 0
        mcp._send = Mock()
        mcp.lines = Mock()
        mcp.lines.get.side_effect = queue.Empty()
        with self.assertRaisesRegex(RuntimeError, "MCP ping timed out"):
            mcp._rpc("ping", {})
        mcp._send.assert_called_once()

    def test_validation_requires_positive_engine_verdict(self):
        mcp = Mock()
        for body in ('{"success": false}', '{"text": "Everything is fine"}', '{"success": 1}'):
            mcp.cli.return_value = body
            self.assertFalse(functional_test.validate(mcp, "test.docx"))
        mcp.cli.return_value = '{"success": true, "data": []}'
        self.assertTrue(functional_test.validate(mcp, "test.docx"))
        mcp.cli.assert_called_with("validate", "test.docx", "--json")

    def test_screenshot_requires_a_complete_png_image(self):
        mcp = functional_test.MCP.__new__(functional_test.MCP)
        content = [{"type": "text", "text": "Done"}]
        mcp._rpc = Mock(return_value={"result": {"content": content}})
        png = _synthetic_png()
        image = {"type": "image", "mimeType": "image/png", "data": base64.b64encode(png).decode()}
        for name, item in (
            ("caption only", None),
            ("wrong MIME type", {**image, "mimeType": "image/jpeg"}),
            ("invalid base64", {**image, "data": "????"}),
            ("one byte", {**image, "data": "AA=="}),
            ("truncated PNG", {**image, "data": base64.b64encode(png[:-12]).decode()}),
            ("empty dimensions", {**image, "data": base64.b64encode(_synthetic_png(width=0)).decode()}),
        ):
            with self.subTest(name=name):
                content[1:] = [item] if item else []
                with self.assertRaisesRegex(RuntimeError, "no valid PNG image"):
                    mcp.cli("view", "test.pptx", "screenshot")
        content[1:] = [image]
        self.assertEqual(mcp.cli("view", "test.pptx", "screenshot"), "Done")

    def test_screenshot_rejects_invalid_png_headers_and_scanlines(self):
        mcp = functional_test.MCP.__new__(functional_test.MCP)
        for name, png in (
            ("invalid RGB depth", _synthetic_png(depth=4)),
            ("invalid interlace", _synthetic_png(interlace=2)),
            ("indexed image without palette", _synthetic_png(color=3, scanlines=b"\x00\x00")),
            ("invalid zlib stream", _synthetic_png(compressed=b"inert bytes")),
            ("truncated zlib stream", _synthetic_png(compressed=zlib.compress(b"\x00" * 4)[:-1])),
            ("unexpected zlib suffix", _synthetic_png(compressed=zlib.compress(b"\x00" * 4) + b"\x00")),
            ("short scanline", _synthetic_png(scanlines=b"\x00" * 3)),
            ("long scanline", _synthetic_png(scanlines=b"\x00" * 5)),
            ("invalid row filter", _synthetic_png(scanlines=b"\x05\x10\x20\x30")),
            ("scanlines exceed release cap", _synthetic_png(width=8192, height=8192)),
        ):
            with self.subTest(name=name):
                image = {"type": "image", "mimeType": "image/png", "data": base64.b64encode(png).decode()}
                mcp._rpc = Mock(return_value={"result": {"content": [image]}})
                with self.assertRaisesRegex(RuntimeError, "no valid PNG image"):
                    mcp.cli("view", "test.pptx", "screenshot")

    def test_screenshot_accepts_varied_png_layouts(self):
        mcp = functional_test.MCP.__new__(functional_test.MCP)
        for name, png in (
            ("packed grayscale", _synthetic_png(depth=1, color=0, scanlines=b"\x00\x80")),
            ("RGBA", _synthetic_png(color=6, scanlines=b"\x00\x10\x20\x30\xff")),
            ("indexed", _synthetic_png(depth=1, color=3, scanlines=b"\x00\x80",
                                       palette=b"\x00\x00\x00\xff\xff\xff")),
            # For this 2 by 2 RGB image, three passes have one, one, and two pixels.
            ("Adam7", _synthetic_png(width=2, height=2, interlace=1, scanlines=b"\x00" * 15)),
        ):
            with self.subTest(name=name):
                image = {"type": "image", "mimeType": "image/png", "data": base64.b64encode(png).decode()}
                mcp._rpc = Mock(return_value={"result": {"content": [image]}})
                self.assertEqual(mcp.cli("view", "test.pptx", "screenshot"), "")

    def test_examples_use_supplied_extension_and_skip_only_missing_backend(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            extension = root / "example bundle"
            skill = extension / "skills" / "test-skill"
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text(
                '```json\n{"command": "view \\"/abs/file name.pptx\\" screenshot"}\n```\n',
                encoding="utf-8",
            )
            with patch.object(check_skill_examples, "ORDER", ["test-skill"]), patch.object(
                sys, "argv", ["check_skill_examples.py", str(extension), directory]
            ), patch.object(check_skill_examples, "MCP") as client:
                mcp = client.return_value
                for error, expected in (("render failed", 1), (check_skill_examples.NO_SCREENSHOT_BACKEND, 0)):
                    mcp.cli.side_effect = RuntimeError(error)
                    with contextlib.redirect_stdout(io.StringIO()):
                        self.assertEqual(check_skill_examples.main(), expected)
                    command = mcp.cli.call_args.args
                    self.assertEqual((command[0], command[2]), ("view", "screenshot"))
                    self.assertEqual(Path(command[1]).name, "file name.pptx")
                self.assertEqual(mcp.close.call_count, 2)
