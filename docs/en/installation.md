# Installation

## Prerequisites

- macOS 12 Monterey or later
- Python 3.10+
- macOS installer `.app` files in `~/Desktop/MultiMac/Instaladores/APP/`

## From source

```bash
git clone https://github.com/MuriloPortoPereira/MultiMac.git
cd MultiMac
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

## Building the .app

```bash
source .venv/bin/activate
pyinstaller MultiMac.spec
# Output: dist/MultiMac.app
```

Move `MultiMac.app` to `/Applications`.

## Required permissions

After first launch, grant **Full Disk Access**:

1. System Settings → Privacy & Security → Full Disk Access
2. Click `+` and add `MultiMac.app`
3. Enable the toggle
4. Reopen MultiMac

For CLI mode with `sudo`, no additional TCC configuration is needed.
