#!/usr/bin/env python3
"""Run every officecli example in the bundled skills through the real MCP tool.

Each ```json block line of the form {"command": ...} in extension/skills/*/SKILL.md
is sent, in file order, to the extension's officecli tool, with /abs/ replaced by
one empty scratch folder per skill (holding a generated figure.png). Each run
creates and retains a unique directory under the optional scratch parent or the
system temporary directory. Any tool error fails.
Help and load_skill examples must return text. A screenshot example may fail only
when the machine has no headless browser; that is reported, not counted.

Usage: python3 scripts/check_skill_examples.py <extension-dir> [scratch-parent]
"""

from __future__ import annotations

import json
import shlex
import struct
import sys
import tempfile
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from functional_test import MCP  # noqa: E402

NO_SCREENSHOT_BACKEND = "No headless screenshot backend is available."
ORDER = [
    "bioroffice-office-suite",
    "bioroffice-word",
    "bioroffice-word-forms",
    "bioroffice-excel",
    "bioroffice-powerpoint",
]


def png(path: Path, w: int = 64, h: int = 48) -> None:
    raw = b"".join(b"\x00" + bytes([30, 60, 200]) * w for _ in range(h))

    def chunk(t: bytes, d: bytes) -> bytes:
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)

    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def examples(extension: Path, skill: str) -> list[dict]:
    out, in_json = [], False
    for line in (extension / "skills" / skill / "SKILL.md").read_text(encoding="utf-8").splitlines():
        if line.startswith("```"):
            in_json = line.strip() == "```json"
            continue
        if in_json and line.strip().startswith('{"command"'):
            out.append(json.loads(line))
    if not out:
        raise ValueError(f"No JSON examples found in {skill}")
    return out


def localize(command, folder: Path) -> list:
    words = shlex.split(command) if isinstance(command, str) else command
    return [word.replace("/abs/", str(folder) + "/") for word in words]


def main() -> int:
    if len(sys.argv) < 2:
        sys.exit("Usage: check_skill_examples.py <extension-dir> [scratch-parent]")
    extension = Path(sys.argv[1]).resolve()
    scratch_parent = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else Path(tempfile.gettempdir())
    scratch_parent.mkdir(parents=True, exist_ok=True)
    scratch = Path(tempfile.mkdtemp(prefix="bioroffice-skills-", dir=scratch_parent))
    print(f"Example files: {scratch}")
    mcp = MCP(str(extension))
    failures, skipped, count = [], [], 0
    try:
        for skill in ORDER:
            folder = scratch / skill  # each skill's examples start from an empty folder
            folder.mkdir()
            png(folder / "figure.png")
            for ex in examples(extension, skill):
                count += 1
                words = localize(ex["command"], folder)
                try:
                    text = mcp.cli(*words)
                except RuntimeError as exc:
                    if words[:1] == ["view"] and "screenshot" in words and str(exc) == NO_SCREENSHOT_BACKEND:
                        skipped.append(f"{skill}: {words[:4]}: {str(exc)[:160]}")
                        continue
                    failures.append(f"{skill}: {words}: {str(exc)[:400]}")
                    continue
                if words[0] in ("help", "load_skill") and len(text) < 200:
                    failures.append(f"{skill}: {words}: short answer {text[:200]!r}")
    finally:
        mcp.close()
    print(f"{count} examples, {len(failures)} failed, {len(skipped)} skipped (screenshot)")
    for item in skipped:
        print("  SKIPPED", item)
    for item in failures:
        print("  FAILED", item)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
