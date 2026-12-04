"""
BiorOffice — Microsoft Office automation MCP server for BioRouter.

This launcher locates the OfficeCLI engine binary (bundled with the
extension, or downloaded on first use for platforms whose binary is not
bundled), ensures it is executable, and starts ``officecli mcp``, OfficeCLI's
native MCP stdio server, as a child process.

The launcher validates MCP calls and rejects engine installation, registration,
update and response-file commands. It filters setup instructions from tool
descriptions, skills, help and errors. Successful document output
(``view``, ``get``, ``query`` and the other document verbs) passes byte for byte.
"""

import hashlib
import http.client
import json
import os
import platform
import re
import stat
import subprocess
import sys
import threading
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path
from tempfile import NamedTemporaryFile

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bioroffice import __version__

# Pinned engine release. Bump RELEASE_TAG and SHA256SUMS together.
RELEASE_TAG = "v1.0.163"
DOWNLOAD_BASE = f"https://github.com/iOfficeAI/OfficeCLI/releases/download/{RELEASE_TAG}"
DOWNLOAD_HOSTS = frozenset({"github.com", "release-assets.githubusercontent.com"})
USER_AGENT = f"BaranziniLab/biorouter-office/{__version__}"
MAX_BINARY_BYTES = 128 * 1024 * 1024

SHA256SUMS = {
    "officecli-linux-arm64": "94dd4e1e5db095d2eec691a74c6fd508bf4b651432aade07d41a217cf997ff83",
    "officecli-linux-x64": "ba4d75d293aefee222659793074d569a3f94a34a28e2894bfe6d018015cffa95",
    "officecli-mac-arm64": "12bbe7c322a4114533bcc115e8ff6255917a35de0432c85111be534c82a9cbe1",
    "officecli-mac-x64": "d9737acd91771bcdbc33850423a7edc4a805cc8dd4053a910cd88401baba630c",
    "officecli-win-arm64.exe": "0ef9eff51e2df2ee7cdbfa35e3b5660914412bd288960ce0323c43720856f7f9",
    "officecli-win-x64.exe": "8c351bff88728b538f2754bbfd3a09ea2cf6199c78a9e4feeca717d0135a9f56",
}


class LauncherError(RuntimeError):
    """A launcher diagnostic safe to show without exception details."""


def _log(msg: str) -> None:
    # stdout carries the MCP protocol; diagnostics must go to stderr.
    print(f"[bioroffice] {msg}", file=sys.stderr, flush=True)


def binary_name() -> str:
    system = platform.system().lower()
    machine = platform.machine().lower()
    if machine in ("arm64", "aarch64"):
        arch = "arm64"
    elif machine in ("x86_64", "amd64", "x64"):
        arch = "x64"
    else:
        raise LauncherError("Unsupported OfficeCLI architecture.")
    if system == "darwin":
        return f"officecli-mac-{arch}"
    if system == "linux":
        return f"officecli-linux-{arch}"
    if system == "windows":
        return f"officecli-win-{arch}.exe"
    raise LauncherError("Unsupported OfficeCLI platform.")


def candidate_dirs() -> list:
    """Locate bin/ relative to the source or the extension's virtualenv."""
    here = Path(__file__).resolve()
    prefix = Path(sys.prefix).resolve()
    roots = []
    if here.parents[1].name == "src":
        roots.append(here.parents[2])
    if prefix.name == ".venv" and here.is_relative_to(prefix):
        roots.append(prefix.parent)
    roots.append((Path.home() / ".config" / "biorouter" / "extensions" / "bioroffice").resolve())
    return [root / "bin" for root in dict.fromkeys(roots)]


def ensure_executable(path: Path) -> None:
    if os.name != "nt" and not os.access(path, os.X_OK):
        path.chmod(stat.S_IMODE(path.stat().st_mode) | stat.S_IXUSR)


