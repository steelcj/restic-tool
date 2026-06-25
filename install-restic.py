#!/usr/bin/env python3
"""install-restic.py - detect the latest stable restic release, install it for the
current user with SHA-256 verification against the published SHA256SUMS file, and
render the wrapper at ~/bin/restic so the installed version runs from anywhere.

Layout:
  binary   ~/bin/restic-tool/<version>/restic
  wrapper  ~/bin/restic  (rendered from scripts/nix/restic)

Supported:
  Linux   x86_64, aarch64
  macOS   x86_64 (Intel), arm64 (Apple Silicon)
  Windows x86_64  -- binary installs; wrapper pending (see ROADMAP.md)

Other platforms fail with an explicit message; see ROADMAP.md for planned bringup.
Requires only the Python standard library (Python 3.8+).

Usage: python3 install-restic.py

Asset format:
  Linux/macOS:  restic_<version>_<os>_<arch>.bz2   (bzip2-compressed single binary)
  Windows:      restic_<version>_windows_amd64.zip

Checksums: SHA256SUMS published alongside each release (two-column: <hash>  <filename>).
"""

from __future__ import annotations

import bz2
import hashlib
import json
import os
import platform
import shutil
import stat
import subprocess
import sys
import zipfile
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

API_URL = "https://api.github.com/repos/restic/restic/releases/latest"
RELEASE_BASE = "https://github.com/restic/restic/releases/download"
USER_AGENT = "restic-tool-installer"

REPO_DIR = Path(__file__).resolve().parent
NIX_TEMPLATE_PATH = REPO_DIR / "scripts" / "nix" / "restic"
GITIGNORE_PATH = REPO_DIR / ".gitignore"
GITIGNORE_LINES = ["[0-9]*.[0-9]*.[0-9]*/"]

BIN_DIR = Path.home() / "bin"
TOOL_DIR = BIN_DIR / "restic-tool"
NIX_WRAPPER_PATH = BIN_DIR / "restic"

# (system, machine) -> (os_fragment, arch_fragment, archive_ext, binary_name_in_archive)
# Asset filenames follow the pattern: restic_<version>_<os>_<arch>.<ext>
# The bz2 archives are compressed single files (not tarballs); the binary inside
# is named "restic" on nix and "restic.exe" on Windows (which uses zip).
ASSET_PLATFORMS = {
    ("Linux",   "x86_64"):  ("linux",   "amd64", "bz2", "restic"),
    ("Linux",   "aarch64"): ("linux",   "arm64", "bz2", "restic"),
    ("Darwin",  "x86_64"):  ("darwin",  "amd64", "bz2", "restic"),
    ("Darwin",  "arm64"):   ("darwin",  "arm64", "bz2", "restic"),
    ("Windows", "AMD64"):   ("windows", "amd64", "zip", "restic.exe"),
}


def log(message: str) -> None:
    print(f"[restic-install] {message}")


def fail(message: str) -> None:
    print(f"[restic-install] ERROR: {message}", file=sys.stderr)
    sys.exit(1)


def detect_platform() -> tuple[str, str]:
    key = (platform.system(), platform.machine())
    if key not in ASSET_PLATFORMS:
        fail(
            f"platform {key[0]}/{key[1]} is not supported by this installer; "
            "see ROADMAP.md for planned platform bringup"
        )
    return key


def fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return response.read()
    except (urllib.error.URLError, OSError) as error:
        fail(f"download failed for {url}: {error}")
    raise AssertionError("unreachable")


def latest_version() -> str:
    log("querying GitHub for the latest stable release")
    try:
        release = json.loads(fetch(API_URL))
    except json.JSONDecodeError as error:
        fail(f"could not parse the GitHub API response: {error}")
    tag = release.get("tag_name", "")
    if not tag.startswith("v") or len(tag) < 2:
        fail(f"unexpected tag_name in API response: {tag!r}")
    return tag[1:]


def asset_name(version: str, os_frag: str, arch_frag: str, ext: str) -> str:
    # Note: no "v" prefix in the filename, unlike the git tag.
    return f"restic_{version}_{os_frag}_{arch_frag}.{ext}"


def expected_checksum(checksums_text: str, name: str) -> str:
    for line in checksums_text.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1] == name:
            return parts[0]
    fail(f"{name} is not listed in SHA256SUMS")
    raise AssertionError("unreachable")


