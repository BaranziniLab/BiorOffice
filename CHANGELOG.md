# Changelog

## v1.2.2

- Limit the MCP proxy to supported document and guidance commands, send each
  request as one JSON line and relay replies for pending requests. Filter
  sensitive details from errors while preserving successful document output.
- Verify pinned OfficeCLI downloads before activating them and try another
  local destination when the first cannot accept the binary.
- Start the engine with a temporary home on macOS and Linux to keep account
  logging settings out of the process.
- Verify PNG screenshots in release checks and document which bundle contains
  the launcher changes.

### Known limitations

- OfficeCLI and its helpers use the running account's file permissions. They
  can start helpers on `PATH` and fetch remote media, linked content and fonts.
  Word previews can send document font family names to font services. The
  launcher controls its own downloads and accepted commands. Full file and
  network confinement requires host sandboxing or support from the engine.
- On Windows, OfficeCLI can use logging settings from the account profile and
  write raw arguments, output and errors to its log. The README gives the
  configuration and log paths and explains how to disable it.
- The full native component inventory and provenance of binaries outside the
  bundle remain unverified. The launcher does not select the two Alpine assets
  recorded in the upstream checksum list.
- The in-house suite exercises stand-ins by default. Live OfficeCLI and
  cross-platform behavior require separate verification.
- Release packaging replaces the tracked 1.2.1 bundle with the 1.2.2 bundle.
  Download the desired published version from GitHub Releases or the
  Biorouter marketplace.

## v1.2.1

- Standardized the Baranzini Lab credit in the repository and bundled README
  and NOTICE.

## v1.2.0

- Revised the bundled Word, Excel and PowerPoint guides for local document review
  and approved edits.
- Added a Word Forms guide for standard fillable content controls.
- Credited the pinned OfficeCLI sources for the adapted guides and documented the
  changes in each guide.
- Extended the example runner to all five guides and gave each run a separate
  scratch directory.

## v1.1.4 (2026-12-02)

Naming patch. The launcher, its policy, the OfficeCLI engine and the bundled
skills' text are unchanged.

- The repository is now BaranziniLab/biorouter-office, following the one naming
  convention for Biorouter extension repositories (biorouter-<name>). The display
  name stays BiorOffice and the extension id stays bioroffice. GitHub redirects
  the old BiorOffice address.
- The root and bundled README.md open with the display name and the line "A
  Biorouter extension for Microsoft Office documents."
- extension/manifest.json points `repository` at the new address. The version
  moves to 1.1.4 in the manifest, pyproject.toml, the package and the four
  skills. The provenance section, NOTICE and licence text are unchanged.

## v1.1.3 (2026-12-01)

Provenance and credits patch. The launcher, its policy and the OfficeCLI engine
are unchanged.

- The root and bundled README.md gain a "Provenance and credits" section: the
  credit line, the OfficeCLI source row (version, licence, credit and how it is
  used), a note on the six pinned OfficeCLI binaries, what the lab changed, the
  contributors and the curator.
- The root and bundled NOTICE list OfficeCLI 1.0.163 as a component with its
  copyright, licence and credit, the .NET runtime (10.0.15) and the
  DocumentFormat.OpenXml, System.CommandLine and System.IO.Packaging versions
  its six pinned binaries report, and the licences that apply to them,
  including Microsoft's separate terms for the Windows runtime packs.
- extension/manifest.json gains a `credits` block (origin, credit line and
  curator). The version moves to 1.1.3 in the manifest, pyproject.toml, the
  package and the four skills.
- The release now publishes the tracked dist/bioroffice.brxt from the tagged
  commit instead of a bundle rebuilt on the runner, so the public assets are the
  reviewed bytes. Every entry of the tracked bundle carries one fixed timestamp.
  The release run still builds the bundle from extension/ to check the versions,
  the engine pin and the notice files, refuses to publish when the tracked
  bundle's names, order, modes or contents differ from that build, and runs the
  functional test and the skill examples on the tracked bundle itself.
- OfficeCLI itself is unchanged: the same v1.0.163 binary and SHA-256 pins, the
  same vendored source, and OfficeCLI's LICENSE, NOTICE and
  THIRD-PARTY-NOTICES.txt kept verbatim.

## v1.1.2 (2026-11-28)

Security patch. BiorOffice 1.1.1 refused OfficeCLI's install and registration
commands only when a command began with them. The engine's parser reads past its
global options, directives, response files and words it does not know before it
picks a command, and its help matches a topic in any case and position, so
`--json install`, `-h install`, `--json help install`, `--json mcp claude`,
`--json skills install pptx`, `OfficeCLI install claude` and
`OFFICECLI install claude` all reached it. Nothing was installed (under MCP these
commands only print usage), but the usage reached the agent with the list of
agents OfficeCLI installs itself into. Found by the independent review of the
published 1.1.1 bundle (BAAM skill triage, 2026-11-28).

- The launcher now reads every word the engine's parser reads before it picks a
  command, compared case-insensitively: its global options (`--json [true|false]`,
  `-h`, `--help`, `-?`, `/?`, `/h`, `--version`), directives such as `[suggest]`,
  the engine's own name in any case or as a Unix or Windows path, and any other
  word. An install, registration or update verb there, a response file (`@file`,
  whose words the engine splices in), help together with one of those verbs or
  with `skills` in any position (`help --json install`, `help docx install`), and
  `skills` anywhere but as the first word (the engine's parser then prints how to
  install skills into other agents) are answered by the launcher and never reach
  the engine. Words after a document verb belong to that command, so a document
  command that holds such a word (`--prop text=install`) still runs.