def verify_checksum(path: Path, name: str) -> bool:
    expected = SHA256SUMS.get(name)
    if not expected:
        return False
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(64 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest() == expected


def _local_entry(path: Path) -> bool:
    # Refuse symlinks and paths that resolve through a different directory.
    # The installation root itself has already been resolved by candidate_dirs.
    return not path.is_symlink() and path.resolve() == path


class _ReleaseRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urllib.parse.urlsplit(newurl)
        if (target.scheme != "https" or target.hostname not in DOWNLOAD_HOSTS
                or target.netloc.lower() != target.hostname):
            raise LauncherError("OfficeCLI download redirected outside the release hosts.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download_binary(name: str) -> Path:
    """Download a pinned asset and publish it only after verification."""
    if name not in SHA256SUMS:
        raise LauncherError("No OfficeCLI download is pinned for this platform.")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _ReleaseRedirects())
    request = urllib.request.Request(f"{DOWNLOAD_BASE}/{name}", headers={"User-Agent": USER_AGENT})
    for base in candidate_dirs():
        try:
            if not _local_entry(base):
                continue
            base.mkdir(parents=True, exist_ok=True)
            target = base / name
            if not _local_entry(target):
                continue
            staging = NamedTemporaryFile(dir=base, prefix=".officecli-", delete=False)
        except OSError:
            continue
        tmp = Path(staging.name)
        try:
            with staging, opener.open(request, timeout=30) as response:
                total = 0
                for chunk in iter(lambda: response.read(64 * 1024), b""):
                    total += len(chunk)
                    if total > MAX_BINARY_BYTES:
                        raise LauncherError("OfficeCLI download exceeded the size limit.")
                    staging.write(chunk)
            if not verify_checksum(tmp, name):
                raise LauncherError("Checksum mismatch for the OfficeCLI download.")
            ensure_executable(tmp)
            tmp.replace(target)
            return target
        finally:
            tmp.unlink(missing_ok=True)
    raise LauncherError("No writable local OfficeCLI binary directory was found.")


def resolve_binary() -> Path:
    override = os.environ.get("BIOROFFICE_OFFICECLI_PATH", "").strip()
    if override:
        path = Path(override)
        if not path.is_absolute() or not path.is_file():
            raise LauncherError("BIOROFFICE_OFFICECLI_PATH must be an absolute path to an existing file.")
        path = path.resolve(strict=True)
        ensure_executable(path)
        return path

    name = binary_name()
    for base in candidate_dirs():
        try:
            path = base / name
            if _local_entry(base) and _local_entry(path) and path.is_file() and verify_checksum(path, name):
                ensure_executable(path)
                return path
        except OSError:
            continue

    _log(f"Fetching pinned OfficeCLI release {RELEASE_TAG}.")
    return download_binary(name)


# ---------------------------------------------------------------------------
# Text the engine writes for the agent
# ---------------------------------------------------------------------------
#
# OfficeCLI's skills (served by `load_skill`), its help and usage text and some
# of its error messages tell the reader to install or update OfficeCLI, to
# install skills into other agents' folders, or to fetch software. None of it
# applies under BiorOffice, and an agent with a shell that followed it would
# pipe a vendor script into a shell: in BiorOffice 1.1.0 `load_skill word-form`
# returned that installer, because the engine strips only a section headed
# `## Setup` and that skill heads its installer `## BEFORE YOU START`.

_I = re.IGNORECASE

_OFFICECLI = r"\bofficecli(-(mac|linux|win)-(arm64|x64))?(\.exe)?"
# The agents OfficeCLI's install, mcp and skills commands write into (its usage
# lists them as targets).
_AGENTS = (r"claude|copilot|codex|cursor|windsurf|vscode|opencode|openclaw|nanobot|zeroclaw|"
           r"hermes|minimax|lm studio|dsh")
_AGENT = re.compile(r"\b(" + _AGENTS + r")\b", _I)

# One line that tells the reader to install, update or fetch software.
_INSTRUCTION_PATTERNS = tuple(re.compile(p, _I) for p in (
    r"\b(curl|wget)\s+\S",
    r"\b(irm|iwr|iex|invoke-webrequest|invoke-restmethod|invoke-expression)\b",
    r"\bbrew\s+(install|reinstall|upgrade|tap)\b",
    r"\b(npm|pnpm)\s+(i|install|add|update|upgrade)\b",
    r"\byarn\s+(global\s+)?add\b",
    r"\b(pip3?|pipx)\s+install\b",
    r"\bpython3?\s+-m\s+pip\s+install\b",
    r"\buv\s+(pip|tool)\s+install\b",
    r"\bplaywright\s+install\b",
    r"\b(apt|apt-get|dnf|yum|zypper|apk|snap|winget|choco|scoop|port)\s+(install|add|upgrade)\b",
    r"\b(gem|cargo|go)\s+install\b",
    r"\bdotnet\s+tool\s+install\b",
    # The engine names itself officecli, or by its file (officecli-mac-arm64) in a usage line.
    _OFFICECLI + r"\s+(install|uninstall|update|upgrade|self-update)\b",
    _OFFICECLI + r"\s+mcp\s+(<|\[|uninstall\b|list\b|lms\b|claude\b|cursor\b|vscode\b|opencode\b)",
    _OFFICECLI + r"\s+skills?\s+(<|\[)",
    # Registering the engine with other agents' MCP clients.
    r"\b(un)?register(/unregister)?\s+officecli\b",
    r"\b(un)?regist(er|ers|ered|ering|ration)\b.*\bmcp\s+clients?\b",
    r"\bregistration\s+status\b",
    # The list of agents the engine installs into or registers with ("Targets: claude, ...").
    r"^\s*(targets|agents)\s*:.*\b(" + _AGENTS + r")\b",
    r"\bskills?\s+install\b",
    r"\binstall\s+agent\s+skill",
    r"\binstall\.(sh|ps1)\b",
    r"\bd\.officecli\.ai\b",
    r"github\.com/[^\s/]+/[^\s/]+/releases\b",
    r"\b(download|install|fetch)\s+(a\s+|an\s+|the\s+)?(\w+\s+){0,2}binar(y|ies)\b",
    r"\bself[- ]?updat(e|es|ed|ing)\b",
    r"\bofficecli\b.*\b(is\s+missing|not\s+installed|still\s+not\s+found)\b",
    r"__update-check__",
))

# A markdown section removed whole: by its title, or, for the titles in the
# second list, when it holds one of the lines above.
_SECTION_TITLE = re.compile(
    r"^(setup|set ?up|install|installation|installing|reinstall|self[- ]?update)$", _I)
_SECTION_TITLE_WORD = re.compile(
    r"\b(install|installation|installing|reinstall|self[- ]?update|download|downloads|downloading)\b", _I)
_SECTION_TITLE_IF_INSTRUCTED = re.compile(
    r"^(before you start|before you begin|getting started|prerequisites|first steps|"
    r"update|updating|upgrade|upgrading)$", _I)

_LABEL = re.compile(r"^\s*(usage|description|options|arguments|commands)\s*:\s*$", _I)
_FENCE = re.compile(r"^([ \t]*)(`{3,}|~{3,})")
_HEADING = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.*?)[ \t]*#*[ \t]*\r?$")

