"""
BiorOffice — Microsoft Office automation MCP server for BioRouter.

This launcher locates the OfficeCLI engine binary (bundled with the
extension, or downloaded on first use for platforms whose binary is not
bundled), ensures it is executable, and then hands the process over to
``officecli mcp`` — OfficeCLI's native MCP stdio server. BioRouter then
speaks MCP directly to the engine with no protocol translation layer.
"""

import hashlib
import os
import platform
import stat
import subprocess
import sys
import urllib.request
from pathlib import Path

# Pinned engine release. Bump RELEASE_TAG and SHA256SUMS together.
RELEASE_TAG = "v1.0.163"
DOWNLOAD_BASE = f"https://github.com/iOfficeAI/OfficeCLI/releases/download/{RELEASE_TAG}"

SHA256SUMS = {
    "officecli-linux-arm64": "94dd4e1e5db095d2eec691a74c6fd508bf4b651432aade07d41a217cf997ff83",
    "officecli-linux-x64": "ba4d75d293aefee222659793074d569a3f94a34a28e2894bfe6d018015cffa95",
    "officecli-mac-arm64": "12bbe7c322a4114533bcc115e8ff6255917a35de0432c85111be534c82a9cbe1",
    "officecli-mac-x64": "d9737acd91771bcdbc33850423a7edc4a805cc8dd4053a910cd88401baba630c",
    "officecli-win-arm64.exe": "0ef9eff51e2df2ee7cdbfa35e3b5660914412bd288960ce0323c43720856f7f9",
    "officecli-win-x64.exe": "8c351bff88728b538f2754bbfd3a09ea2cf6199c78a9e4feeca717d0135a9f56",
}


def _log(msg: str) -> None:
    # stdout carries the MCP protocol; diagnostics must go to stderr.
    print(f"[bioroffice] {msg}", file=sys.stderr, flush=True)


def binary_name() -> str:
    system = platform.system().lower()
    machine = platform.machine().lower()
    arch = "arm64" if machine in ("arm64", "aarch64") else "x64"
    if system == "darwin":
        return f"officecli-mac-{arch}"
    if system == "linux":
        return f"officecli-linux-{arch}"
    if system == "windows":
        return f"officecli-win-{arch}.exe"
    raise RuntimeError(f"Unsupported platform: {system}/{machine}")


def candidate_dirs() -> list:
    """Places the bundled bin/ directory may live, in priority order."""
    dirs = []
    # Editable install: src/bioroffice/cli.py -> extension root is parents[2]
    here = Path(__file__).resolve()
    for parent in (here.parents[2], here.parents[1]):
        dirs.append(parent / "bin")
    # `uv run --directory <ext-dir>` runs from the extension directory
    dirs.append(Path.cwd() / "bin")
    # Canonical BioRouter install location
    dirs.append(
        Path.home() / ".config" / "biorouter" / "extensions" / "bioroffice" / "bin"
    )
    # Deduplicate, preserving order
    seen, out = set(), []
    for d in dirs:
        if d not in seen:
            seen.add(d)
            out.append(d)
    return out


def ensure_executable(path: Path) -> None:
    if os.name != "nt" and not os.access(path, os.X_OK):
        path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        _log(f"restored executable bit on {path}")


def verify_checksum(path: Path, name: str) -> bool:
    expected = SHA256SUMS.get(name)
    if not expected:
        return True
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    return digest == expected


def download_binary(name: str) -> Path:
    """Download the pinned engine binary for this platform (self-heal path
    for platforms whose binary is not bundled in the .brxt)."""
    for base in candidate_dirs():
        try:
            base.mkdir(parents=True, exist_ok=True)
            target = base / name
            url = f"{DOWNLOAD_BASE}/{name}"
            _log(f"downloading {url} -> {target}")
            tmp = target.with_suffix(target.suffix + ".part")
            urllib.request.urlretrieve(url, tmp)
            if not verify_checksum(tmp, name):
                tmp.unlink(missing_ok=True)
                raise RuntimeError(f"checksum mismatch for downloaded {name}")
            tmp.replace(target)
            ensure_executable(target)
            return target
        except OSError as exc:
            _log(f"cannot use {base}: {exc}")
            continue
    raise RuntimeError(f"could not download {name} into any writable location")


def resolve_binary() -> Path:
    override = os.environ.get("BIOROFFICE_OFFICECLI_PATH", "").strip()
    if override:
        path = Path(override).expanduser()
        if path.is_file():
            ensure_executable(path)
            _log(f"using override binary {path}")
            return path
        _log(f"BIOROFFICE_OFFICECLI_PATH={override} does not exist; ignoring")

    name = binary_name()
    for base in candidate_dirs():
        path = base / name
        if path.is_file():
            if not verify_checksum(path, name):
                _log(f"checksum mismatch for {path}; ignoring")
                continue
            ensure_executable(path)
            _log(f"using bundled binary {path}")
            return path

    _log(f"no bundled {name} found; fetching pinned release {RELEASE_TAG}")
    return download_binary(name)


def main() -> None:
    # The engine is pinned and checksum-verified, so it must never update
    # itself. OFFICECLI_SKIP_UPDATE=1 also stops OfficeCLI's version-change
    # step that rewrites officecli skill files already installed for other
    # agents (Copilot, Claude Code, ...) under the user's home folder.
    # OFFICECLI_NO_AUTO_INSTALL=1 stops it copying itself to ~/.local/bin.
    os.environ["OFFICECLI_SKIP_UPDATE"] = "1"
    os.environ["OFFICECLI_NO_AUTO_INSTALL"] = "1"
    binary = resolve_binary()
    _log(f"starting OfficeCLI MCP stdio server ({binary})")
    argv = [str(binary), "mcp"]
    if os.name == "nt":
        # exec semantics are unreliable for console stdio on Windows
        sys.exit(subprocess.call(argv))
    os.execv(str(binary), argv)


if __name__ == "__main__":
    main()
