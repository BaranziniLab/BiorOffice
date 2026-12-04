# BiorOffice

A Biorouter extension for Microsoft Office documents.

**Microsoft Office automation as a BioRouter extension.** BiorOffice packages
the open-source [OfficeCLI](https://github.com/iOfficeAI/OfficeCLI) engine
(Apache-2.0, by iOfficeAI) into a self-contained `.brxt` bundle that installs
directly into [BioRouter](https://github.com/BaranziniLab/BioRouter). Once
installed, the BioRouter agent can create, read, analyze, and edit Word
(.docx), Excel (.xlsx), and PowerPoint (.pptx) documents — **no Microsoft
Office installation required**.

## Repository layout

| Path | Contents |
|---|---|
| [`extension/`](extension/) | The .brxt source: `manifest.json`, `pyproject.toml`, Python launcher (`src/bioroffice/`), bundled OfficeCLI binary (`bin/`), and 5 bundled skills (`skills/`) |
| [`officecli/`](officecli/) | Vendored OfficeCLI source code (upstream `iOfficeAI/OfficeCLI` tag `v1.0.163`, commit `fecece3e`, Apache-2.0) |
| [`dist/bioroffice.brxt`](dist/) | The built, installable extension bundle |
| [`scripts/build_brxt.sh`](scripts/build_brxt.sh) | Builds `dist/bioroffice.brxt` (plus `bioroffice-<version>.brxt` and `SHA256SUMS`) from `extension/` |
| [`scripts/functional_test.py`](scripts/functional_test.py) | End-to-end MCP test: PPTX deck, rich DOCX, formula-heavy XLSX |
| [`scripts/check_skill_examples.py`](scripts/check_skill_examples.py) | Runs JSON examples from all five bundled guides through the real MCP tool with synthetic files |
| [`tests/`](tests/) | Offline launcher, download and MCP proxy tests, plus opt-in live engine checks |
| [`e2e/bioroffice-install.spec.ts`](e2e/) | Playwright spec that installs the .brxt through the real BioRouter GUI and has the live agent create a document |
| [`CHECKLIST.md`](CHECKLIST.md) | Comprehensive install / validation / usage checklists |

## How it works

```
BioRouter agent ──MCP (stdio)──► uv run --directory ~/.config/biorouter/extensions/bioroffice bioroffice
                                   │  (Python launcher: pick platform binary, restore exec bit,
                                   │   verify SHA-256, auto-download if missing)
                                   └─ child → officecli mcp   (native MCP server, 1 tool: `officecli`)
```

The launcher validates MCP calls and relays supported requests to the engine.
It filters OfficeCLI setup instructions out of tool descriptions, help and skill
text. It rejects engine installation, registration and update commands and
response files. Successful document output passes byte for byte.

- **One MCP tool, full surface** — `officecli` covers create / view / get /
  query / set / add / remove / move / swap / validate / batch / raw / help /
  load_skill across all three formats, including formula evaluation (150+
  Excel functions), charts, pivot tables, and an agent-friendly HTML/PNG
  rendering engine.
- **Bundled Biorouter skills** cover local Word documents, fillable Word forms,
  Excel workbooks and PowerPoint decks. Start with `bioroffice-office-suite`
  for paths, command syntax and delivery checks.
- OfficeCLI v1.0.163 (macOS arm64) ships inside the bundle with SHA-256
  verification. Other supported platforms retrieve the same pinned release on
  first launch. The launcher selects arm64 or x64 for macOS, glibc Linux and
  Windows.

## Privacy and network access

The Python launcher retrieves a missing pinned OfficeCLI asset directly over
HTTPS from `github.com` and accepts redirects only to `github.com` and
`release-assets.githubusercontent.com`. It sends the repository User-Agent
and no document data with the download. An invalid
`BIOROFFICE_OFFICECLI_PATH` stops startup. Use the override only for a trusted
local executable, since it bypasses the release checksum.

OfficeCLI reads and writes files with the permissions of the running account.
Document paths and results travel over local MCP stdio and tool results are
available to the active BioRouter session. The launcher passes the engine a
limited set of system, path and locale variables. File and network access by
the engine and its helpers depend on the host. Commands can fetch remote media
or linked content, use a browser, or start a local watch preview. The engine's
Mermaid renderer can fetch scripts from `d.officecli.ai` and `cdn.jsdelivr.net`.

## Install into BioRouter

GUI: **Extensions → Add Extension → Browse file → `dist/bioroffice.brxt` → Install Extension**

CLI:

```bash
biorouter extension install dist/bioroffice.brxt
```

## Build & test

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -I -B -m unittest discover -s tests -v
```

The default suite uses the Python standard library and the in-house stand-in
engine. Release verification opts in to the bundled binary and uses BioRouter
or `uv` for the functional checks.

```bash
BIOROFFICE_TEST_LIVE_ENGINE=1 python3 -B -m unittest discover -s tests -v
scripts/build_brxt.sh                                   # → dist/bioroffice.brxt
python3 scripts/functional_test.py <installed-ext-dir>  # 27-check MCP test suite
python3 scripts/check_skill_examples.py <installed-ext-dir> [scratch-parent]
```

The example runner prints and retains a fresh output directory for each run. Use
the optional scratch parent to keep runs under a location you choose.

See [CHECKLIST.md](CHECKLIST.md) for the full validation procedure.

## Provenance and credits

Runs OfficeCLI 1.0.163 by OfficeCLI (iOfficeAI) (Apache-2.0).

The program below does the work; the Baranzini Lab wrote the extension around it.

### Sources

| Source | Version or commit | Licence | Credit and people | Use and what |
| --- | --- | --- | --- | --- |
| [OfficeCLI](https://github.com/iOfficeAI/OfficeCLI) | version 1.0.163 | Apache-2.0 | OfficeCLI (iOfficeAI) | bundled and launched at run time: source vendored under officecli/ unmodified (BiorOffice v1.1.0 against OfficeCLI v1.0.163 at fecece3: 1220 of 1220 files identical), and the macOS arm64 binary bundled, with its LICENSE, NOTICE and THIRD-PARTY-NOTICES.txt; other platforms download the same pinned release from OfficeCLI's GitHub release at first use, checked against SHA-256. The OfficeCLI distribution notes below describe the six pinned binaries. |

**OfficeCLI distribution.** The six pinned OfficeCLI 1.0.163 binaries cover arm64
and x64 on macOS, Linux and Windows. Each matched the corresponding upstream
build artifact by SHA-256. Their embedded configuration reports
Microsoft.NETCore.App 10.0.15 and the matching platform runtime pack at 10.0.15.
The dependency manifests list DocumentFormat.OpenXml and
DocumentFormat.OpenXml.Framework 3.4.1, System.CommandLine
3.0.0-preview.2.26159.112, and System.IO.Packaging 8.0.1, with corresponding
assembly filenames. Microsoft identifies separate product-distribution terms
for the Windows runtime packs. The build, licence and notice references are in
[NOTICE](NOTICE).

**Components.** The runtime is third-party OfficeCLI by iOfficeAI. The
Word, Excel, PowerPoint and Word Forms guides adapt
[`officecli-docx`](https://github.com/iOfficeAI/OfficeCLI/blob/fecece3ee6054f419d2e8ecca899d7498142d417/skills/officecli-docx/SKILL.md),
[`officecli-xlsx`](https://github.com/iOfficeAI/OfficeCLI/blob/fecece3ee6054f419d2e8ecca899d7498142d417/skills/officecli-xlsx/SKILL.md),
[`officecli-pptx`](https://github.com/iOfficeAI/OfficeCLI/blob/fecece3ee6054f419d2e8ecca899d7498142d417/skills/officecli-pptx/SKILL.md),
and [`officecli-word-form`](https://github.com/iOfficeAI/OfficeCLI/blob/fecece3ee6054f419d2e8ecca899d7498142d417/skills/officecli-word-form/SKILL.md)
for local BiorOffice review and editing. Each guide identifies its changes
and source under Apache-2.0. OfficeCLI credits goworm in its upstream NOTICE.
Made by the Baranzini Lab (Wanjun Gu, UCSF).

### Contributors

- Wanjun Gu, Baranzini Lab, UCSF: author

See [PROVENANCE.md](PROVENANCE.md) and [NOTICE](NOTICE) for source, commit and licence details.

Curated and organized by Wanjun Gu, Baranzini Lab, UCSF.

## License

Extension code: Apache-2.0. Vendored OfficeCLI source and binaries:
Apache-2.0, © OfficeCLI (https://OfficeCLI.AI). The bundle carries OfficeCLI's
`LICENSE`, `NOTICE` and `THIRD-PARTY-NOTICES.txt` in `licenses/OfficeCLI/`.
