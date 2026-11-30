# Troubleshooting

## Error 251 — The copy of the installer app failed

**Cause:** macOS 27 TCC blocks `osascript`-elevated processes from writing to `/Volumes/*`.

**Fix:**
```bash
sudo python cli_usb_build.py --device /dev/diskN --skip-partition
```

## code signature invalid (Catalina)

**Cause:** Catalina's `IAESD.framework` has legacy CodeDirectory v=20100, rejected by dyld on Apple Silicon macOS 27.

**Fix:** Applied automatically. No action needed.

## Sierra — An error occurred installing macOS

**Cause:** Sierra's `createinstallmedia` requires `--applicationpath` and an exact version string.

**Fix:** Applied automatically. No action needed.

## BLOQUEADO POR SEGURANÇA: not an external disk

**Cause:** CLI safety check rejected the device.

**Fix:** Verify the correct identifier:
```bash
diskutil list
diskutil info /dev/diskN | grep "Device Location"
```

## Partition not mounted

```bash
diskutil mount /dev/diskNsX
```

## Staging directory left behind

```bash
sudo rm -rf /Users/Shared/MultiMac_Stage_*/
```

## Insufficient disk space

Check actual capacity with `diskutil info /dev/diskN` and see the [Storage Planning](../README.md#storage-planning) table.
