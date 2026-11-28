# BiorOffice

**Microsoft Office automation for BioRouter.** Create, read, analyze, and edit
Word (.docx), Excel (.xlsx), and PowerPoint (.pptx) documents — with no
Microsoft Office installation.

BiorOffice packages the open-source [OfficeCLI](https://github.com/iOfficeAI/OfficeCLI)
engine (Apache-2.0) as a self-contained BioRouter extension (`.brxt`). The
extension's entry point locates the bundled engine binary, restores its
executable bit, and starts `officecli mcp`, OfficeCLI's native MCP stdio server,
as a child. It relays every MCP message, removes any instruction to install,
update or fetch software from the text the engine writes for the agent, and
answers the engine's `install`, `mcp` and `skills install` commands and their
help itself, however a command spells them; a document's own text passes byte
for byte.

## What you get

- **One MCP tool — `officecli`** — its one argument, `command`, is an officecli
  command line (a string or a pre-split argv array), covering create / view /
  get / query / set / add / remove / move / swap / validate / batch / raw /
  help / load_skill / save across all three formats.
- **Four bundled BioRouter skills**, auto-discovered when a session starts:
  - `bioroffice-office-suite` — core grammar, paths, help system
  - `bioroffice-word` — rich-formatted documents
  - `bioroffice-excel` — formulas, pivots, charts, conditional formatting
  - `bioroffice-powerpoint` — slides, shapes, charts, transitions
- **Dynamic specialized skills** loaded on demand by the agent via
  `load_skill` (word, academic-paper, word-form, pptx, pitch-deck, morph-ppt,
  morph-ppt-3d, excel, financial-model, data-dashboard): OfficeCLI's own
  skills, with their setup and download steps removed by the launcher.
- **Pinned engine** (OfficeCLI v1.0.163) with SHA-256 verification;
  auto-download self-heal for platforms whose binary is not bundled. The
  engine never updates itself: the launcher always sets
  `OFFICECLI_SKIP_UPDATE=1`, which also stops OfficeCLI rewriting officecli
  skill files it finds installed for other agents in your home folder, and
  `OFFICECLI_NO_AUTO_INSTALL=1`.

## Install

In BioRouter: **Settings → Extensions → Install from .brxt** and pick
`bioroffice.brxt`, or from the CLI:

```bash
biorouter extension install bioroffice.brxt
```

BioRouter unzips the bundle to `~/.config/biorouter/extensions/bioroffice/`,
runs `uv sync`, and registers the stdio extension
(`uv run --directory <dir> bioroffice`).

## Environment variables (optional)

| Variable | Default | Purpose |
|---|---|---|
| `BIOROFFICE_OFFICECLI_PATH` | (empty) | Use a specific officecli binary instead of the bundled one. That binary is not checked against the pinned SHA-256; the launcher still filters its text and refuses its `install`, `mcp` and `skills install` commands |

## Requirements

- BioRouter with `uv` available on PATH (already required for .brxt extensions)
- Python ≥ 3.10 (resolved by `uv sync`)
- macOS arm64 binary is bundled; other platforms auto-download the pinned
  release on first launch (needs network once)

## License

Extension code: Apache-2.0 (`LICENSE`, `NOTICE`). Bundled OfficeCLI binary:
Apache-2.0, © OfficeCLI (https://OfficeCLI.AI); its `LICENSE`, `NOTICE` and
`THIRD-PARTY-NOTICES.txt` are in `licenses/OfficeCLI/`.
