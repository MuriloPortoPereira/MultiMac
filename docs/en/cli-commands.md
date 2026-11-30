# CLI Commands

## Reference

```
usage: cli_usb_build.py --device /dev/diskN [options]

required:
  --device /dev/diskN      Target USB device

optional:
  --installers [names...]  Installers in partition order
                           Default: Sierra "High Sierra" Mojave Catalina
                                    "Big Sur" Monterey Ventura Sonoma Sequoia
  --skip-partition         Reuse existing partitions on the drive
  --dry-run                Validate disk and installers without writing
```

## Examples

### Full build (all 9 installers)

```bash
sudo python cli_usb_build.py --device /dev/disk14
```

### Reuse existing partitions

```bash
sudo python cli_usb_build.py --device /dev/disk14 --skip-partition
```

### Dry run

```bash
python cli_usb_build.py --device /dev/disk14 --dry-run
```

### Legacy systems only

```bash
sudo python cli_usb_build.py --device /dev/disk5 \
  --installers Sierra "High Sierra" Mojave Catalina
```

### Monitor progress live

```bash
tail -f /tmp/multimac_cli_live.log
```

## Log locations

| Log | Path |
|-----|------|
| Persistent | `~/Desktop/MultiMac/Logs/multimac.log` |
| Live (CLI) | `/tmp/multimac_cli_live.log` |
