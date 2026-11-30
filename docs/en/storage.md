# Storage Planning

## Actual sizes (measured 2026-11-29)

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
| **Total** | **~91.1 GiB** |

## Configurations by capacity

| Device | Suggested configuration |
|--------|------------------------|
| 16 GB | Sierra or High Sierra |
| 32 GB | Sierra + High Sierra + Mojave |
| 64 GB | Sierra → Big Sur |
| 128 GB | Sierra → Sequoia (all 9) ✅ |
| 256 GB | Full collection + free space |
| 512 GB | Full collection × 2 |
| 1 TB | External SSD with all + room for future versions |

## Key concepts

- **GB vs GiB**: 1 GB = 10⁹ bytes; 1 GiB ≈ 1.074 GB. A 128 GB USB has ~119 GiB usable.
- **Download space**: each installer needs temporary space during extraction (typically 1–2× the final size).
- **Partition margin**: each partition is created with ~2 GiB extra for HFS+ filesystem metadata and boot files.
- **Performance**: standard USB 3.0 flash drive writes ~6–8 MB/s. External USB-C SSD writes ~200–500 MB/s.
