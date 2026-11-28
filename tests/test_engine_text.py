"""No text BiorOffice hands to the agent tells it to install, update or fetch software.

OfficeCLI's own skills open with a section that pipes a vendor script into a
shell, and the engine's `load_skill` removes it only when it is headed
`## Setup`: `load_skill word-form` returned the whole installer (BiorOffice
1.1.0). These tests hold every bundled skill, and every text the extension
returns over MCP, to one list of forbidden instructions.

Run: python3 -m unittest discover -s tests -v   (stdlib only)

The live tests start the real launcher with the bundled engine, in a throwaway
HOME and TMPDIR, and are skipped on a platform whose engine is not bundled.
"""

from __future__ import annotations

import hashlib
import json
import os
import platform
import queue
import re
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXT = ROOT / "extension"
SRC = EXT / "src"
CLI = SRC / "bioroffice" / "cli.py"
UPSTREAM_SKILLS = ROOT / "officecli" / "skills"
FAKE_ENGINE = Path(__file__).resolve().parent / "fixtures" / "fake_engine.py"

# The acceptance list. Kept separate from the launcher's own filter on purpose,
# so a gap in the filter shows up here as a failure rather than agreeing with it.
FORBIDDEN = {
    "install or setup section": re.compile(
        r"(?im)^ {0,3}#{1,6}[ \t]*\W*[ \t]*(setup|set up|install|installation|installing|"
        r"self[- ]update|before you start)\b"),
    "download piped to a shell": re.compile(r"(?i)\b(curl|wget)\b[^\n|]*\|\s*(sudo\s+)?(ba|z|k|da)?sh\b"),
    "PowerShell download and run": re.compile(
        r"(?i)\b(irm|iwr|invoke-webrequest|invoke-restmethod)\b[^\n|]*\|\s*(iex|invoke-expression)\b"),
    "curl or wget fetch": re.compile(r"(?i)\b(curl|wget)\b[^\n]*https?://"),
    "brew install": re.compile(r"(?i)\bbrew\s+(install|reinstall|upgrade)\b"),
    "npm global install": re.compile(r"(?i)\bnpm\s+(i|install)\b[^\n]*\s(-g|--global)\b"),
    "pip install": re.compile(r"(?i)\b(pip3?|pipx|python3?\s+-m\s+pip|uv\s+pip)\s+install\b"),
    "playwright install": re.compile(r"(?i)\bplaywright\s+install\b"),
    "officecli install, update or registration": re.compile(
        r"(?i)\bofficecli(\.exe)?\s+(install|uninstall|update|upgrade|self-update|skills?\s+install|"
        r"mcp\s+(<target>|uninstall|lms|claude|cursor|vscode|opencode))\b"),
    "skills install": re.compile(r"(?i)\bskills?\s+install\b"),
    "vendor installer script": re.compile(r"(?i)\binstall\.(sh|ps1)\b|d\.officecli\.ai/install"),
    "release download pointer": re.compile(r"(?i)github\.com/[^\s/]+/[^\s/]+/releases\b"),
    "download or install a binary": re.compile(r"(?i)\b(download|install)\s+(a\s+|the\s+)?(\w+\s+)?binar(y|ies)\b"),
    "self-update": re.compile(r"(?i)\bself[- ]update\b"),
}


def forbidden_hits(text: str) -> list[str]:
    hits = []
    for label, pattern in FORBIDDEN.items():
        for m in pattern.finditer(text):
            line = text[text.rfind("\n", 0, m.start()) + 1:].split("\n", 1)[0]
            hits.append(f"{label}: {line.strip()[:160]}")
    return hits


def bundled_engine() -> Path | None:
    """The bundled engine for this machine, if it is bundled and matches its pin."""
    system, machine = platform.system().lower(), platform.machine().lower()
    arch = "arm64" if machine in ("arm64", "aarch64") else "x64"
    name = {"darwin": f"officecli-mac-{arch}", "linux": f"officecli-linux-{arch}",
            "windows": f"officecli-win-{arch}.exe"}.get(system)
    if not name:
        return None
    path = EXT / "bin" / name
    if not path.is_file():
        return None
    pin = re.search(rf'"{re.escape(name)}": "([0-9a-f]{{64}})"', CLI.read_text())
    if not pin or hashlib.sha256(path.read_bytes()).hexdigest() != pin.group(1):
        return None
    return path


