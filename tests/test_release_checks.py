"""Check release test harness behavior with fixtures and mocked MCP calls."""

import contextlib
import io
import queue
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
try:
    import check_skill_examples
    import functional_test
finally:
    sys.path.pop(0)


class ReleaseChecksTest(unittest.TestCase):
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

    def test_screenshot_caption_without_an_image_cannot_pass(self):
        mcp = functional_test.MCP.__new__(functional_test.MCP)
        mcp._rpc = Mock(return_value={"result": {"content": [{"type": "text", "text": "Done"}]}})
        with self.assertRaisesRegex(RuntimeError, "no image"):
            mcp.cli("view", "test.pptx", "screenshot")
        mcp._rpc.return_value["result"]["content"].append({"type": "image", "data": "AA=="})
        self.assertEqual(mcp.cli("view", "test.pptx", "screenshot"), "Done")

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
