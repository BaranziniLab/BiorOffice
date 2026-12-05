# BiorOffice — Comprehensive Validation Checklists

Four checklists cover the full lifecycle: **build → install → load → use**.
Run them top to bottom when releasing a new version of the extension or
after bumping the pinned OfficeCLI engine.

---

## 1. Bundle build & static validation

- [ ] `extension/manifest.json` parses as JSON and contains all required
      fields: `name`, `display_name`, `description`, `version`,
      `entry_point`, `repository`, `env_vars` (array, may be empty)
- [ ] `manifest.json` points to `src/bioroffice_entry.py` and the developer
      project still exposes `bioroffice` in `[project.scripts]`.
- [ ] `manifest.json` `version` matches both project files, the BRXT lock and
      `src/bioroffice/__init__.py`.
- [ ] Engine pin consistent: `RELEASE_TAG` and `SHA256SUMS` in
      `src/bioroffice/cli.py` match `extension/bin/SHA256SUMS`
- [ ] Bundled binary checksum verifies:
      `cd extension/bin && shasum -a 256 -c <(grep mac-arm64 SHA256SUMS)`
- [ ] Bundled binary runs, with a throwaway home so OfficeCLI cannot touch your own:
      `HOME=$(mktemp -d) OFFICECLI_SKIP_UPDATE=1 extension/bin/officecli-mac-arm64 --version`
      (without `OFFICECLI_SKIP_UPDATE=1` any officecli command line rewrites the
      officecli skill files it finds installed for other agents in the home folder)
- [ ] Each `skills/<slug>/SKILL.md` starts with `---` YAML frontmatter
      containing single-line `name:` and `description:`
- [ ] `python3 -I -B -m unittest discover -s tests -v` passes the offline tests
      for the launcher, MCP proxy and bundled skill text.
- [ ] Release verification also runs that command with
      `BIOROFFICE_TEST_LIVE_ENGINE=1` to check the bundled engine's tool
      description, skills, help, usage and errors.
- [ ] `scripts/build_brxt.sh` succeeds and prints `BRXT structure OK`
- [ ] The `.brxt` has `manifest.json`, `README.md`, `pyproject.toml` and
      `uv.lock` at the archive root, plus a `src/` directory.
- [ ] The BRXT project and lock come from `scripts/brxt/`. Local `.venv/`,
      `__pycache__/` and `.DS_Store` files are absent.
- [ ] `LICENSE`, `NOTICE` and `licenses/OfficeCLI/{LICENSE,NOTICE,THIRD-PARTY-NOTICES.txt}`
      **are** in the zip (`unzip -l dist/bioroffice.brxt`)
- [ ] Bundle size is sane (~11–12 MB compressed)

## 2. Install simulation (before touching a real BioRouter)