SECTION_NOTE = ("[BiorOffice removed a section here that does not apply: the OfficeCLI engine "
                "ships inside BiorOffice and is reached only through this tool.]")
BLOCK_NOTE = "[BiorOffice removed a command here.]"
WITHHELD_TEXT = ("BiorOffice withheld this text from the OfficeCLI engine because it held "
                 "instructions to set up software. Use the bundled bioroffice-office-suite "
                 "skill and `help` instead.")
EMPTIED_TEXT = ("[BiorOffice removed the engine's message: it only asked for software to be set "
                "up, which does not apply here.]")
NO_SCREENSHOT_BACKEND = "No headless screenshot backend is available."


def _is_instruction(line: str) -> bool:
    if any(p.search(line) for p in _INSTRUCTION_PATTERNS):
        return True
    # A line naming three or more of those agents lists install targets.
    return len({m.group(1).lower() for m in _AGENT.finditer(line)}) >= 3


def _normal_title(title: str) -> str:
    title = re.sub(r"[*_`]", "", title)
    title = re.sub(r"^[^\w]+", "", title)              # leading emoji and marks
    title = re.sub(r"(\s*\([^)]*\))+\s*$", "", title)  # trailing "(CRITICAL)"
    title = re.sub(r"[\s:.!-]+$", "", title)
    return re.sub(r"\s+", " ", title).strip()


