# restic-tool

## Description

Detects the latest stable restic release, installs it for the current user with SHA-256 verification against the published `SHA256SUMS` file, and renders a wrapper at `~/bin/restic` so the installed version runs from anywhere.

Follows the same OSAT (OS-Agnostic Tool) pattern as [hugo-tool](https://github.com/steelcj/hugo-tool) and [rclone-tool](https://github.com/steelcj/rclone-tool). The installer is a self-contained Python script using only the standard library. It is idempotent: rerunning it does nothing if the latest version is already active, and otherwise installs the new version alongside the existing one without removing it.

## Requirements

- Python 3.8 or later (standard library only; no packages to install)
- Network access to `github.com` and the GitHub API
- `~/bin` on `PATH` (Ubuntu adds it automatically at next login once the directory exists)

### Supported platforms

| OS      | Architecture | Status                                        |
|---------|--------------|-----------------------------------------------|
| Linux   | x86_64       | Supported                                     |
| Linux   | aarch64      | Supported                                     |
| macOS   | arm64        | Supported (Apple Silicon)                     |
| macOS   | x86_64       | Supported (Intel)                             |
| Windows | x86_64       | Binary installs; wrapper pending (ROADMAP.md) |

Any unlisted `(OS, architecture)` combination fails with an explicit message directing to `ROADMAP.md`.

## Install

```
mkdir -p ~/bin
cd ~/bin
git clone git@github.com:steelcj/restic-tool.git
python3 restic-tool/install-restic.py
restic version
```

If `restic` is not found, open a new terminal; `~/bin` joins `PATH` at next login on Ubuntu. The installer will warn if another `restic` installation (e.g. from a system package manager) is shadowing the wrapper.

## Upgrade

Rerun the installer at any time:

```
cd ~/bin/restic-tool && git pull
python3 install-restic.py
```

It detects the latest stable release, does nothing if that version is already active, and otherwise installs it alongside the existing one without removing it. Previous versions remain available for rollback.

## Rollback

Installed versions sit side by side under `~/bin/restic-tool/<version>/`. To roll back, edit the active version path in the wrapper at `~/bin/restic`:

```sh
# Change this line in ~/bin/restic:
RESTIC_BIN="$HOME/bin/restic-tool/<previous-version>/restic"
```

The next `install-restic.py` run will re-render the wrapper to the latest release. Remove a version explicitly when it is no longer needed:

```
rm -rf ~/bin/restic-tool/<version>/
```

## Layout

```
~/bin/restic                              wrapper (rendered by installer)
~/bin/restic-tool/                        this repository
~/bin/restic-tool/install-restic.py       installer
~/bin/restic-tool/scripts/nix/restic      nix wrapper template
~/bin/restic-tool/scripts/windows/        Windows wrapper templates (ROADMAP)
~/bin/restic-tool/<version>/restic        installed binary (git-ignored)
```

Versioned binary directories match `[0-9]*.[0-9]*.[0-9]*/` and are added to `.gitignore` automatically on first install.

## See also

- [restic documentation](https://restic.readthedocs.io/)
- [restic releases](https://github.com/restic/restic/releases)
- [hugo-tool](https://github.com/steelcj/hugo-tool) — parallel installer this repository is modelled on
- [rclone-tool](https://github.com/steelcj/rclone-tool) — parallel installer
- [osat-tool](https://github.com/steelcj/osat-tool) — OSAT pattern reference
