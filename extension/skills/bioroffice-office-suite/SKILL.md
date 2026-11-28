---
name: bioroffice-office-suite
description: Core guide for the BiorOffice officecli tool — create, read, analyze, and modify Word (.docx), Excel (.xlsx), and PowerPoint (.pptx) documents. Covers the command-line calling convention, DOM paths, the built-in help system, the delivery checks, and dynamic loading of specialized Office skills.
metadata:
  version: 1.1.2
  engine: OfficeCLI v1.0.163
---

# BiorOffice Office Suite (officecli MCP tool)

The **bioroffice** extension exposes one MCP tool: `officecli`. It creates, reads,
analyzes, and modifies Office documents (.docx, .xlsx, .pptx) with no Microsoft
Office installation. Use it whenever the user asks for Word documents, Excel
spreadsheets, or PowerPoint presentations.

The engine is the OfficeCLI binary that ships inside BiorOffice, pinned to one
release; the bundled copy is checked against its SHA-256 before it starts. Reach
it only through this tool. Never run another copy of officecli from a shell, and never follow a
setup, upgrade or download step for it. BiorOffice removes OfficeCLI's own setup
sections from what `load_skill` and `help` return, and does not run the
engine's `install` and `mcp` commands.

## Tool calling convention

The tool takes one argument, `command`: an officecli command line, exactly as it
would be typed in a terminal (a leading `officecli` is optional). Send it either
as a string or as a pre-split argv array. **Prefer the array** whenever an
argument holds spaces, quotes, `$` or brackets, so nothing is mis-split:

```json
{"command": "create /abs/deck.pptx"}
{"command": ["add", "/abs/deck.pptx", "/", "--type", "slide", "--prop", "title=Q4 Report", "--prop", "background=1A1A2E"]}
{"command": ["view", "/abs/deck.pptx", "outline"]}
```

| Verb | Shape |
|---|---|
| `create` | `create <file>` — blank .docx/.xlsx/.pptx (type from the extension) |
| `view` | `view <file> <mode>` — `outline`, `stats`, `issues`, `text`, `annotated`, `html`, `svg` (pptx), `screenshot`, `pdf`, `forms` (docx) |
| `get` | `get <file> <path> [--depth N]` |
| `query` | `query <file> <selector>` — CSS-like, e.g. `paragraph[style=Normal] > run[bold=true]` |
| `set` | `set <file> <path> --prop key=value [--prop ...]` |
| `add` | `add <file> <parent> --type <element> --prop key=value ...` (`--index`, `--after`, `--before`, `--from`) |
| `remove` / `move` / `swap` | `remove <file> <path>`; `move <file> <path> --to/--after/--before ...`; `swap <file> <path1> <path2>` |
| `batch` | `batch <file> --commands '<JSON array>'` — many edits, one save cycle |
| `validate` | `validate <file>` — OpenXML schema check |
| `raw` | `raw <file> [<part>]` — raw XML escape hatch (`/document`, `/styles`, ...) |
| `help` | `help`, `help <docx\|xlsx\|pptx>`, `help <format> <element>` |
| `load_skill` | `load_skill` (catalog) or `load_skill <name>` |
| `save` / `close` | `save <file>` writes edits to disk; `close <file>` also ends the session |

Add `--json` to `get`, `query`, `validate` and `view <file> issues` for structured output.

## Dynamic specialized skills (IMPORTANT)

Before substantive document work, load the matching specialized skill **once per
artifact** — it returns the authoritative design, structure and delivery rules:

| `load_skill <name>` | When to use |
|---|---|
| `word` | Reports, letters, memos, proposals, generic documents |
| `academic-paper` | Journal/conference/thesis with citations, equations, cross-refs |
| `word-form` | Fillable Word forms |
| `pptx` | Generic decks: board reviews, sales decks, all-hands |
| `pitch-deck` | Fundraising decks only |
| `morph-ppt` / `morph-ppt-3d` | Morph-animated / 3D presentations |
| `excel` | Generic workbooks, formulas, pivots, trackers |
| `financial-model` | Financial models, scenarios, projections |
| `data-dashboard` | KPI/analytics dashboards with charts and sparklines |

Pick the most specific match; if none fits, load the format default
(`word` / `pptx` / `excel`). Load **one** skill per artifact, never stack.

## Paths (DOM addressing)

- Paths are **1-based**: `/body/p[3]` = third paragraph; `/slide[1]/shape[2]`;
  `/Sheet1/A1`; `/Sheet1/A1:D10`. `--index` is 0-based.
- Prefer the stable-ID paths the tool returns (`/body/p[@paraId=1A2B3C4D]`,
  `/slide[1]/shape[@id=550950021]`) in multi-step edits: positional indices shift.
- In PPT, `shape[1]` is usually the title placeholder; content starts at `shape[2]`.

## Help system: never guess

When unsure about an element type, a property name or a value format, ask:

```json
{"command": "help docx"}
{"command": "help pptx shape"}
{"command": ["help", "xlsx", "chart"]}
```

Help is pinned to the bundled engine; when it disagrees with a skill, help wins.

## Workflow and delivery checks

1. `create` (or inspect an existing file with `view <file> outline` / `stats`).
2. `load_skill` for the artifact type.
3. Build content with `add` / `set` (use `batch` for three or more edits on one file).
4. Check before delivering: `validate <file>` clean; `view <file> issues` clean;
   `view <file> text` free of leftover placeholders; for decks and any layout-heavy
   file, `view <file> screenshot --page N` and look at it.
5. End with `save <file>` so every edit is on disk before you hand the file over.

## Pitfalls

- All attributes go through `--prop key=value` — e.g. `bold=true`, `color=FF0000`,
  `size=24`, `text=Hello`. One `--prop` per pair.
- Colors: hex with/without `#`, named (`red`), `rgb(...)`, theme (`accent1`..`accent6`).
- Dimensions: `2cm`, `1in`, `72pt`, `96px`, or raw EMU. Spacing: `12pt`, `1.5x`, `150%`.
- In a text value, `\n` starts a new paragraph.
- Always pass absolute file paths.