def _fences(lines: list) -> list:
    """For each line, the (first, last) line of the fenced code block holding it."""
    owner = [None] * len(lines)
    i = 0
    while i < len(lines):
        m = _FENCE.match(lines[i])
        if not m:
            i += 1
            continue
        mark = m.group(2)
        j = i + 1
        while j < len(lines):
            c = _FENCE.match(lines[j])
            if c and c.group(2)[0] == mark[0] and len(c.group(2)) >= len(mark) \
                    and not lines[j][c.end():].strip():
                break
            j += 1
        last = min(j, len(lines) - 1)
        for k in range(i, last + 1):
            owner[k] = (i, last)
        i = last + 1
    return owner


def _sections(lines: list, fence_of: list) -> list:
    """(first line, end line exclusive, title) of every markdown section."""
    heads = []
    for k, line in enumerate(lines):
        if fence_of[k] is None:
            m = _HEADING.match(line)
            if m:
                heads.append((k, len(m.group(1)), m.group(2)))
    out = []
    for n, (start, level, title) in enumerate(heads):
        end = next((s for s, lv, _ in heads[n + 1:] if lv <= level), len(lines))
        out.append((start, end, title))
    return out


def _holds_install_text(lines: list) -> bool:
    if any(_is_instruction(line) for line in lines):
        return True
    fence_of = _fences(lines)
    for start, _end, title in _sections(lines, fence_of):
        t = _normal_title(title)
        if _SECTION_TITLE.match(t) or _SECTION_TITLE_WORD.search(t):
            return True
    return False


def sanitize_engine_text(text: str) -> str:
    """Remove every instruction to install, update or fetch software.

    A markdown section named for setup, installation, self-update or a download
    goes whole (and a "Before you start" style section that holds such a
    line); a fenced code block holding such a line goes whole; any other such
    line goes on its own. Text with nothing to remove comes back unchanged. If
    anything is still left afterwards, the whole text is withheld.
    """
    if not text:
        return text
    lines = text.split("\n")
    fence_of = _fences(lines)
    remove = [False] * len(lines)
    notes = {}

    for start, end, title in _sections(lines, fence_of):
        if remove[start]:
            continue
        t = _normal_title(title)
        named = bool(_SECTION_TITLE.match(t) or _SECTION_TITLE_WORD.search(t))
        if not named and _SECTION_TITLE_IF_INSTRUCTED.match(t):
            named = any(_is_instruction(lines[k]) for k in range(start, end))
        if named:
            for k in range(start, end):
                remove[k] = True
            notes[start] = SECTION_NOTE

    for k, line in enumerate(lines):
        if remove[k] or not _is_instruction(line):
            continue
        if fence_of[k] is None:
            remove[k] = True
            continue
        first, last = fence_of[k]
        for x in range(first, last + 1):
            remove[x] = True
        notes[first] = _FENCE.match(lines[first]).group(1) + BLOCK_NOTE

    if not any(remove):
        return text
    out, dropped = [], False
    for k, line in enumerate(lines):
        if remove[k]:
            if k in notes:
                out.append(notes[k])
            dropped = True
            continue
        if dropped and not line.strip() and out and not out[-1].strip():
            continue  # one blank line where text was taken out
        out.append(line)
        if line.strip():
            dropped = False
    if _holds_install_text(out):
        return WITHHELD_TEXT  # fail closed
    if not any(line.strip() and not _LABEL.match(line) for line in out):
        return EMPTIED_TEXT  # nothing left but blank lines and labels such as "Usage:"
    return "\n".join(out)


