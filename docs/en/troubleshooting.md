# Troubleshooting — Real Errors and Solutions

This document records every real error encountered while developing and using MultiMac on macOS 27.2 (Darwin 27.2.0) Apple Silicon, along with the solutions that actually worked.

---

## Table of Contents

1. [Error 251 — TCC blocks writes to removable volumes](#1-error-251--tcc-blocks-writes-to-removable-volumes)
2. [Catalina — code signature invalid in IAESD.framework](#2-catalina--code-signature-invalid-in-iaesdframework)
3. [Sierra — An error occurred installing macOS](#3-sierra--an-error-occurred-installing-macos)
4. [Process interrupted mid-write](#4-process-interrupted-mid-write)
5. [Staging directory left behind](#5-staging-directory-left-behind)
6. [Desktop TCC lock — iCloud FileProvider blocks the original installer](#6-desktop-tcc-lock--icloud-fileprovider-blocks-the-original-installer)
7. [Extended attributes and quarantine (xattr)](#7-extended-attributes-and-quarantine-xattr)
8. [Disk identifier changes between sessions](#8-disk-identifier-changes-between-sessions)
9. [Partition not mounted after creation](#9-partition-not-mounted-after-creation)
10. [fzf warning in terminal (cosmetic)](#10-fzf-warning-in-terminal-cosmetic)

---

## 1. Error 251 — TCC blocks writes to removable volumes

### Symptom
```
The copy of the installer app failed.
createinstallmedia: exit code 251
```

### Context
This happened when the MultiMac GUI attempted to write the first installer (Sierra) after successfully creating 9 partitions on the USB drive. The partitions were created correctly, but the write failed immediately on the first copy.

### Root cause
On macOS 27 (Apple Silicon), `osascript with administrator privileges` uses `security_authtrampoline` internally. This mechanism **loses write permission to `/Volumes/*`** (removable volumes), even with **Full Disk Access** granted to MultiMac.app in Privacy & Security settings.

`createinstallmedia` tries to mount and write to the USB drive, and macOS rejects the operation with code 251 because the process was elevated via osascript rather than native sudo.

### What did NOT work
- Adding MultiMac.app to System Settings → Privacy & Security → Full Disk Access
- Restarting the app after granting permission
- Retrying through the GUI

### Solution that worked
Use CLI mode with native `sudo` in Terminal or iTerm2 (Apple's official method for `createinstallmedia`):

```bash
sudo ~/Desktop/MultiMac/Ferramentas/MultiMac-src/.venv/bin/python \
  ~/Desktop/MultiMac/Ferramentas/MultiMac-src/cli_usb_build.py \
  --device /dev/disk14 \
  --skip-partition
```

The `--skip-partition` flag reuses partitions already created by the GUI, avoiding reformatting the drive.

### Why it works
`sudo` in Terminal inherits full disk permissions including removable volumes. It does not go through osascript's `security_authtrampoline`.

---

## 2. Catalina — code signature invalid in IAESD.framework

### Symptom
```
[MultiMac] Applying Apple Silicon macOS signature compatibility on staged copy of Install macOS Catalina.app…
[Stage] Re-signing staged frameworks for Install macOS Catalina.app (legacy CodeDirectory compatibility)
```
Without this fix, `createinstallmedia --help` returns "code signature invalid" and the write fails before it starts.

### Root cause
Catalina (released 2019) ships `IAESD.framework` compiled with **CodeDirectory v=20100** (a legacy 2020 format). On macOS 27 Apple Silicon, dyld rejects this signature format when loading the binary.

### Fix implemented
The engine automatically detects the problem by running `createinstallmedia --help` on the staged copy. If the output contains "code signature invalid", it re-signs all framework binaries using ad-hoc signing:

```bash
codesign --force --sign - <framework_binary>
codesign --force --sign - <createinstallmedia>
```

The re-signing happens **only on the staged copy** in `/Users/Shared/`. The original installer in `APP/` is never modified.

### Real log output
```
[2026-11-29 17:10:03] [Stage] Re-signing staged frameworks for Install macOS Catalina.app
[2026-11-29 17:28:52] [4/9] DONE: Install macOS Catalina written successfully!
```

---

## 3. Sierra — An error occurred installing macOS

### Symptom
Without the fix, Sierra's `createinstallmedia` fails silently or returns an installation error.

### Root cause
macOS Sierra (10.12)'s `createinstallmedia` requires two things that newer versions do not:

1. **`--applicationpath` flag**: explicitly points to the installer `.app`
2. **Exact version in Info.plist**: `CFBundleShortVersionString` must be exactly `12.6.03`

### Fix implemented
The engine applies both automatically:

```bash
# Fix the version string in the staged Info.plist
plutil -replace CFBundleShortVersionString -string 12.6.03 \
  "/Users/Shared/MultiMac_Stage_<pid>/Install macOS Sierra.app/Contents/Info.plist"

# Use the correct flags when calling createinstallmedia
createinstallmedia \
  --volume /Volumes/Install\ macOS\ Sierra \
  --applicationpath "/Users/Shared/MultiMac_Stage_<pid>/Install macOS Sierra.app" \
  --nointeraction
```

### Real log output
```
[2026-11-29 16:42:39] [1/9] DONE: Install macOS Sierra written successfully!
```

---

## 4. Process interrupted mid-write

### Symptom
Sierra was being written (approximately 92% — 4.3 GB of 4.7 GB) when the iTerm2 tab was accidentally closed. The `createinstallmedia` process was killed before completing.

### What remained on disk
- All 9 partitions on the USB: **intact** (not affected)
- `/Volumes/Install macOS Sierra`: partition erased and partially written (unusable but not corrupted)
- `/Users/Shared/MultiMac_Stage_<pid>`: Sierra staging directory still present

### Solution
Clean up the residual staging and restart **without reformatting the drive** using `--skip-partition`:

```bash
sudo rm -rf /Users/Shared/MultiMac_Stage_* && \
sudo ~/Desktop/MultiMac/Ferramentas/MultiMac-src/.venv/bin/python \
  ~/Desktop/MultiMac/Ferramentas/MultiMac-src/cli_usb_build.py \
  --device /dev/disk14 \
  --skip-partition
```

`createinstallmedia` erases and recreates each partition individually before writing — so the Sierra partition was wiped and rewritten from scratch.

### Lesson learned
Never close the terminal tab while a write is in progress. For protection against accidents, use `nohup`:

```bash
# nohup option (continues even if the terminal closes)
sudo nohup ~/Desktop/MultiMac/Ferramentas/MultiMac-src/.venv/bin/python \
  ~/Desktop/MultiMac/Ferramentas/MultiMac-src/cli_usb_build.py \
  --device /dev/disk14 --skip-partition \
  > /tmp/multimac_nohup.log 2>&1 &
```

---

## 5. Staging directory left behind

### Symptom
```
ls /Users/Shared/
MultiMac_Stage_61940/   MultiMac_Stage_67009/
```

### Cause
Interrupted processes (Ctrl+C, closed terminal tab, fatal error) can leave staged installer copies in `/Users/Shared/`.

### Check
```bash
ls -la /Users/Shared/ | grep MultiMac
du -sh /Users/Shared/MultiMac_Stage_*/
```

### Fix
```bash
sudo rm -rf /Users/Shared/MultiMac_Stage_*/
sudo rm -rf /Users/Shared/MultiMac_ISO_Stage_*/
```

> **Note:** The engine cleans up automatically on normal exit. Residual directories only appear after abnormal interruptions.

---

## 6. Desktop TCC lock — iCloud FileProvider blocks the original installer

### Symptom
`createinstallmedia` fails when operating directly on the installer in `~/Desktop/MultiMac/Instaladores/APP/`.

### Cause
Folders inside `~/Desktop/` on Macs with iCloud Drive enabled are managed by the iCloud FileProvider daemon. Privileged processes (via osascript or sudo) may not have read/execute permission over files in these folders due to TCC restrictions.

### Fix implemented
The engine creates an APFS clone (zero extra disk space on APFS filesystems) of the installer in `/Users/Shared/` before any privileged operation:

```python
# APFS clone via cp -cR (zero extra space on APFS)
subprocess.run(["/bin/cp", "-cR", src, dst])
# Fallback to regular copy if not APFS
subprocess.run(["/bin/cp", "-R", src, dst])
```

`/Users/Shared/` is not managed by iCloud FileProvider and is accessible to root processes.

---

## 7. Extended attributes and quarantine (xattr)

### Symptom
Installers downloaded via browser or transferred from another Mac may have the `com.apple.quarantine` extended attribute, causing macOS to show security warnings or block execution.

### Check
```bash
xattr -l "/Applications/Install macOS Sequoia.app" | grep quarantine
```

### Fix implemented
The engine automatically removes all extended attributes from the staged copy:

```bash
xattr -cr "/Users/Shared/MultiMac_Stage_<pid>/Install macOS Sequoia.app"
```

The original installer is not modified.

---

## 8. Disk identifier changes between sessions

### Symptom
The USB drive that was `/dev/disk14` in one session may appear as `/dev/disk9` or another number after unplugging/replugging or restarting the Mac.

### How to find the correct identifier
```bash
diskutil list external
```

Look for the disk by size and name (e.g. `128 GB`, `MultiMac`):

```
/dev/disk14 (external, physical):
   #:                       TYPE NAME                    SIZE       IDENTIFIER
   0:      GUID_partition_scheme                        *128.0 GB   disk14
   1:                        EFI EFI                     209.7 MB   disk14s1
   2:                  Apple_HFS Install macOS Sierra    7.9 GB     disk14s2
   ...
```

### CLI safety check
`cli_usb_build.py` **automatically blocks** if the device is not classified as external:

```
BLOQUEADO POR SEGURANÇA: /dev/disk0 NÃO é um disco externo!
```

Never pass the Mac's internal disk (`disk0` or `disk1`) as the target.

---

## 9. Partition not mounted after creation

### Symptom
```
RuntimeError: Partition /dev/disk14s3 (High Sierra) is not mounted.
```

### Cause
macOS sometimes takes a moment to automatically mount newly created partitions.

### Fix
The CLI tries to mount automatically and waits 2 seconds. If it still fails:

```bash
diskutil mount /dev/disk14s3
# Or mount all at once:
diskutil mountDisk /dev/disk14
```

---

## 10. fzf warning in terminal (cosmetic)

### Symptom
```
/Users/muriloportopereira/.zshrc:17: command not found: fzf
```

### Cause
`.zshrc` references `fzf` (a fuzzy search tool) that is not installed.

### Fix (optional)
```bash
brew install fzf
```
Or comment out line 17 in `.zshrc`. Does not affect MultiMac.

---

## Summary

| Error | macOS affected | Root cause | Fix |
|-------|---------------|------------|-----|
| Error 251 | macOS 27 Apple Silicon | TCC blocks osascript on /Volumes | CLI with sudo |
| code signature invalid | Catalina on macOS 27 | IAESD.framework CodeDirectory v=20100 | Auto re-sign on staged copy |
| --applicationpath missing | Sierra (any macOS) | Legacy createinstallmedia | Flag and Info.plist fixed automatically |
| Process interrupted | Any | Accidental terminal close | --skip-partition + clean staging |
| Residual staging dir | Any | Abnormal interruption | sudo rm -rf /Users/Shared/MultiMac_Stage_* |
| Desktop TCC lock | macOS with iCloud Drive | FileProvider blocks root processes | Clone to /Users/Shared/ |
| Quarantine xattr | Any | Installer downloaded via browser | Auto xattr -cr on staged copy |
| Disk ID changes | Any | Reconnect / reboot | Always run diskutil list external first |

---

## Validated run — 2026-11-29

After applying all fixes above, 9/9 installers were successfully written to a 128 GB USB via CLI with sudo:

```
Start:    16:30:43
End:      20:31:47
Duration: 4 hours, 1 minute, 4 seconds
```

See full record in [`../validation/test-2026-11-29.md`](../validation/test-2026-11-29.md).
