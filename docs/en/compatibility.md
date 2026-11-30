# Compatibility

## Supported versions

| macOS | Version | Architecture | Media Type |
|-------|---------|--------------|------------|
| Sierra | 10.12.6 | Intel only | InstallESD.dmg |
| High Sierra | 10.13.6 | Intel only | InstallESD.dmg |
| Mojave | 10.14.6 | Intel only | InstallESD.dmg |
| Catalina | 10.15.7 | Intel only | InstallESD.dmg |
| Big Sur | 11.x | Universal | SharedSupport.dmg |
| Monterey | 12.x | Universal | SharedSupport.dmg |
| Ventura | 13.x | Universal | SharedSupport.dmg |
| Sonoma | 14.x | Universal | SharedSupport.dmg |
| Sequoia | 15.x | Universal | SharedSupport.dmg |

## Notes

- **Sierra → Catalina**: boot only on Intel Macs. Installer must be the full `.app` format.
- **Big Sur → Sequoia**: boot on Intel and Apple Silicon. Use `SharedSupport.dmg` format with chunklist verification.
- **Tahoe / Golden Gate**: partition sizes defined in code; actual support depends on Apple releasing `createinstallmedia`.

## Host compatibility (Mac running MultiMac)

| Host | GUI | CLI | Notes |
|------|-----|-----|-------|
| Intel macOS 12+ | ✅ | ✅ | No special fixes needed |
| Apple Silicon macOS 27 | ✅* | ✅ | *GUI may show Error 251; use CLI |

## Automatically applied fixes

| Installer | Fix |
|-----------|-----|
| Sierra | `--applicationpath` + Info.plist 12.6.03 |
| Catalina | IAESD.framework re-sign |
| All | `caffeinate -dims`, APFS staging |
