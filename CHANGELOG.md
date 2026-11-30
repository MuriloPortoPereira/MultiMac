# Changelog

All notable changes to this fork of MultiMac are documented here.

For the original project history, see: https://github.com/KantBStoppd/MultiMac

---

## [Fork] 1.0.0 — 2026-11-29

### Added

- **`cli_usb_build.py`**: CLI mode that runs `createinstallmedia` directly under `sudo` (official Apple method), bypassing the macOS 27 TCC block that prevents `osascript`-elevated processes from writing to removable volumes (`/Volumes/*`).
  - `--device /dev/diskN`: target USB drive (required)
  - `--installers [names...]`: select a subset of installers (default: all 9 in canonical order)
  - `--skip-partition`: reuse existing partitions created by the GUI — skips `diskutil partitionDisk`
  - `--dry-run`: validate disk and installers without writing anything
  - External disk safety guard: refuses to run if the device is not classified as `External` by `diskutil info`

- **`engine/logger.py`**: centralized, timestamped, rotating log module. Writes to `~/Desktop/MultiMac/Logs/multimac.log`. Auto-rotates at 5 MB.

- **`engine/config.py`**: shared workspace configuration, path constants, and utilities.
  - Resolves real home directory even when launched via `sudo` or AppleScript wrapper
  - Official Apple URL validator (`is_official_apple_url`, `normalize_apple_url`) — rejects all non-Apple download sources
  - `get_system_info()`: detects macOS version, build, architecture, and Rosetta 2 status
  - `get_free_space_bytes()`, `verify_directory_writable()`

- **`caffeinate -dims`** wrapping every `createinstallmedia` invocation to prevent system sleep during the build.

- **Live log file** at `/tmp/multimac_cli_live.log` written by the CLI during the build (readable with `tail -f`).

- **`MultiMac.spec`**: PyInstaller spec file for building the `.app` bundle.

- **`requirements.txt`**: pinned dependency list.

### Fixed

- **Error 251** (`The copy of the installer app failed`):
  - Root cause: on macOS 27, TCC blocks `osascript with administrator privileges`-elevated processes from writing to `/Volumes/*` even with Full Disk Access enabled.
  - Fix: `cli_usb_build.py` runs the entire build pipeline under native `sudo` in Terminal/iTerm2, which is not subject to this TCC restriction. The GUI path (`_run_privileged_script`) is preserved for backward compatibility.

- **Sierra compatibility** (`Install macOS Sierra`):
  - Fix 1: Sierra's `createinstallmedia` requires `--applicationpath <staged_app_path>`.
  - Fix 2: `CFBundleShortVersionString` in `Info.plist` is patched to `12.6.03` in the staged copy to satisfy the version check.

- **Catalina IAESD.framework** (`Install macOS Catalina`):
  - Root cause: Catalina's `IAESD.framework` uses legacy CodeDirectory v=20100, which dyld rejects on Apple Silicon macOS 27 (`code signature invalid`).
  - Fix: `_stage_installer_app()` probes `createinstallmedia --help`. If it fails with `code signature invalid`, the staged copy's `Frameworks/` binaries and `createinstallmedia` are ad-hoc re-signed with `/usr/bin/codesign --force --sign -`. The original installer `.app` is never modified.

- **APFS staging** in `/Users/Shared/MultiMac_Stage_<pid>/`:
  - Clones each installer `.app` using `cp -cR` (APFS reflinks — zero extra disk space on APFS volumes).
  - Avoids iCloud FileProvider and Desktop TCC locks that affect apps under `~/Desktop/`.
  - Each staged copy is deleted immediately after its `createinstallmedia` run completes.
  - `xattr -cr` strips quarantine flags, iCloud metadata, and Finder extended attributes from the staged copy.

- **Non-Apple URLs removed**: stale `archive.org`, `swcdn` HTTP links, and 403/404 URLs removed from the installer catalog. Only official Apple HTTPS endpoints are used.

- **Dynamic partition sizing** (`_partition_size_for()`): calculates required partition size from actual installer size + 2.6 GB headroom, with per-version minimums.

### Changed

- `engine/build_engine.py`: major refactor — APFS staging, Sierra/Catalina fixes, caffeinate, logging, and dynamic partition sizing integrated.
- `engine/downloader.py`: strict Apple URL validation; non-Apple sources rejected.
- `engine/installer_index.py` / `engine/apple_catalog.py`: catalog refreshed; legacy non-Apple entries removed.
- `engine/installer_extractor.py`: improved error handling.
- `engine/installer_scanner.py`: improved installer discovery and size calculation.
- `ui/download_installers_panel.py` / `ui/ui_mainframe.py` / `ui/ui_panels.py` / `ui/ui_widgets.py`: improved progress reporting and error display.
- `logic_installer.py` / `main.py`: aligned with new engine and config modules.

### Validated

- **9/9 installers** (Sierra → Sequoia) written to a 128 GB USB drive in **4 h 01 min** on 2026-11-29.
- All `createinstallmedia` runs completed with `Install media now available` or equivalent success message.
- Full log: [docs/validation/test-2026-11-29.md](docs/validation/test-2026-11-29.md)
