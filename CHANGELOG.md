# Changelog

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
  launcher and never reach the engine.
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