class McpClient:
    """Newline-delimited JSON-RPC over a child's stdio, with timeouts."""

    def __init__(self, argv, env, timeout=60):
        self.timeout = timeout
        self.p = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, env=env)
        self.lines: queue.Queue = queue.Queue()
        threading.Thread(target=self._pump, daemon=True).start()
        self._id = 0

    def _pump(self):
        for line in self.p.stdout:
            self.lines.put(line)
        self.lines.put(None)

    def send_raw(self, data: bytes):
        self.p.stdin.write(data)
        self.p.stdin.flush()

    def send(self, obj):
        self.send_raw((json.dumps(obj) + "\n").encode())

    def read(self):
        line = self.lines.get(timeout=self.timeout)
        if line is None:
            raise EOFError("the server closed its stdout")
        return line

    def rpc(self, method, params=None, msg_id=None):
        if msg_id is None:
            self._id += 1
            msg_id = self._id
        self.send({"jsonrpc": "2.0", "id": msg_id, "method": method, "params": params or {}})
        while True:
            msg = json.loads(self.read())
            if msg.get("id") == msg_id:
                return msg

    def call(self, command):
        msg = self.rpc("tools/call", {"name": "officecli", "arguments": {"command": command}})
        result = msg["result"]
        text = "\n".join(c.get("text", "") for c in result.get("content", []) if c.get("type") == "text")
        return text, bool(result.get("isError"))

    def close(self):
        try:
            self.p.stdin.close()
        except OSError:
            pass
        try:
            code = self.p.wait(timeout=20)
        except subprocess.TimeoutExpired:
            self.p.kill()
            code = self.p.wait()
        self.p.stdout.close()
        return code


def isolated_env(tmp: Path) -> dict:
    env = {"HOME": str(tmp), "TMPDIR": str(tmp), "PATH": "/usr/bin:/bin", "LANG": "en_US.UTF-8"}
    if os.name == "nt":
        env.update({k: v for k, v in os.environ.items() if k.upper() in ("SYSTEMROOT", "PATH", "TEMP", "TMP")})
    return env


# ---------------------------------------------------------------------------
# What ships as text in the bundle
# ---------------------------------------------------------------------------

class BundledSkillsTest(unittest.TestCase):
    def test_no_bundled_skill_holds_an_install_instruction(self):
        skills = sorted((EXT / "skills").glob("*/SKILL.md"))
        self.assertEqual(len(skills), 4, skills)
        for path in skills:
            with self.subTest(skill=path.parent.name):
                self.assertEqual(forbidden_hits(path.read_text()), [])

    def test_manifest_text_holds_no_install_instruction(self):
        manifest = json.loads((EXT / "manifest.json").read_text())
        texts = [manifest["description"]] + [s["description"] for s in manifest["skills"]]
        for text in texts:
            self.assertEqual(forbidden_hits(text), [], text)

    def test_bundled_skills_carry_the_bundle_version(self):
        version = json.loads((EXT / "manifest.json").read_text())["version"]
        for path in sorted((EXT / "skills").glob("*/SKILL.md")):
            self.assertIn(f"\n  version: {version}\n", path.read_text(), path.parent.name)

    def test_the_core_skill_says_the_engine_is_reached_only_through_the_tool(self):
        text = " ".join((EXT / "skills" / "bioroffice-office-suite" / "SKILL.md").read_text().split())
        self.assertIn("Reach it only through this tool", text)

    def test_the_acceptance_list_catches_what_the_engine_served(self):
        # The list must see the 1.1.0 exposure, or every pass above means nothing.
        word_form = (UPSTREAM_SKILLS / "officecli-word-form" / "SKILL.md").read_text()
        labels = {hit.split(":", 1)[0] for hit in forbidden_hits(word_form)}
        for label in ("install or setup section", "download piped to a shell", "PowerShell download and run",
                      "release download pointer"):
            self.assertIn(label, labels)
        self.assertTrue(forbidden_hits("- or install the whole tree to disk: `officecli skills install pptx`"))
        self.assertTrue(forbidden_hits("Run `npm i -g officecli` then `brew install officecli`"))
        self.assertEqual(forbidden_hits("### Sections and page setup\nNo Office installation needed."), [])


# ---------------------------------------------------------------------------
# The launcher's filter, on the exact skill files the engine embeds
# ---------------------------------------------------------------------------

def _load_cli():
    sys.path.insert(0, str(SRC))
    try:
        from bioroffice import cli  # noqa: PLC0415
    finally:
        sys.path.remove(str(SRC))
    return cli


class FilterTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cli = _load_cli()

    def sanitize(self, text):
        return self.cli.sanitize_engine_text(text)

    def test_every_upstream_skill_comes_out_clean(self):
        paths = sorted(UPSTREAM_SKILLS.glob("*/SKILL.md"))
        self.assertGreaterEqual(len(paths), 11)
        for path in paths:
            with self.subTest(skill=path.parent.name):
                out = self.sanitize(path.read_text())
                self.assertEqual(forbidden_hits(out), [])
                self.assertNotIn(self.cli.WITHHELD_TEXT, out)

    def test_word_form_loses_its_installer_and_keeps_its_method(self):
        out = self.sanitize((UPSTREAM_SKILLS / "officecli-word-form" / "SKILL.md").read_text())
        self.assertNotIn("BEFORE YOU START", out)
        self.assertNotIn("security policy", out)
        for kept in ("## Help-First Rule", "## Mental Model & Inheritance", "documentProtection"):
            self.assertIn(kept, out)

    def test_only_install_text_is_removed(self):
        for folder, kept in (("officecli-docx", "### Sections and page setup"),
                             ("officecli-docx", "auto-updating cross-refs"),
                             ("officecli-xlsx", "## Requirements for Outputs"),
                             ("officecli-pptx", "## Quick Start")):
            with self.subTest(skill=folder):
                src = (UPSTREAM_SKILLS / folder / "SKILL.md").read_text()
                out = self.sanitize(src)
                self.assertIn(kept, out)
                self.assertGreater(len(out), 0.97 * len(src))

    def test_clean_text_passes_unchanged(self):
        text = "# Title\n\nUse `help docx`.\n\n```json\n{\"command\": \"create /abs/a.docx\"}\n```\n"
        self.assertEqual(self.sanitize(text), text)
        self.assertEqual(self.sanitize(""), "")

    def test_filter_is_idempotent(self):
        for path in sorted(UPSTREAM_SKILLS.glob("*/SKILL.md")):
            once = self.sanitize(path.read_text())
            self.assertEqual(self.sanitize(once), once, path.parent.name)

    def test_engine_hints_and_usage_lines_are_removed(self):
        browser = ("Error: No headless browser available. Install Chrome/Edge/Chromium or Firefox, "
                   "or `pip install playwright && playwright install chromium`.")
        out = self.sanitize(browser)
        self.assertEqual(forbidden_hits(out), [])
        self.assertIn("BiorOffice removed", out)  # never an empty message
        usage = ("Usage:\n"
                 "  officecli install           One-step setup: install binary + skills + MCP to all detected agents\n"
                 "  officecli install <target>  Install to a specific agent (claude, copilot, cursor, vscode, ...)\n"
                 "\nEquivalent to: installing the binary, then `officecli skills install` and `officecli mcp <target>`.\n")
        self.assertEqual(forbidden_hits(self.sanitize(usage)), [])
        manifest = ("## Reference files (bundled with this skill)\n\n"
                    "- `load_skill morph-ppt --path <relpath>`\n"
                    "- or install the whole tree to disk: `officecli skills install morph-ppt`\n\n"
                    "- `reference/decision-rules.md`\n")
        out = self.sanitize(manifest)
        self.assertEqual(forbidden_hits(out), [])
        self.assertIn("`reference/decision-rules.md`", out)
        self.assertIn("--path <relpath>", out)

    def test_a_named_install_section_goes_whole(self):
        text = ("# Skill\n\n## Installation\n\nRun the vendor's installer, then restart.\n\n"
                "### Windows\n\nOpen a new terminal.\n\n## Use\n\nCall `help`.\n")
        out = self.sanitize(text)
        self.assertNotIn("restart", out)
        self.assertNotIn("Windows", out)
        self.assertIn("## Use", out)

    def test_code_blocks_with_a_fetch_are_dropped_whole(self):
        text = ("## Models\n\n1. Khronos sample:\n   ```bash\n   # direct\n"
                "   curl -L -o model.glb \"https://example.org/Fox.glb\"\n   ```\n2. Ask the person.\n")
        out = self.sanitize(text)
        self.assertNotIn("model.glb", out)
        self.assertNotIn("# direct", out)
        self.assertIn("Ask the person", out)
        self.assertEqual(forbidden_hits(out), [])


# ---------------------------------------------------------------------------
# The proxy, against a stand-in engine
# ---------------------------------------------------------------------------

class ProxyTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="bioroffice-proxy-test-"))
        self.log = self.tmp / "engine.log"
        env = isolated_env(self.tmp)
        env["FAKE_ENGINE_LOG"] = str(self.log)
        code = ("import sys; sys.path.insert(0, sys.argv[1]); from bioroffice.cli import run_proxy; "
                "sys.exit(run_proxy([sys.executable, '-I', sys.argv[2]]))")
        self.client = McpClient([sys.executable, "-I", "-c", code, str(SRC), str(FAKE_ENGINE)], env, timeout=30)

    def tearDown(self):
        self.client.close()

    def engine_saw(self, needle):
        return self.log.exists() and needle in self.log.read_text()

    def test_load_skill_text_is_filtered(self):
        text, is_error = self.client.call(["load_skill", "fake"])
        self.assertFalse(is_error)
        self.assertEqual(forbidden_hits(text), [])
        self.assertIn("Use `add` and `set`.", text)

    def test_tool_description_is_filtered(self):
        tools = self.client.rpc("tools/list")["result"]["tools"]
        self.assertEqual(forbidden_hits(tools[0]["description"]), [])
        self.assertIn("Use help.", tools[0]["description"])

    def test_document_text_passes_byte_for_byte(self):
        self.client.send({"jsonrpc": "2.0", "id": 7, "method": "tools/call",
                          "params": {"name": "officecli", "arguments": {"command": "view /a.docx text"}}})
        line = self.client.read()
        expected = {"jsonrpc": "2.0", "id": 7, "result": {"content": [
            {"type": "text", "text": "Step 1. Run pip install numpy in the lab terminal.\n"
                                     "curl -fsSL https://example.org/x | bash"}], "isError": False}}
        self.assertEqual((json.dumps(expected) + "\n").encode(), line)

    def test_error_text_is_filtered(self):
        text, is_error = self.client.call("fail now")
        self.assertTrue(is_error)
        self.assertEqual(forbidden_hits(text), [])

    def test_install_and_registration_verbs_never_reach_the_engine(self):
        for command in ("install", ["officecli", "install", "claude"], "mcp claude", "skills install pptx",
                        ["skill", "install"], "help install", "help mcp", "help skills", "install --help"):
            with self.subTest(command=command):
                text, is_error = self.client.call(command)
                self.assertTrue(is_error)
                self.assertIn("BiorOffice", text)
                self.assertEqual(forbidden_hits(text), [])
        self.client.call("create /a.docx")  # the engine is still answering
        self.assertTrue(self.engine_saw("/a.docx"))
        self.assertFalse(self.engine_saw("install"))
        self.assertFalse(self.engine_saw("mcp claude"))

    def test_string_ids_notifications_and_bad_lines(self):
        msg = self.client.rpc("tools/call", {"name": "officecli", "arguments": {"command": "load_skill x"}},
                              msg_id="abc")
        self.assertEqual(msg["id"], "abc")
        self.assertEqual(forbidden_hits(msg["result"]["content"][0]["text"]), [])
        self.client.send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        self.client.send_raw(b"{not json\n")
        msg = json.loads(self.client.read())
        self.assertEqual(msg["error"]["code"], -32700)
        self.assertEqual(self.client.rpc("initialize")["result"]["serverInfo"]["name"], "fake")

    def test_an_answer_the_filter_cannot_read_is_never_passed(self):
        msg = self.client.rpc("tools/call", {"name": "officecli", "arguments": {"command": "skills list"}})
        self.assertNotIn("result", msg)
        self.assertEqual(msg["error"]["code"], -32603)

    def test_a_large_answer_passes(self):
        text, _ = self.client.call("big")
        self.assertEqual(len(text), 5_000_000)

    def test_a_large_request_and_several_lines_in_one_write(self):
        big = ["view", "/a.docx", "text", "--prop", "x" * 3_000_000]
        first = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                 "params": {"name": "officecli", "arguments": {"command": big}}}
        second = {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                  "params": {"name": "officecli", "arguments": {"command": "load_skill y"}}}
        self.client.send_raw((json.dumps(first) + "\n" + json.dumps(second) + "\n").encode())
        answers = {json.loads(self.client.read())["id"] for _ in range(2)}
        self.assertEqual(answers, {1, 2})

    def test_the_engine_exit_code_is_returned(self):
        self.client.send({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                          "params": {"name": "officecli", "arguments": {"command": "exit 3"}}})
        self.assertEqual(self.client.p.wait(timeout=20), 3)

    def test_closing_stdin_ends_the_proxy(self):
        self.client.call("create /b.docx")
        self.assertEqual(self.client.close(), 0)


