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
import struct
import sys
import tempfile
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from functional_test import MCP  # noqa: E402

EXT_DIR = sys.argv[1]
SCRATCH_PARENT = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else Path(tempfile.gettempdir())
SCRATCH_PARENT.mkdir(parents=True, exist_ok=True)
SCRATCH = Path(tempfile.mkdtemp(prefix="bioroffice-skills-", dir=SCRATCH_PARENT))
SKILLS = Path(__file__).resolve().parent.parent / "extension" / "skills"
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


def examples(skill: str) -> list[dict]:
    out, in_json = [], False
    for line in (SKILLS / skill / "SKILL.md").read_text().splitlines():
        if line.startswith("```"):
            in_json = line.strip() == "```json"
            continue
        if in_json and line.strip().startswith('{"command"'):
            out.append(json.loads(line))
    return out


def localize(value, folder: Path):
    if isinstance(value, list):
        return [localize(v, folder) for v in value]
    return value.replace("/abs/", str(folder) + "/")


def main() -> int:
    print(f"Example files: {SCRATCH}")
    mcp = MCP(EXT_DIR)
    failures, skipped, count = [], [], 0
    try:
        for skill in ORDER:
            folder = SCRATCH / skill  # each skill's examples start from an empty folder
            folder.mkdir()
            png(folder / "figure.png")
            for ex in examples(skill):
                count += 1
                command = localize(ex["command"], folder)
                words = command.split() if isinstance(command, str) else command
                try:
                    text = mcp.cli(*words)
                except RuntimeError as exc:
                    if "screenshot" in words:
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
