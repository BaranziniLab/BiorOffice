# Changelog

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
