# Security Policy

## Supported Versions

| Version | Supported |
|---------|-----------|
| Fork 1.0.x | ✅ |

## Reporting a Vulnerability

Open an issue tagged `security`. Do not post exploit details, working commands, or reproduction steps publicly.

## Scope

This project runs with administrator privileges (`sudo`) to write to USB drives via Apple's `createinstallmedia` tool.

**Risks to be aware of:**
- Running with `sudo` grants root access. Only run this tool from source you trust.
- The target device is validated as external (`diskutil info` → `Device Location: External`) before any write operation. This is a safety guard, not a guarantee — always verify `diskutil list` output yourself before proceeding.
- The tool does not make network requests during the USB build phase.
- Download operations (GUI only) fetch exclusively from official Apple CDN domains. Non-Apple URLs are blocked in code (`engine/config.py: is_official_apple_url()`).

**Never run untrusted forks of this tool.** A malicious fork could substitute a different device path and erase an internal drive.