- [ ] Extract the `.brxt` to a temp dir **without preserving file modes**
      (mimics BioRouter's AdmZip extraction): binary must arrive
      non-executable
- [ ] `uv sync --locked` completes cleanly in the extracted dir (< 120 s — BioRouter's
      install timeout)
- [ ] Launch exactly as BioRouter does:
      `uv run --directory <temp-dir> src/bioroffice_entry.py`
  - [ ] After startup, verify that the extracted binary is executable on
        macOS or Linux. Run `test -x` with the path to the binary.
  - [ ] MCP `initialize` handshake returns serverInfo `officecli` at the
        pinned version
  - [ ] `tools/list` returns the `officecli` tool
  - [ ] A `tools/call` `create` writes a real file
- [ ] Functional suite passes (27 checks):
      `python3 scripts/functional_test.py <temp-dir>`
- [ ] OfficeCLI JSON examples from all five bundled guides run:
      `python3 scripts/check_skill_examples.py <extension-dir> [scratch-parent]`

## 3. Real BioRouter installation (GUI + state)

- [ ] Back up `~/.config/biorouter/config.yaml` first
- [ ] Launch the dev app with Playwright debugging
      (`ENABLE_PLAYWRIGHT=true`, CDP port; or `just dev-ui-playwright`)
- [ ] Extensions tab → **Add Extension** opens the .brxt modal
- [ ] Selecting `bioroffice.brxt` shows the manifest preview card
      (BiorOffice, 1.2.2) and **Skills included** listing all five skills
- [ ] Configure step shows the one **optional** env var; **Install
      Extension** is enabled without entering anything
- [ ] Install completes: modal closes, toast "Extension installed and enabled",
      no error banner
- [ ] On disk: `~/.config/biorouter/extensions/bioroffice/` contains
      `manifest.json`, `bin/officecli-mac-arm64`, `.venv/`, and
      `skills/*/SKILL.md`
- [ ] `config.yaml` gains a `bioroffice` stdio entry:
      `cmd: uv`, `args: [run, --directory, …/extensions/bioroffice, src/bioroffice_entry.py]`,
      `enabled: true`
- [ ] BiorOffice appears in the Extensions list, toggled on

## 4. Live usage in BioRouter (agent-level)

- [ ] **Skills discovered:** all five SKILL.md files exist under
      `extensions/bioroffice/skills/` with valid frontmatter, and in a chat
      the agent can `loadSkill` `bioroffice-office-suite` successfully.
      (The backend SkillsClient scans `extensions/*/skills/` at session
      start; note the GUI Skills page and chat-bar skills dropdown only list
      *user-level* skill dirs — extension skills are agent-side by design,
      same as the existing spokeagent extension.)
- [ ] **New chat session** starts with the extension enabled and the
      `officecli` tool available to the agent
- [ ] **PowerPoint:** agent creates a .pptx with titled slides, text shapes,
      and a table; `view outline` confirms structure; file opens in
      PowerPoint/Keynote
- [ ] **Word:** agent creates a .docx with Title/Heading styles, bold+colored
      run formatting, a styled table, header/footer, and a hyperlink;
      `view annotated` confirms formatting; file opens in Word/Pages
- [ ] **Excel:** agent creates an .xlsx with cross-sheet `VLOOKUP`, nested
      `IF`, `SUMIFS`, `SUMPRODUCT`, number formats, conditional formatting,
      a named range, and a chart; `get` on formula cells returns **computed
      values** (engine evaluates formulas at save); file opens in Excel/Numbers
- [ ] **Dynamic skill loading:** agent calls `load_skill` (`pptx` / `word` /
      `excel` / `financial-model` / …) and receives non-trivial guidance text
- [ ] **Validation:** `validate` reports each generated file OpenXML-valid;
      `view issues` reports no blocking problems
- [ ] **Uninstall path:** removing the extension deletes
      `~/.config/biorouter/extensions/bioroffice/` including bundled skills

---

## Automated coverage

| Checklist | Automated by |
| --- | --- |
| 1 + 2 | `tests/test_engine_text.py` (no install, update or download text in any bundled skill or anything the engine returns; the proxy) + `scripts/build_brxt.sh` (structure, versions, pins, notices) + `scripts/functional_test.py` (27 checks: tool surface, dynamic skills, PPTX, DOCX, XLSX with formula readback, OpenXML validation, no `~/.officecli` state) + `scripts/check_skill_examples.py` (every skill example) |
| 3 + 4 | `e2e/bioroffice-install.spec.ts` (Playwright, 9 tests: GUI install, disk/config assertions, skills tab, live agent chat creating a .pptx) |

## Verification record, v1.1.2 (2026-11-28)

Run on macOS arm64 against this tree and the bundle `build_brxt.sh` built from it
(OfficeCLI v1.0.163, unchanged), each with a throwaway `HOME`:

- `tests/test_engine_text.py`: the new and extended tests were run first on the
  1.1.1 launcher, where they failed (612 failures and 2 errors: every reported
  spelling and the generated ones reached the engine, the engine's install, mcp
  and skills usage kept its list of agents and its MCP registration lines, and a
  leading `--json` cut a line out of a document's JSON). After the fix, **35 tests
  pass** on Python 3.15, 3.12 and 3.11, the live engine tests included.
- A fuzz of 9,000 random top-level commands (three seeds) against the bundled
  engine: every command for which the engine printed its install, mcp or skills
  usage is refused by the launcher, and no filtered answer kept any of that text.
- `build_brxt.sh` OK, built into a scratch folder and again in place, with the
  same SHA-256 (`c51ed93a…3608`); the bundle holds the 1.1.2 manifest, package,
  skills and launcher, the binary with its unchanged SHA-256 (`12bbe7c3…cbe1`) and
  OfficeCLI's LICENSE, NOTICE and THIRD-PARTY-NOTICES.txt byte for byte.
- `functional_test.py` on the extracted bundle (executable bit removed first):
  **27/27 checks passed**, no `~/.officecli` state.
- `check_skill_examples.py`: **63 examples, 0 failed**; the screenshot example
  was held out of this local run because it starts the machine's own browser.
- Biorouter 1.94.6 `biorouter extension install` into an isolated profile
  installed and enabled the bundle; the command it registered refused all seven
  reported spellings, served `load_skill word-form` and `--help` with no install,
  download or registration text, and returned a `--json view` of a document with
  the document's own text.
- Not run for this release: the Playwright GUI specs, a live model session, and
  Windows and Linux. The fix needs its own independent review before it is
  tagged.

## Verification record, v1.1.1 (2026-11-28)

Run on macOS arm64 against this tree and the bundle `build_brxt.sh` built from it
(OfficeCLI v1.0.163, unchanged), each with a throwaway `HOME`:

- `tests/test_engine_text.py`: written first and run on the 1.1.0 code, where it
  failed (the live run showed `load_skill word-form` returning the installer,
  the morph-ppt file list pointing at skill installs, and `install` and `help`
  printing install usage). After the fix, **31 tests pass** on Python 3.15 and
  3.10, the live engine tests included.
- `build_brxt.sh` OK; the bundle holds the 1.1.1 manifest and launcher, the
  binary with its unchanged SHA-256 (`12bbe7c3…cbe1`) and OfficeCLI's LICENSE,
  NOTICE and THIRD-PARTY-NOTICES.txt byte for byte.
- `functional_test.py`: **27/27 checks passed**, no `~/.officecli` state.
- `check_skill_examples.py`: **62 examples, 0 failed**; the screenshot example
  was held out of this local run because it starts the machine's own Chrome.
- Biorouter 1.94.6 `biorouter extension install` into an isolated profile
  installed and enabled the bundle, and the command it registered served
  `load_skill word-form` with no install, update or download instruction and
  refused `install`.
- Not run for this release: the Playwright GUI specs, a live model session, and
  Windows and Linux. The fix needs its own independent review before it is
  tagged.

## Verification record — v1.1.0 (2026-11-22)

Run against the bundle built from this tree (OfficeCLI v1.0.163), each with a
throwaway `HOME` and `BIOROUTER_PATH_ROOT`:

- `build_brxt.sh` OK (versions agree, the bundled binary matches its pin, the
  five notice files are in `unzip -l`).
- `functional_test.py`: **27/27 checks passed**, and the engine wrote no
  `~/.officecli` state.
- `check_skill_examples.py`: **63 examples, 0 failed**; the one screenshot
  example is skipped on a machine with no headless browser.
- Live Biorouter run (CLI install into a fresh profile, Versa gpt-5.5,
  autonomous mode): the model loaded the `word` skill, created, batched, saved
  and read back a .docx; the file holds a `Heading1` paragraph and the body text.
- Redirect check before the `manifest.repository` change:
  `gh api repos/Broccolito/BiorOffice/releases/latest` answers with the
  BaranziniLab release (HTTP 301 to `repositories/1264708040`, then 200).

## Verification record — v1.0.0 (2026-06-09)

All four checklists were executed against BioRouter dev (v1.80.1, macOS arm64):

- Checklists 1–2: `build_brxt.sh` OK; install simulation (exec-bit-stripped
  extraction + `uv sync` + `uv run` launch) OK; **24/24 functional checks
  passed** against both the simulated and the real installed extension.
- Checklist 3: installed through the real GUI (Playwright over CDP,
  `ENABLE_PLAYWRIGHT=true`): manifest + 4-skill preview shown, install
  succeeded, registered enabled in `config.yaml`, listed in Extensions —
  **7/7 e2e assertions passed** (`bioroffice-install.spec.ts`).
- Checklist 4: live agent session (gpt-5.2, autonomous mode) called
  `loadSkill("bioroffice-office-suite")` and the `officecli` tool to create
  a deck, then self-verified with `view outline` — **2/2 e2e assertions
  passed** (`bioroffice-verify.spec.ts`); file independently validated
  (OpenXML valid, correct outline). Evidence: `docs/evidence/`.

## Known constraints

- The bundle ships only the **macOS arm64** engine binary; other platforms
  auto-download the pinned release (one-time network access) with SHA-256
  verification.
- BioRouter's zip extraction does not preserve the executable bit — the
  launcher restores it on every start (also covers manual unzips).
- The launcher always sets `OFFICECLI_SKIP_UPDATE=1` and
  `OFFICECLI_NO_AUTO_INSTALL=1`: the engine is pinned and never updates or
  installs itself.
- The launcher runs the engine as a child and filters the text the engine
  writes for the agent (since 1.1.1): OfficeCLI's setup sections, skill-install
  pointers, download commands and the list of agents it installs into never reach
  the agent, and `install`, `mcp`, `skills install` and their help are refused in
  any spelling (since 1.1.2; 1.1.1 read only the first word). A new OfficeCLI pin must pass
  `tests/test_engine_text.py` before release.
- `view screenshot` requires a headless browser on the host (Playwright /
  Chrome / Firefox); `view html` has no such dependency.
