# ROADMAP

## Windows wrapper

Binary installation on Windows is supported. The wrapper (`restic.cmd`, `restic.ps1`) is present in `scripts/windows/` but the installer does not yet render or place it. The next step is to implement wrapper rendering in `install-restic.py` for `platform.system() == "Windows"` and validate end-to-end on Windows 11 x86_64.

Until the wrapper is validated, Windows users can call the binary directly at `%USERPROFILE%\bin\restic-tool\<version>\restic.exe` or add the version directory to their PATH manually.

## Additional architectures

restic publishes binaries for a wide range of platforms beyond the four covered here, including Linux 386, arm, arm64, mips, ppc64, riscv64, and s390x. These are not in `ASSET_PLATFORMS` because they have not been validated with this installer. Add an entry and test before marking as supported.
