import os
from engine.installer_scanner import scan_all_installers


# ---------------------------------------------------------
# Minimal, modern InstallerSpec
# ---------------------------------------------------------

class InstallerSpec:
    def __init__(self, name, version, path, size_bytes, size_label, icon=None):
        self.name = name
        self.version = version
        self.path = path
        self.size_bytes = size_bytes
        self.size_label = size_label
        self.icon = icon

    def __repr__(self):
        return f"InstallerSpec(name={self.name!r}, version={self.version!r}, path={self.path!r})"


# ---------------------------------------------------------
# Local installer detection (Desktop MultiMac + /Applications)
# ---------------------------------------------------------

def detect_installers(extra_paths=None):
    """
    Detect macOS installers in ~/Desktop/MultiMac/Instaladores (and configured folder)
    as well as /Applications, normalizing names for UI tiles.
    """
    installers = scan_all_installers(extra_paths=extra_paths)
    results = []

    for inst in installers:
        raw = inst.name.lower()

        if "sierra" in raw and "high" not in raw:
            name = "Sierra"
        elif "high sierra" in raw:
            name = "High Sierra"
        elif "mojave" in raw:
            name = "Mojave"
        elif "catalina" in raw:
            name = "Catalina"
        elif "big sur" in raw:
            name = "Big Sur"
        elif "monterey" in raw:
            name = "Monterey"
        elif "ventura" in raw:
            name = "Ventura"
        elif "sonoma" in raw:
            name = "Sonoma"
        elif "sequoia" in raw:
            name = "Sequoia"
        elif "tahoe" in raw:
            name = "Tahoe"
        elif "golden gate" in raw or "macos 27" in raw:
            name = "Golden Gate"
        else:
            continue

        spec = InstallerSpec(
            name,
            inst.version,
            inst.path,
            inst.size_bytes,
            f"{inst.size_gb} GB",
        )
        results.append(spec)

    return results


# ---------------------------------------------------------
# Validation helpers
# ---------------------------------------------------------

def validate_installer_structure(installer):
    name = os.path.basename(installer["path"])
    if not (name.startswith("Install macOS ") or name.startswith("Install OS X ")) or not name.endswith(".app"):
        return f"{installer['name']} has an invalid name"
    cim = os.path.join(installer["path"], "Contents", "Resources", "createinstallmedia")
    if not os.path.isfile(cim):
        return f"{installer['name']} não contém Contents/Resources/createinstallmedia"
    return None


def validate_drive_capacity(installer, drive):
    installer_size = installer["size_bytes"]
    drive_size = drive.get("size_bytes", 0)

    if drive_size < installer_size:
        return f"{installer['name']} requires {installer['size_label']} but the drive is too small"

    return None


def validate_installers(selected_installers, selected_drive):
    """
    Ensures selected installers are supported and the drive is valid.
    """
    errors = []

    if not selected_installers:
        errors.append("No installers selected.")
        return errors

    if not selected_drive:
        errors.append("No target drive selected.")
        return errors

    VALID_NAMES = {
        "Sierra",
        "High Sierra",
        "Mojave",
        "Catalina",
        "Big Sur",
        "Monterey",
        "Ventura",
        "Sonoma",
        "Sequoia",
        "Tahoe",
        "Golden Gate",
    }

    for inst in selected_installers:
        name = inst.get("name", "") if isinstance(inst, dict) else getattr(inst, "name", "")
        path = inst.get("path") if isinstance(inst, dict) else getattr(inst, "path", None)

        if not path:
            errors.append(f"{name}: Installer path is missing.")
            continue

        if name not in VALID_NAMES:
            errors.append(f"{name}: Unsupported macOS version.")

    return errors