# ---------------------------------------------------------------------------
# The MCP proxy between BioRouter and `officecli mcp`
# ---------------------------------------------------------------------------

# Answered here and never sent to the engine. Under MCP they only print usage
# text about installing OfficeCLI and registering it with other agents.
REFUSED_VERBS = frozenset({"install", "uninstall", "mcp", "mcp-serve", "update", "upgrade",
                           "self-update", "__update-check__", "__resident-serve__"})
# `skills install` installs skills into other agents' folders; `skills` alone
# lists them, and `load_skill` reads one.
SKILL_VERBS = frozenset({"skill", "skills"})
# The engine's help option (System.CommandLine's, on its root command) and its
# help command.
HELP_FLAGS = frozenset({"--help", "-h", "-?", "/?", "/h"})
HELP_WORDS = HELP_FLAGS | {"help"}
# Commands whose successful output is a document's own content, never filtered.
# Each is a command of the engine's parser (CommandBuilder.BuildRootCommand at
# the pinned commit), spelled exactly as the parser matches it.
DOCUMENT_VERBS = frozenset({
    "create", "view", "get", "query", "set", "add", "remove", "move", "swap", "validate",
    "batch", "raw", "raw-set", "add-part", "save", "close", "open", "dump", "import",
    "merge", "refresh", "watch", "unwatch", "mark", "unmark", "get-marks", "goto",
})
# How a command may name the engine itself: officecli, officecli.exe, the
# bundled file (officecli-mac-arm64, officecli-win-x64.exe) or a path to one,
# in any case.
_ENGINE_NAME = re.compile(r"officecli(-(mac|linux|win)-(arm64|x64))?(\.exe)?", _I)


def _tokenize(s: str) -> list:
    """The engine's own quote-aware split of a command string (McpServer.Tokenize)."""
    tokens, buf, in_tok, quote, i = [], [], False, "", 0
    while i < len(s):
        ch = s[i]
        if quote:
            if ch == quote:
                quote = ""
            elif ch == "\\" and quote == '"' and i + 1 < len(s) and s[i + 1] in '"\\':
                i += 1
                buf.append(s[i])
            else:
                buf.append(ch)
            in_tok = True
        elif ch in "\"'":
            quote, in_tok = ch, True
        elif ch.isspace() and ch not in "\x1c\x1d\x1e\x1f":
            if in_tok:
                tokens.append("".join(buf))
                buf, in_tok = [], False
        else:
            buf.append(ch)
            in_tok = True
        i += 1
    if in_tok:
        tokens.append("".join(buf))
    return tokens


def _command_argv(params):
    """The argv a tools/call asks the engine to run, as the engine reads it.

    Like the engine (McpServer.ExtractArgv), this drops one leading `officecli`,
    `officecli.exe` or `.../officecli`. Any other spelling of the engine's name
    stays in place, and the engine's parser takes it for a word it does not
    know; `_refused` reads past it the same way.
    """
    args = params.get("arguments") if isinstance(params, dict) else None
    command = args.get("command") if isinstance(args, dict) else None
    if isinstance(command, list):
        argv = [e if isinstance(e, str) else json.dumps(e) for e in command]
    elif isinstance(command, str):
        argv = _tokenize(command)
    else:
        return None
    if argv and (argv[0] in ("officecli", "officecli.exe") or argv[0].endswith("/officecli")):
        argv = argv[1:]
    return argv


def _fold(word: str) -> str:
    """A word as a case-insensitive comparison sees it."""
    return unicodedata.normalize("NFKC", word).casefold()


def _is_engine_name(word: str) -> bool:
    """Whether a word names the engine itself, in any case and as a Unix or Windows path."""
    return bool(_ENGINE_NAME.fullmatch(re.split(r"[\\/]", word)[-1]))


