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
| [`dist/bioroffice.brxt`](dist/) | The tracked bundle, replaced during release packaging |
| [`scripts/build_brxt.sh`](scripts/build_brxt.sh) | Builds `dist/bioroffice.brxt` (plus `bioroffice-<version>.brxt` and `SHA256SUMS`) from `extension/` and the locked BRXT project in `scripts/brxt/` |
| [`scripts/functional_test.py`](scripts/functional_test.py) | End-to-end MCP test: PPTX deck, rich DOCX, formula-heavy XLSX |
| [`scripts/check_skill_examples.py`](scripts/check_skill_examples.py) | Runs JSON examples from all five bundled guides through the real MCP tool with synthetic files |
| [`tests/`](tests/) | Offline launcher, download and MCP proxy tests, plus opt-in live engine checks |
| [`e2e/bioroffice-install.spec.ts`](e2e/) | Playwright spec that installs the .brxt through the real BioRouter GUI and has the live agent create a document |
| [`CHECKLIST.md`](CHECKLIST.md) | Comprehensive install / validation / usage checklists |

## How it works

```
Biorouter agent ──MCP (stdio)──► uv run --directory ~/.config/biorouter/extensions/bioroffice src/bioroffice_entry.py
                                   │  (Python launcher: pick platform binary, restore exec bit,
                                   │   verify SHA-256, auto-download if missing)
                                   └─ child → officecli mcp   (native MCP server, 1 tool: `officecli`)
```

Starting with BiorOffice 1.2.2, the launcher sends validated MCP calls to the
engine and relays replies for pending requests. It accepts supported document
and guidance commands and rejects response files. The proxy filters OfficeCLI
setup instructions from guide text and removes sensitive details from errors.
Successful document output passes byte for byte.

- **One MCP tool for documents.** `officecli` covers create / view / get /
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

OfficeCLI and its helpers read and write files with the running account's
permissions. Document paths and results travel over local MCP stdio and tool
results are available to the active Biorouter session. The engine can fetch
remote media and linked content, start browsers or other helpers found on
`PATH`, and serve a local watch preview. Document operations that use OfficeCLI
plugin formats can invoke plugins installed on the system. The launcher limits
its own downloads and the commands it accepts. Full file and network confinement requires host
sandboxing or support from the engine.

Word previews automatically send the names of document font families missing
locally to `d.officecli.ai`, with `fonts.googleapis.com` as a fallback.
The browser can fetch font files referenced by those responses, including
from `fonts.gstatic.com`. Diagram, math and 3D rendering can load assets from
`d.officecli.ai` and `cdn.jsdelivr.net`. Remote media and links can use other
hosts. The launcher disables the engine's automatic update checks, which
otherwise use `d.officecli.ai` and `github.com`.

On macOS and Linux, BiorOffice starts OfficeCLI with a temporary home so it
does not read the account's OfficeCLI logging configuration. Helpers that
resolve paths through that home may also use the temporary directory.
On Windows, OfficeCLI uses the account profile. When `log` is enabled in
`<user profile>/.officecli/config.json`, OfficeCLI can write raw command
arguments, output and errors to `<user profile>/.officecli/officecli.log`.
Set `log` to `false` in that configuration before starting BiorOffice to
disable logging.

## Install into Biorouter

Install from the Biorouter marketplace or download `bioroffice.brxt` from
[GitHub Releases](https://github.com/BaranziniLab/biorouter-office/releases).
The launcher protections above ship in 1.2.2 and later. Check the release
version before relying on them.

In the GUI, go to **Extensions → Add Extension → Browse file** and choose
the downloaded bundle. From the directory with the downloaded bundle, use
the CLI command below.

```bash
biorouter extension install ./bioroffice.brxt
```

## Build & test

The developer project still exposes the `bioroffice` console command. The BRXT
uses the dependency-free project in `scripts/brxt/` and starts
`src/bioroffice_entry.py`. When changing the release version, update the BRXT
project version and regenerate its lock with
`uv lock --directory scripts/brxt --offline --no-build`.

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -I -B -m unittest discover -s tests -v
```

The default suite uses the Python standard library and the in-house stand-in
engine. Release verification opts in to the bundled binary and uses Biorouter
or `uv` for the functional checks. The tracked `dist/bioroffice.brxt` can
still contain the previous release during source review. Release packaging
replaces it with the bundle for the new version.

```bash
BIOROFFICE_TEST_LIVE_ENGINE=1 python3 -B -m unittest discover -s tests -v
scripts/build_brxt.sh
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
