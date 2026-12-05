# BiorOffice

A Biorouter extension for Microsoft Office documents.

**Microsoft Office automation for BioRouter.** Create, read, analyze, and edit
Word (.docx), Excel (.xlsx), and PowerPoint (.pptx) documents — with no
Microsoft Office installation.

BiorOffice packages the open-source [OfficeCLI](https://github.com/iOfficeAI/OfficeCLI)
engine (Apache-2.0) as a self-contained Biorouter extension (`.brxt`). The
extension's entry point locates the bundled engine binary, restores its
executable bit, and starts `officecli mcp`, OfficeCLI's native MCP stdio server,
as a child. Starting with BiorOffice 1.2.2, the launcher sends validated MCP
calls to the engine and relays replies for pending requests. It accepts
supported document and guidance commands and rejects response files. The
proxy filters OfficeCLI setup instructions from guide text and removes
sensitive details from errors. Successful document output passes byte for byte.

## What you get

- **One MCP tool — `officecli`** — its one argument, `command`, is an officecli
  command line (a string or a pre-split argv array), covering create / view /
  get / query / set / add / remove / move / swap / validate / batch / raw /
  help / load_skill / save across all three formats.
- **Bundled Biorouter skills**
  - `bioroffice-office-suite` for command syntax, paths and help
  - `bioroffice-word` for local Word documents
  - `bioroffice-word-forms` for fillable Word content controls
  - `bioroffice-excel` for local Excel workbooks
  - `bioroffice-powerpoint` for local PowerPoint decks
  The source repository's example runner exercises JSON commands from all five
  guides against the MCP tool with synthetic files.
- **Pinned engine** (OfficeCLI v1.0.163) with SHA-256 verification;
  auto-download self-heal for platforms whose binary is not bundled. The
  engine never updates itself: the launcher always sets
  `OFFICECLI_SKIP_UPDATE=1`, which also stops OfficeCLI rewriting officecli
  skill files it finds installed for other agents in your home folder, and
  `OFFICECLI_NO_AUTO_INSTALL=1`.

## Install

Install from the Biorouter marketplace or download `bioroffice.brxt` from
[GitHub Releases](https://github.com/BaranziniLab/biorouter-office/releases).
The launcher protections above ship in 1.2.2 and later. Check the release
version before relying on them.

In Biorouter, choose **Settings → Extensions → Install from .brxt** and select
the downloaded bundle. From the directory with the downloaded bundle, use
the CLI command below.

```bash
biorouter extension install ./bioroffice.brxt
```

Biorouter unzips the bundle to `~/.config/biorouter/extensions/bioroffice/`,
syncs the packaged lock and registers the stdio entry point from the manifest.
Bundles built with the locked BRXT project use
`uv run --directory <dir> src/bioroffice_entry.py`.

The source repository's tracked `dist/bioroffice.brxt` can still contain the
previous release during source review. Release packaging replaces it with the
bundle for the new version.

## Environment variables (optional)

| Variable | Default | Purpose |
|---|---|---|
| `BIOROFFICE_OFFICECLI_PATH` | (empty) | Absolute path to a trusted local OfficeCLI executable. The override bypasses release checksum verification. An invalid path stops startup. |

## Privacy and network access

The Python launcher retrieves a missing pinned OfficeCLI asset directly over
HTTPS from `github.com` and accepts redirects only to `github.com` and
`release-assets.githubusercontent.com`. It sends the repository User-Agent
and no document data with the download.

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

## Requirements

- BioRouter with `uv` available on PATH (already required for .brxt extensions)
- Python ≥ 3.10 (resolved by `uv sync`)
- The macOS arm64 binary is bundled. macOS x64, glibc Linux and Windows
  (arm64 and x64) retrieve the pinned release on first launch.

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

The copyright lines and licences of the components above are in `NOTICE`.

Curated and organized by Wanjun Gu, Baranzini Lab, UCSF.

## License

Extension code: Apache-2.0 (`LICENSE`, `NOTICE`). Bundled OfficeCLI binary:
Apache-2.0, © OfficeCLI (https://OfficeCLI.AI); its `LICENSE`, `NOTICE` and
`THIRD-PARTY-NOTICES.txt` are in `licenses/OfficeCLI/`.