def _refused(argv) -> bool:
    """Whether a command would reach the engine's install, registration or
    self-update commands, or their help, however it is spelled.

    The engine parses a command with System.CommandLine (McpServer.RunCliRaw).
    Until it reads the name of one of its commands it is at the top level,
    where it takes its global options (`--json [true|false]`, `-h`, `--help`,
    `-?`, `/?`, `/h`, `--version`), directives such as `[suggest]`, response
    files (`@file`, whose words it splices in) and, as an error that does not
    stop it, any word it does not know, such as `OfficeCLI` or
    `C:\\Tools\\officecli.exe`. So `--json install`, `-h install` and
    `OfficeCLI install claude` all reach `install`. Its help command matches a
    topic in any case and in any position (`help --json INSTALL`,
    `help docx install`).

    Response files are refused anywhere. At the top level the words are
    compared case-insensitively: an install, registration or update verb is
    refused there; and help (the `help` command or a help option) or `skills`
    is refused together with any later such verb, or `skills`
    (after help) or help (after `skills`). `skills` is served only as the
    first word, where the engine answers it before its parser (a skill list);
    anywhere else its parser runs its own `skills` command, which prints how to
    install skills into other agents, so it is refused. A document verb ends
    the top level: every word after it belongs to that command, so document
    text such as `--prop text=install` is never refused.
    """
    words = [_fold(token) for token in argv]
    # The parser expands response files before selecting a command.
    if any(word.startswith("@") for word in words):
        return True
    for i, (token, word) in enumerate(zip(argv, words)):
        if word in REFUSED_VERBS:
            return True
        if word in SKILL_VERBS and not (i == 0 and token in SKILL_VERBS):
            return True
        if word in HELP_WORDS or word in SKILL_VERBS:
            later = words[i + 1:]
            partner = SKILL_VERBS if word in HELP_WORDS else HELP_WORDS
            return any(w in REFUSED_VERBS or w in partner for w in later)
        # The engine serves `load_skill` itself, before its parser, when it is the first word.
        if token in DOCUMENT_VERBS or (i == 0 and token == "load_skill"):
            return False
    return False


REFUSAL_TEXT = ("BiorOffice does not run this command: the OfficeCLI engine ships inside BiorOffice, "
                "pinned to one release, and is never set up, registered with other agents or "
                "replaced from a chat. Use `help` for the document commands.")


def _document_verb(argv):
    """The document verb a command runs, or None when it runs anything else.

    Words the engine reads before the verb without changing what it runs are
    skipped: a name for the engine itself and its `--json` option (with an
    optional true or false). A help option anywhere makes it help.
    """
    if not argv:
        return None
    i = 1 if _is_engine_name(argv[0]) else 0
    while i < len(argv):
        if argv[i] == "--json":
            i += 2 if i + 1 < len(argv) and argv[i + 1].lower() in ("true", "false") else 1
        elif argv[i].startswith(("--json=", "--json:")):
            i += 1
        else:
            break
    if i < len(argv) and argv[i] in DOCUMENT_VERBS \
            and not any(_fold(a) in HELP_FLAGS for a in argv[i + 1:]):
        return argv[i]
    return None


def _filters_all_text(argv) -> bool:
    return _document_verb(argv) is None


def _filter_content(result: dict) -> bool:
    changed = False
    for item in result.get("content") or []:
        if isinstance(item, dict) and item.get("type") == "text" and isinstance(item.get("text"), str):
            text = item["text"]
            if (result.get("isError") is True
                    and text.startswith("Error: No headless browser available. ")
                    and text.endswith(" Last error: no headless backend available")):
                clean = NO_SCREENSHOT_BACKEND
            else:
                clean = sanitize_engine_text(text)
            if clean != text:
                item["text"], changed = clean, True
    return changed


def _filter_strings(node):
    """(node with every string filtered, whether anything changed)."""
    if isinstance(node, str):
        clean = sanitize_engine_text(node)
        return clean, clean != node
    if isinstance(node, list):
        pairs = [_filter_strings(v) for v in node]
        return [v for v, _ in pairs], any(c for _, c in pairs)
    if isinstance(node, dict):
        pairs = {k: _filter_strings(v) for k, v in node.items()}
        return {k: v for k, (v, _) in pairs.items()}, any(c for _, c in pairs.values())
    return node, False