- If a path the launcher does not know still reaches the engine, the filter now
  also removes the list of agents OfficeCLI installs into or registers with, the
  lines about registering it with MCP clients (one was in `help` and `--help`),
  and usage lines that name the engine by its file
  (`officecli-mac-arm64 install [options]`). A message left with only labels such
  as `Usage:` becomes a short note.
- A command with `--json` before a document verb (`--json view report.docx text`)
  is now a document's own text and passes byte for byte. 1.1.1 filtered it as
  engine text, which could cut a line out of its JSON.
- `load_skill install` is no longer refused: `load_skill` only reads a skill, and
  the engine answers that name with an unknown-skill error.
- Tests: `ProxyTest` and `LiveEngineTest` hold the reported spellings and 400 and
  150 generated ones (engine names and paths, global options, directives, case,
  spacing, quotes, string and array forms) to the refusal, and check that document
  and help commands holding such words still reach the engine. `FilterTest` runs
  the engine's own install, mcp and skills usage, read from the vendored source,
  through the filter, and a live test asks the bare engine for that text and
  filters it. They failed on 1.1.1 (612 failures and 2 errors) and pass now.
- OfficeCLI itself is unchanged: the same v1.0.163 binary and SHA-256 pins, the
  same vendored source, and OfficeCLI's LICENSE, NOTICE and
  THIRD-PARTY-NOTICES.txt kept verbatim.

## v1.1.1 (2026-11-28)

Security patch. `load_skill word-form` handed the agent OfficeCLI's installer: a
vendor script piped into a shell, its PowerShell twin, and advice to download the
binary by hand when a security policy blocks the script. OfficeCLI strips only a
section headed `## Setup` from the skills it serves, and that skill heads its
installer `## BEFORE YOU START (CRITICAL)`. Found by the BAAM skill triage security
review of OfficeCLI's word-form skill (2026-11-27).

- The launcher no longer hands its process over to `officecli mcp`. It runs the
  engine as a child, relays MCP stdio, and removes every instruction to install,
  update or fetch software from the text the engine writes for the agent: the
  tool description, `load_skill` output (skills and reference files), `help` and
  usage text, and error messages. A setup, installation, self-update or download
  section goes whole, a code block that fetches or installs goes whole, and any
  other such line goes on its own; text that still held one afterwards would be
  withheld whole. A document's own text (`view`, `get`, `query` and the other
  document verbs) passes byte for byte.
- What that removes today: the setup section of all ten OfficeCLI skills,
  word-form's included; the skill-install pointers in the reference file lists
  and in `help`; the screenshot hint that told the agent to install Playwright;
  morph-ppt-3d's model search and download commands; and the install, skills and
  MCP registration lines of `help`.
- `install`, `mcp`, `skills install` and `help` for them are answered by the
  launcher when the command starts with them. Other spellings (a leading option
  such as `--json`, or `OfficeCLI` in capitals) still reached the engine; 1.1.2
  closes them.
- `bioroffice-office-suite` now says the engine is reached only through the tool
  and is never set up, upgraded or downloaded.
- New `tests/test_engine_text.py` (stdlib only) holds every bundled skill, the
  vendored OfficeCLI skills run through the filter, the proxy against a stand-in
  engine, and, where the engine is bundled, every text the real engine returns
  (tool description, all ten skills, reference files, help, usage, refusals) to
  one list of forbidden instructions. The release workflow runs it before it
  builds.
- OfficeCLI itself is unchanged: the same v1.0.163 binary and SHA-256 pins, the
  same vendored source, and OfficeCLI's LICENSE, NOTICE and
  THIRD-PARTY-NOTICES.txt kept verbatim. The rewrite of the bundled skills, a
  word-forms skill and the rest of that review's hardening are planned for 1.2.0.

## v1.1.0 (2026-11-22)

- OfficeCLI engine v1.0.108 to v1.0.163: `RELEASE_TAG`, the six SHA-256 pins
  (copied from the release's published digests), the bundled macOS arm64 binary,
  and the vendored `officecli/` source (tag `v1.0.163`, commit `fecece3e`).
  Upstream changes include MCP fixes (a stdin payload no longer hangs the server;
  a `set` that applied nothing is an error), a Content-Security-Policy on HTML
  previews, and many docx/xlsx/pptx fixes.
- The `officecli` tool now takes one argument, `command`: an officecli command
  line as a string or a pre-split argv array. The four bundled skills are
  rewritten for it, and `scripts/check_skill_examples.py` runs every example in
  them through the real tool (63 examples).
- The engine never updates or installs itself: the launcher always sets
  `OFFICECLI_SKIP_UPDATE=1` and `OFFICECLI_NO_AUTO_INSTALL=1`. Without them an
  OfficeCLI start after a version change rewrites the officecli skill files it
  finds installed for other agents (Copilot, OpenClaw, ...) in the home folder.
  The `OFFICECLI_SKIP_UPDATE` setting is gone from the manifest.
- The bundle now carries `LICENSE`, `NOTICE` and OfficeCLI's own `LICENSE`,
  `NOTICE` and `THIRD-PARTY-NOTICES.txt` (in `licenses/OfficeCLI/`), as
  Apache-2.0 section 4 requires.
- `manifest.repository` is now `https://github.com/BaranziniLab/BiorOffice`
  (the repository moved; GitHub redirects the old address, so 1.0.0 installs
  still find this release).
- `scripts/build_brxt.sh` refuses mismatched versions, a binary that does not
  match its pin, or missing notice files, and writes `bioroffice-<version>.brxt`
  and `SHA256SUMS`; releases are cut from a pushed `v*` tag by
  `.github/workflows/release.yml`.
- `scripts/functional_test.py` uses the new interface (27 checks).

## v1.0.0 (2026-06-09)

- First release: OfficeCLI v1.0.108 as a self-contained Biorouter extension.