def binary_ok(binary_path: Path, version: str) -> bool:
    if not (binary_path.is_file() and os.access(binary_path, os.X_OK)):
        return False
    try:
        result = subprocess.run(
            [str(binary_path), "version"],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except OSError:
        return False
    # restic version outputs: "restic X.Y.Z compiled with goX.Y on os/arch"
    return result.returncode == 0 and version in result.stdout


def render_wrapper(version: str) -> str:
    if not NIX_TEMPLATE_PATH.is_file():
        fail(f"wrapper template not found at {NIX_TEMPLATE_PATH}")
    template = NIX_TEMPLATE_PATH.read_text(encoding="utf-8")
    if "__RESTIC_VERSION__" not in template:
        fail(f"{NIX_TEMPLATE_PATH} does not contain the __RESTIC_VERSION__ placeholder")
    return template.replace("__RESTIC_VERSION__", version)


def ensure_gitignore() -> None:
    existing = ""
    if GITIGNORE_PATH.is_file():
        existing = GITIGNORE_PATH.read_text(encoding="utf-8")
    existing_lines = existing.splitlines()
    missing = [line for line in GITIGNORE_LINES if line not in existing_lines]
    if not missing:
        return
    log(f"adding {len(missing)} entr{'y' if len(missing) == 1 else 'ies'} to {GITIGNORE_PATH}")
    with GITIGNORE_PATH.open("a", encoding="utf-8") as handle:
        if existing and not existing.endswith("\n"):
            handle.write("\n")
        for line in missing:
            handle.write(line + "\n")


def install_binary(
    version: str,
    os_frag: str,
    arch_frag: str,
    ext: str,
    binary_name: str,
    binary_path: Path,
) -> None:
    name = asset_name(version, os_frag, arch_frag, ext)
    base = f"{RELEASE_BASE}/v{version}"

    log(f"downloading {base}/{name}")
    archive_bytes = fetch(f"{base}/{name}")

    log("downloading SHA256SUMS")
    checksums_text = fetch(f"{base}/SHA256SUMS").decode("utf-8")

    log("verifying SHA-256 checksum")
    expected = expected_checksum(checksums_text, name)
    actual = hashlib.sha256(archive_bytes).hexdigest()
    if actual != expected:
        fail(f"checksum verification failed for {name}; do not install this artefact")

    log(f"extracting {binary_name}")
    with tempfile.TemporaryDirectory() as workdir_name:
        workdir = Path(workdir_name)

        if ext == "bz2":
            # bz2 is a compressed single file, not a tarball.
            binary_bytes = bz2.decompress(archive_bytes)
            extracted = workdir / binary_name
            extracted.write_bytes(binary_bytes)
        elif ext == "zip":
            archive_path = workdir / name
            archive_path.write_bytes(archive_bytes)
            with zipfile.ZipFile(archive_path, "r") as zf:
                names = zf.namelist()
                if binary_name not in names:
                    fail(
                        f"the archive does not contain '{binary_name}'; "
                        f"found: {names}"
                    )
                zf.extract(binary_name, path=workdir)
            extracted = workdir / binary_name
        else:
            fail(f"unsupported archive extension: {ext}")

        log(f"installing binary to {binary_path}")
        binary_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(extracted, binary_path)
        binary_path.chmod(
            stat.S_IRWXU | stat.S_IRGRP | stat.S_IXGRP | stat.S_IROTH | stat.S_IXOTH
        )

    if not binary_ok(binary_path, version):
        fail(f"installed binary does not report version {version}")


def install_nix_wrapper(wrapper_content: str, version: str) -> None:
    log(f"writing wrapper {NIX_WRAPPER_PATH}")
    BIN_DIR.mkdir(parents=True, exist_ok=True)
    NIX_WRAPPER_PATH.write_text(wrapper_content, encoding="utf-8")
    NIX_WRAPPER_PATH.chmod(
        stat.S_IRWXU | stat.S_IRGRP | stat.S_IXGRP | stat.S_IROTH | stat.S_IXOTH
    )
    if not binary_ok(NIX_WRAPPER_PATH, version):
        fail(f"wrapper does not resolve restic {version}")


def post_install_notes() -> None:
    path_dirs = os.environ.get("PATH", "").split(os.pathsep)
    if str(BIN_DIR) not in path_dirs:
        log(
            f"NOTE: {BIN_DIR} is not in the current PATH; on Ubuntu, ~/.profile adds it "
            f"automatically at next login now that the directory exists, or run: "
            f'export PATH="{BIN_DIR}:$PATH"'
        )
    resolved = shutil.which("restic")
    if resolved and Path(resolved) != NIX_WRAPPER_PATH:
        log(
            f"WARNING: the shell currently resolves restic to {resolved}; remove the "
            f"competing installation or adjust PATH so {NIX_WRAPPER_PATH} takes precedence"
        )


def main() -> None:
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        fail(
            "this script installs to the invoking user's home directory; "
            "do not run with sudo"
        )

    if NIX_WRAPPER_PATH.exists() and not NIX_WRAPPER_PATH.is_file():
        fail(
            f"{NIX_WRAPPER_PATH} exists but is not a regular file; "
            "inspect and remove it, then rerun"
        )

    sys_key = detect_platform()
    os_frag, arch_frag, ext, binary_name = ASSET_PLATFORMS[sys_key]
    is_windows = sys_key[0] == "Windows"

    version = latest_version()
    log(f"latest stable version is v{version}")

    binary_path = TOOL_DIR / version / binary_name
    ensure_gitignore()

    if is_windows:
        binary_current = binary_ok(binary_path, version)
        if binary_current:
            log(f"restic v{version} binary is already present at {binary_path}; nothing to do")
            log("NOTE: Windows PATH wrapper is not yet implemented; see ROADMAP.md")
            return
        install_binary(version, os_frag, arch_frag, ext, binary_name, binary_path)
        log(f"restic v{version} installed to {binary_path}")
        log("NOTE: Windows PATH wrapper is not yet implemented; see ROADMAP.md")
        log(f"To use restic, call {binary_path} directly or add {binary_path.parent} to PATH")
        return

    wrapper_content = render_wrapper(version)
    binary_current = binary_ok(binary_path, version)
    wrapper_current = (
        NIX_WRAPPER_PATH.is_file()
        and NIX_WRAPPER_PATH.read_text(encoding="utf-8") == wrapper_content
    )

    if binary_current and wrapper_current:
        log(f"restic v{version} is already installed and active; nothing to do")
        return

    if binary_current:
        log(f"restic v{version} already present at {binary_path}; updating wrapper only")
    else:
        install_binary(version, os_frag, arch_frag, ext, binary_name, binary_path)

    install_nix_wrapper(wrapper_content, version)

    result = subprocess.run(
        [str(NIX_WRAPPER_PATH), "version"],
        capture_output=True,
        text=True,
        check=False,
    )
    log(f"active: {result.stdout.strip()}")
    post_install_notes()


if __name__ == "__main__":
    main()