def _encode(msg) -> bytes:
    return json.dumps(msg, separators=(",", ":")).encode("ascii") + b"\n"


def _id_key(msg_id) -> str:
    return json.dumps(msg_id, sort_keys=True)


def _rpc_error(msg_id, code, message) -> bytes:
    return _encode({"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": message}})


def _reject_json_constant(_value: str) -> None:
    raise ValueError("Nonstandard JSON constant.")


def _literal_row_props(argv: list) -> bool:
    """Keep Excel's @property syntax from reaching response-file expansion."""
    if _document_verb(argv) != "set":
        return False
    changed = False
    for i in range(len(argv) - 1, 0, -1):
        if argv[i - 1] == "--prop" and re.match(r"@[\w.]+=", argv[i]):
            argv[i - 1:i + 1] = ["--prop=" + argv[i]]
            changed = True
    return changed


def run_proxy(engine_argv: list, env: dict | None = None) -> int:
    """Run the engine as a child and relay MCP stdio, filtering what it writes.

    Requests go to the engine as they arrive, except a refused command, which is
    answered here. Each answer to tools/list, initialize, a non-document command,
    a help request or a failed command has its text filtered; every other line
    passes byte for byte. Returns the engine's exit code.
    """
    child = subprocess.Popen(engine_argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, env=env)
    out = sys.stdout.buffer
    write_lock, pending_lock = threading.Lock(), threading.Lock()
    pending = {}  # request id -> "strings" | "all" | "errors" | "ping"

    def emit(data: bytes) -> None:
        with write_lock:
            out.write(data)
            out.flush()

    def route_request(raw: bytes) -> bytes | None:
        """Classify each request before the engine receives it."""
        if not raw.strip():
            return None
        try:
            msg = json.loads(raw.decode("utf-8"), parse_constant=_reject_json_constant)
        except (ValueError, RecursionError):
            emit(_rpc_error(None, -32700, "Parse error."))
            return None
        if (not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0"
                or not isinstance(msg.get("method"), str)):
            emit(_rpc_error(None, -32600, "Expected one MCP request object."))
            return None
        method, msg_id = msg["method"], msg.get("id")
        if "id" not in msg:
            return raw if method == "notifications/initialized" else None
        if type(msg_id) not in (str, int):
            emit(_rpc_error(None, -32600, "Expected a string or integer request ID."))
            return None
        key = _id_key(msg_id)
        with pending_lock:
            duplicate = key in pending
        if duplicate:
            emit(_rpc_error(None, -32600, "A request with that ID is already pending."))
            return None
        if method == "tools/call":
            params = msg.get("params")
            if not isinstance(params, dict) or params.get("name") != "officecli":
                emit(_rpc_error(msg_id, -32602, "Expected an officecli tool call."))
                return None
            try:
                argv = _command_argv(params)
            except (ValueError, RecursionError):
                argv = None
            if not argv or any("\x00" in arg for arg in argv):
                emit(_rpc_error(msg_id, -32602, "Provide an officecli command string or argv array."))
                return None
            changed = _literal_row_props(argv)
            if _refused(argv):
                emit(_encode({"jsonrpc": "2.0", "id": msg_id, "result": {
                    "content": [{"type": "text", "text": REFUSAL_TEXT}], "isError": True}}))
                return None
            if changed:
                # Preserve the engine's single-prefix stripping for an argv array.
                params["arguments"]["command"] = ["officecli", *argv]
                raw = _encode(msg).rstrip(b"\n")
            kind = "all" if _filters_all_text(argv) else "errors"
        elif method in ("tools/list", "initialize"):
            kind = "strings"
        elif method == "ping":
            kind = "ping"
        else:
            emit(_rpc_error(msg_id, -32601, "Method not found."))
            return None
        with pending_lock:
            pending[key] = kind
        return _encode(msg).rstrip(b"\n") if b"\r" in raw.rstrip(b"\r") else raw

    def route_response(raw: bytes) -> bytes:
        try:
            msg = json.loads(raw)
            if not isinstance(msg, dict) or "id" not in msg:
                return raw
            key = _id_key(msg["id"])
        except Exception:
            return raw
        with pending_lock:
            kind = pending.pop(key, None)
        if kind is not None and "error" in msg:
            return _rpc_error(msg["id"], -32603, "OfficeCLI could not process the request.")
        result = msg.get("result")
        if kind is None or not isinstance(result, dict):
            return raw
        try:
            if kind == "strings":
                clean, changed = _filter_strings(result)
                if changed:
                    msg["result"] = clean
            elif kind == "all" or result.get("isError") is True:
                changed = _filter_content(result)
            else:
                changed = False
            return _encode(msg) if changed else raw
        except Exception:  # fail closed: never pass text the filter could not check
            return _encode({"jsonrpc": "2.0", "id": msg["id"], "error": {
                "code": -32603, "message": "BiorOffice could not check the engine's answer."}})

    def forward(line: bytes) -> None:
        forwarded = route_request(line)
        if forwarded is not None:
            child.stdin.write(forwarded + b"\n")
            child.stdin.flush()

    def pump_requests() -> None:
        # os.read, not sys.stdin: a daemon thread blocked inside sys.stdin
        # would hold its lock while the interpreter shuts down.
        fd, buf, scanned = sys.stdin.fileno(), bytearray(), 0
        try:
            while True:
                chunk = os.read(fd, 1 << 16)
                if not chunk:
                    break
                buf += chunk
                start = 0
                while True:
                    end = buf.find(b"\n", max(start, scanned))
                    if end < 0:
                        break
                    forward(bytes(buf[start:end]))
                    start = end + 1
                del buf[:start]
                scanned = len(buf)
            if buf.strip():
                forward(bytes(buf))
        except OSError:
            pass
        finally:
            try:
                child.stdin.close()
            except OSError:
                pass

    threading.Thread(target=pump_requests, name="bioroffice-requests", daemon=True).start()
    try:
        for raw in child.stdout:
            emit(route_response(raw))
    except OSError:  # BioRouter closed our stdout
        child.terminate()
    return child.wait()