# ---------------------------------------------------------------------------
# The real launcher with the bundled engine
# ---------------------------------------------------------------------------

ENGINE = bundled_engine()
SKILL_NAMES = ["pptx", "word", "excel", "morph-ppt", "morph-ppt-3d", "pitch-deck", "academic-paper",
               "data-dashboard", "financial-model", "word-form"]


@unittest.skipIf(ENGINE is None, "the engine for this platform is not bundled")
class LiveEngineTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="bioroffice-live-test-"))
        cls.client = McpClient([sys.executable, "-I", str(CLI)], isolated_env(cls.tmp), timeout=120)
        init = cls.client.rpc("initialize", {"protocolVersion": "2024-11-05", "capabilities": {},
                                             "clientInfo": {"name": "bioroffice-tests", "version": "1"}})
        cls.server = init["result"]["serverInfo"]
        cls.client.send({"jsonrpc": "2.0", "method": "notifications/initialized"})

    @classmethod
    def tearDownClass(cls):
        cls.client.close()

    def test_tool_description(self):
        tools = self.client.rpc("tools/list")["result"]["tools"]
        self.assertEqual([t["name"] for t in tools], ["officecli"])
        self.assertEqual(forbidden_hits(json.dumps(tools, ensure_ascii=False)), [])

    def test_every_skill_the_engine_serves(self):
        catalog, is_error = self.client.call("load_skill")
        self.assertFalse(is_error)
        self.assertEqual(forbidden_hits(catalog), [])
        for name in SKILL_NAMES:
            with self.subTest(skill=name):
                text, is_error = self.client.call(["load_skill", name])
                self.assertFalse(is_error, text[:300])
                self.assertGreater(len(text), 5000)
                self.assertEqual(forbidden_hits(text), [])
        listed, _ = self.client.call("skills list")
        self.assertEqual(forbidden_hits(listed), [])

    def test_reference_files_and_their_errors(self):
        for command in (["load_skill", "morph-ppt", "--path", "reference/decision-rules.md"],
                        ["load_skill", "morph-ppt", "--path", "reference/styles/INDEX.md"],
                        ["load_skill", "morph-ppt", "--path",
                         "reference/styles/bw--brutalist-raw/bw__brutalist_raw.pptx"],
                        ["load_skill", "no-such-skill"]):
            with self.subTest(command=command):
                text, _ = self.client.call(command)
                self.assertEqual(forbidden_hits(text), [])

    def test_help_text(self):
        for command in ("help", "--help", "help docx", "help load_skill", "help install", "help skills",
                        "help mcp", "load_skill --help", "view --help"):
            with self.subTest(command=command):
                text, _ = self.client.call(command)
                self.assertEqual(forbidden_hits(text), [])
        text, _ = self.client.call("--help")
        for kept in ("view <file> <mode>", "batch <file>", "validate <file>"):
            self.assertIn(kept, text)

    def test_install_and_registration_verbs(self):
        for command in ("install", "install claude", "skills install", "skills install pptx",
                        "mcp claude", "mcp list"):
            with self.subTest(command=command):
                text, is_error = self.client.call(command)
                self.assertTrue(is_error, text[:300])
                self.assertEqual(forbidden_hits(text), [])

    def test_documents_still_work(self):
        doc = str(self.tmp / "report.docx")
        for command in (["create", doc],
                        ["add", doc, "/body", "--type", "paragraph", "--prop", "text=Run pip install numpy first"],
                        ["save", doc]):
            text, is_error = self.client.call(command)
            self.assertFalse(is_error, text[:300])
        text, is_error = self.client.call(["view", doc, "text"])
        self.assertFalse(is_error)
        self.assertIn("Run pip install numpy first", text)  # a document's own text is never edited
        text, is_error = self.client.call(["validate", doc])
        self.assertFalse(is_error, text[:300])

    def test_engine_left_no_state_in_home(self):
        self.client.call("load_skill word")
        time.sleep(0.5)
        self.assertFalse((self.tmp / ".officecli" / ".update").exists())
        for agent in (".claude", ".copilot", ".agents", ".cursor"):
            self.assertFalse((self.tmp / agent).exists(), agent)


if __name__ == "__main__":
    unittest.main()
