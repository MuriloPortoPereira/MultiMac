[🇧🇷 Português](README.pt-BR.md) | 🇺🇸 English

# MultiMac

![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)
![macOS](https://img.shields.io/badge/macOS-Sierra%20→%20Sequoia-lightgrey)
![Validated](https://img.shields.io/badge/validated-9%2F9%20installers-brightgreen)

**macOS multiboot USB creator** — create a single USB drive bootable into any macOS version from Sierra (10.12) to Sequoia (15).

> **Fork of [MultiMac by KantBStoppd](https://github.com/KantBStoppd/MultiMac)**  
> This fork preserves the original author's history, license, and credit. All modifications are documented in [CHANGELOG.md](CHANGELOG.md).

---

## Table of Contents

1. [About this Fork](#about-this-fork)
2. [Features](#features)
3. [Differences from Original](#differences-from-original)
4. [Requirements](#requirements)
5. [Installation](#installation)
6. [Build from Source](#build-from-source)
7. [GUI Usage](#gui-usage)
8. [CLI Usage](#cli-usage)
9. [macOS Version Compatibility](#macos-version-compatibility)
10. [Storage Planning](#storage-planning)
11. [Security and Permissions](#security-and-permissions)
12. [Troubleshooting](#troubleshooting)
13. [FAQ](#faq)
14. [Validated Test](#validated-test)
15. [License](#license)

---

## About this Fork

The original MultiMac is an excellent GUI tool for creating multiboot macOS USB drives. This fork was created to fix compatibility issues discovered on **macOS 27 Apple Silicon** (the macOS version running on the development machine), and to add a CLI mode that bypasses a macOS TCC restriction that blocks the GUI from writing to removable volumes.

**Credits:** Original project by [KantBStoppd](https://github.com/KantBStoppd) — https://github.com/KantBStoppd/MultiMac

**Fork goals:**
- Fix Error 251 (`The copy of the installer app failed`) on macOS 27 Apple Silicon
- Restore Sierra and Catalina compatibility on Apple Silicon
- Add a fully functional CLI mode runnable with `sudo`
- Improve logging and error reporting
- Add bilingual documentation (English + Brazilian Portuguese)

---

## Features

| Feature | GUI | CLI |
|---------|-----|-----|
| Select installers (Sierra → Sequoia) | ✅ | ✅ |
| Download installers from Apple servers | ✅ | — |
| Auto-partition USB drive (GPT/HFS+) | ✅ | ✅ |
| Reuse existing partitions | — | ✅ (`--skip-partition`) |
| Dry-run validation | — | ✅ (`--dry-run`) |
| APFS staging (zero extra disk space) | ✅ | ✅ |
| Sierra `--applicationpath` fix | ✅ | ✅ |
| Catalina IAESD.framework re-sign | ✅ | ✅ |
| Caffeinate (prevents sleep) | ✅ | ✅ |
| Live log file | ✅ | ✅ |
| External disk safety check | ✅ | ✅ |
| ISO conversion | ✅ | — |

---

## Differences from Original

| Area | Original MultiMac | This Fork |
|------|-------------------|-----------|
| Privilege elevation | `osascript with administrator privileges` | Also supports native `sudo` via CLI |
| macOS 27 TCC | Error 251 on removable volumes | Fixed via CLI mode |
| Sierra | May fail on Apple Silicon | Fixed (`--applicationpath` + Info.plist 12.6.03) |
| Catalina | May fail on Apple Silicon | Fixed (IAESD.framework re-sign) |
| APFS staging | ❌ | ✅ (`/Users/Shared/`, zero extra space) |
| Sleep prevention | ❌ | ✅ (`caffeinate -dims`) |
| Logging | Basic | Centralized, timestamped, rotating |
| CLI mode | ❌ | ✅ |
| Non-Apple URLs | Present (some stale) | Removed — only official Apple servers |
| Documentation | English only | English + Portuguese |

---

## Requirements

- **macOS** 12 Monterey or later (tested on macOS 27 Apple Silicon)
- **Python** 3.10+
- **wxPython** 4.3+ (for GUI)
- **PyInstaller** 6.x (for building .app)
- macOS installer `.app` files in `~/Desktop/MultiMac/Instaladores/APP/`
- USB drive of appropriate size (see [Storage Planning](#storage-planning))

### Dependencies

```
wxPython==4.3.2
pyinstaller==6.22.3
numpy==2.5.5
```

Install with:
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

---

## Installation

### Option A: Use pre-built .app

Download the latest release `.app` from the Releases page, move to `/Applications`, and open it.

### Option B: Run from source

```bash
git clone https://github.com/MuriloPortoPereira/MultiMac.git
cd MultiMac
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

---

## Build from Source

```bash
source .venv/bin/activate
pyinstaller MultiMac.spec
# Output: dist/MultiMac.app
```

> On Apple Silicon, build natively to get a universal binary.

---

## GUI Usage

1. Open `MultiMac.app`
2. Grant **Full Disk Access** in System Settings → Privacy & Security → Full Disk Access
3. Select the macOS installers you want on the USB drive
4. Select the target USB drive
5. Click **Start** and enter your administrator password when prompted

If Error 251 occurs (macOS 27 TCC blocking removable volume writes via osascript), use the CLI mode instead.

---

## CLI Usage

The CLI mode runs `createinstallmedia` directly under `sudo`, using the official Apple method and bypassing the macOS TCC block that affects the GUI on macOS 27.

### Basic usage

```bash
sudo python cli_usb_build.py --device /dev/diskN
```

### Reuse existing partitions (created by GUI)

```bash
sudo python cli_usb_build.py --device /dev/diskN --skip-partition
```

### Dry run (validate without writing)

```bash
python cli_usb_build.py --device /dev/diskN --dry-run
```

### Select specific installers

```bash
sudo python cli_usb_build.py --device /dev/diskN \
  --installers Sierra "High Sierra" Mojave Catalina
```

### Monitor progress live

```bash
# In a second terminal
tail -f /tmp/multimac_cli_live.log
```

### Full example (9 installers, existing partitions)

```bash
sudo python cli_usb_build.py --device /dev/disk14 --skip-partition
```

> **Safety:** The CLI refuses to run if the target device is not an external disk.

---

## macOS Version Compatibility

| macOS | Version | Architecture | Installer Type | Partition Size | Notes |
|-------|---------|--------------|----------------|----------------|-------|
| Sierra | 10.12 | Intel only | InstallESD.dmg | 8 GB | Requires `--applicationpath` fix |
| High Sierra | 10.13 | Intel only | InstallESD.dmg | 8 GB | |
| Mojave | 10.14 | Intel only | InstallESD.dmg | 9 GB | |
| Catalina | 10.15 | Intel only | InstallESD.dmg | 11 GB | Requires IAESD re-sign on Apple Silicon host |
| Big Sur | 11 | Universal | SharedSupport.dmg | 15 GB | First Apple Silicon-compatible installer |
| Monterey | 12 | Universal | SharedSupport.dmg | 15 GB | |
| Ventura | 13 | Universal | SharedSupport.dmg | 15 GB | |
| Sonoma | 14 | Universal | SharedSupport.dmg | 16 GB | |
| Sequoia | 15 | Universal | SharedSupport.dmg | 18 GB | |

**Installer types explained:**
- **InstallESD.dmg**: legacy format used by Sierra–Catalina. The installer `.app` must be complete (≥4 GB).
- **SharedSupport.dmg**: modern format used by Big Sur+. Contains a chunklist-verified image.
- **InstallAssistant.pkg**: minimal bootstrap used by Apple's MAS. Must be expanded to get the full `.app`.
- **Recovery image**: stripped installer for internet recovery only. Not suitable for USB creation.

**Downloading installers:**
- **Big Sur → Sequoia**: available in the MultiMac download panel (fetched from Apple's Software Update catalog).
- **Catalina and older**: must be obtained from Apple's legacy download page or the Mac App Store on a compatible Mac. These are no longer served by Apple's Software Update catalog.
- Apple proprietary installers are **not redistributed** in this repository.

---

## Storage Planning

Sizes below are actual post-write measurements from the [validated test](#validated-test).

| macOS | Used on USB |
|-------|-------------|
| Sierra | 4.7 GiB |
| High Sierra | 4.9 GiB |
| Mojave | 5.7 GiB |
| Catalina | 7.8 GiB |
| Big Sur | 12 GiB |
| Monterey | 13 GiB |
| Ventura | 13 GiB |
| Sonoma | 14 GiB |
| Sequoia | 16 GiB |

> **Note:** GB (10⁹) ≠ GiB (2³⁰). A 128 GB USB has ~119 GiB usable. Each partition also needs ~2 GiB headroom for HFS+ metadata and boot files.

### Recommended configurations

| Device | Configuration | Total |
|--------|--------------|-------|
| 16 GB | Sierra only | ~7 GiB |
| 32 GB | Sierra + High Sierra + Mojave | ~18 GiB |
| 64 GB | Sierra → Big Sur | ~48 GiB |
| 128 GB | **Sierra → Sequoia (all 9)** | ~91 GiB ✅ |
| 2 × 128 GB | Legacy set + Modern set | balanced |
| 256 GB | Full collection + room for future | ~91 GiB used |
| 512 GB | Full collection × 2 + extra space | comfortable |

**Performance notes:**
- Standard USB 2.0/3.0 flash drive: ~6–8 MB/s write, all 9 installers take ~4 hours.
- USB 3.2 Gen 2 / NVMe enclosure: ~200–400 MB/s, all 9 installers in ~15–30 minutes.
- External SSD (USB-C): recommended for frequent use and reliable boot performance.

---

## Security and Permissions

**Why sudo?**  
`createinstallmedia` requires root to write an HFS+ boot sector to a removable volume. On macOS 27, the TCC (Transparency, Consent, and Control) system blocks processes elevated via `osascript with administrator privileges` from writing to `/Volumes/*` — even with Full Disk Access granted. Running via `sudo` in Terminal uses the official Apple method and is not blocked by TCC.

**What the CLI does NOT do:**
- Does not modify the host macOS installation
- Does not write to any path other than the target USB device
- Does not download anything
- Refuses to run if the target is not an external disk

**Before running:**
```bash
# Always verify the device identifier first
diskutil list
# Confirm it says "External" before proceeding
diskutil info /dev/diskN | grep "Device Location"
```

---

## Troubleshooting

### Error 251 — "The copy of the installer app failed"

**Cause:** macOS 27 TCC blocks `osascript`-elevated processes from writing to removable volumes.  
**Fix:** Use the CLI mode with `sudo`:
```bash
sudo python cli_usb_build.py --device /dev/diskN --skip-partition
```

### "code signature invalid" on Catalina

**Cause:** Catalina's `IAESD.framework` has a legacy CodeDirectory (v=20100) that dyld rejects on Apple Silicon macOS 27.  
**Fix:** Automatically applied — the engine re-signs the framework in a staged copy before invoking `createinstallmedia`. No action needed.

### Sierra fails with "An error occurred installing macOS"

**Cause:** Sierra's `createinstallmedia` requires the `--applicationpath` flag and an exact version string in `Info.plist`.  
**Fix:** Automatically applied — the engine patches `CFBundleShortVersionString` to `12.6.03` and adds `--applicationpath`.

### "BLOQUEADO POR SEGURANÇA: /dev/diskN NÃO é um disco externo"

**Cause:** The CLI's safety check rejected the device.  
**Fix:** Verify the correct disk identifier with `diskutil list`. Never pass an internal disk.

### Partition not mounted

```bash
diskutil mount /dev/diskNsX
```

### Staging directory left behind

```bash
sudo rm -rf /Users/Shared/MultiMac_Stage_*/
```

---

## FAQ

**Q: Can I use this on an Intel Mac?**  
A: Yes. The GUI and CLI both work on Intel. Sierra–Catalina installers boot only Intel machines. Big Sur+ installers are universal.

**Q: Can I add more macOS versions later?**  
A: Not to an existing multiboot drive (each version needs its own partition, sized in advance). You would need to repartition.

**Q: Does this work with macOS Tahoe or newer?**  
A: The partition size table includes entries for Tahoe/Golden Gate. Actual support depends on Apple releasing `createinstallmedia` for those versions.

**Q: Is the original MultiMac.app still needed?**  
A: The GUI app is for partitioning and selecting installers visually. The CLI mode (`cli_usb_build.py`) can do the full USB build independently if partitions already exist.

**Q: How do I get older installers (Sierra, High Sierra, Mojave, Catalina)?**  
A: These are no longer in Apple's Software Update catalog. They must be obtained from the Mac App Store on a compatible Mac, or from Apple's legacy download page (requires an Apple ID).

---

## Validated Test

The following test was performed on **2026-11-29** using this fork's CLI mode on a 128 GB USB drive (`/dev/disk14`).

| macOS | Partition | Used | Avail |
|-------|-----------|------|-------|
| Sierra | disk14s2 | 4.7 GiB | 2.6 GiB |
| High Sierra | disk14s3 | 4.9 GiB | 2.4 GiB |
| Mojave | disk14s4 | 5.7 GiB | 2.6 GiB |
| Catalina | disk14s5 | 7.8 GiB | 2.4 GiB |
| Big Sur | disk14s6 | 12 GiB | 2.5 GiB |
| Monterey | disk14s7 | 13 GiB | 2.0 GiB |
| Ventura | disk14s8 | 13 GiB | 1.3 GiB |
| Sonoma | disk14s9 | 14 GiB | 1.7 GiB |
| Sequoia | disk14s10 | 16 GiB | 6.0 GiB |

**Start:** 16:30:43 · **End:** 20:31:47 · **Total:** 4 h 01 min 04 s  
**Result:** 9/9 installers written — `createinstallmedia` reported `Install media now available` for each.

> This validates that `createinstallmedia` completed without errors. Physical boot testing (Option-boot from each partition) was not performed in this run.

Full log: [docs/validation/test-2026-11-29.md](docs/validation/test-2026-11-29.md)

---

## License

This project is licensed under the **MIT License** — see [LICENSE](LICENSE).

Original work © KantBStoppd. Fork modifications © 2026 MuriloPortoPereira.