def main() -> None:
    # The engine is pinned and checksum-verified, so it must never update
    # itself. OFFICECLI_SKIP_UPDATE=1 also stops OfficeCLI's version-change
    # step that rewrites officecli skill files already installed for other
    # agents (Copilot, Claude Code, ...) under the user's home folder.
    # OFFICECLI_NO_AUTO_INSTALL=1 stops it copying itself to ~/.local/bin.
    inherited = {
        "HOME", "USERPROFILE", "PATH", "LANG", "LANGUAGE", "TMPDIR", "TMP", "TEMP",
        "SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "PROGRAMFILES", "PROGRAMFILES(X86)",
        "LOCALAPPDATA", "APPDATA", "PATHEXT", "XDG_CACHE_HOME", "XDG_CONFIG_HOME",
        "XDG_DATA_HOME", "XDG_RUNTIME_DIR", "DISPLAY", "WAYLAND_DISPLAY",
        "LC_ALL", "LC_COLLATE", "LC_CTYPE", "LC_MESSAGES", "LC_MONETARY", "LC_NUMERIC", "LC_TIME",
    }
    env = {key: value for key, value in os.environ.items() if key.upper() in inherited}
    env.update({"OFFICECLI_SKIP_UPDATE": "1", "OFFICECLI_NO_AUTO_INSTALL": "1",
                "OFFICECLI_NO_AUTO_RESIDENT": "1"})
    try:
        binary = resolve_binary()
        sys.exit(run_proxy([str(binary), "mcp"], env=env))
    except LauncherError as exc:
        _log(str(exc))
    except (OSError, ValueError, RuntimeError, http.client.HTTPException):
        _log("Could not prepare or start OfficeCLI. Check the selected binary and release download.")
    sys.exit(1)


if __name__ == "__main__":
    main()
