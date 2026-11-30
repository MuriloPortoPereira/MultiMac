import os
import plistlib
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional

from engine.config import (
    DEFAULT_INSTALLERS_DIR,
    EXTENSION_SUBDIRS,
    get_download_dir,
    get_temp_dir,
    load_config,
)


@dataclass
class InstallerInfo:
    path: str
    name: str
    version: Optional[str]
    size_bytes: int
    has_createinstallmedia: bool = True

    @property
    def size_gb(self) -> float:
        return round(self.size_bytes / (1024 ** 3), 2)


# ---------------------------------------------------------
# Public API
# ---------------------------------------------------------

def scan_all_installers(extra_paths: Optional[List[str]] = None) -> List[InstallerInfo]:
    """
    Scan for local 'Install macOS *.app' (and 'Install OS X *.app') bundles in:
      1. Configured download directory (~/Desktop/MultiMac/Instaladores/ and APP/)
      2. Default ~/Desktop/MultiMac/Instaladores/
      3. /Applications
      4. Any configured extra_installer_dirs or passed extra_paths
    """
    installers: List[InstallerInfo] = []

    cfg = load_config()
    search_dirs: List[str] = []

    dl_dir = str(get_download_dir())
    search_dirs.append(dl_dir)
    search_dirs.append(str(DEFAULT_INSTALLERS_DIR))

    for p in cfg.get("extra_installer_dirs") or []:
        if p and p not in search_dirs:
            search_dirs.append(p)

    if extra_paths:
        for p in extra_paths:
            if p and p not in search_dirs:
                search_dirs.append(p)

    # Scan user Desktop / configured folders first (so Desktop installers take priority)
    for p in search_dirs:
        installers.extend(find_installers_in_path(p))

    # Also scan /Applications for backward compatibility
    installers.extend(find_installers_in_applications())

    # Deduplicate by resolved path
    unique: Dict[str, InstallerInfo] = {}
    for inst in installers:
        resolved = os.path.realpath(inst.path)
        if resolved not in unique:
            unique[resolved] = inst

    return list(unique.values())


def scan_local_artifacts(download_dir: Optional[str | Path] = None) -> Dict[str, List[Path]]:
    """
    Scan <download_dir> for organized local files across APP, PKG, DMG, ISO, IPSW,
    plus resumable .part files in ~/Desktop/MultiMac/Temporarios.
    """
    base = Path(download_dir) if download_dir else get_download_dir()
    found: Dict[str, List[Path]] = {
        "APP": [],
        "PKG": [],
        "DMG": [],
        "ISO": [],
        "IPSW": [],
        "PART": [],
    }

    for ext, sub in EXTENSION_SUBDIRS.items():
        sub_dir = base / sub
        if not sub_dir.is_dir():
            continue
        try:
            for item in sorted(sub_dir.iterdir()):
                if item.name.startswith("."):
                    continue
                if item.suffix.lower() == ext:
                    found[sub].append(item)
        except PermissionError:
            continue

    temp_dir = get_temp_dir()
    if temp_dir.is_dir():
        try:
            for item in sorted(temp_dir.iterdir()):
                if item.is_file() and item.name.endswith(".part"):
                    found["PART"].append(item)
        except PermissionError:
            pass

    return found


# ---------------------------------------------------------
# Discovery
# ---------------------------------------------------------

def find_installers_in_applications() -> List[InstallerInfo]:
    apps_dir = "/Applications"
    results: List[InstallerInfo] = []

    if not os.path.isdir(apps_dir):
        return results

    try:
        entries = os.listdir(apps_dir)
    except PermissionError:
        return results

    for entry in entries:
        name = entry.lower()
        if not ((name.startswith("install macos ") or name.startswith("install os x ")) and name.endswith(".app")):
            continue

        full_path = os.path.join(apps_dir, entry)
        info = build_installer_info_from_app(full_path)
        if info:
            results.append(info)

    return results


def find_installers_in_path(path: str) -> List[InstallerInfo]:
    expanded = os.path.expanduser(path)
    if not os.path.isdir(expanded):
        return []
    return _scan_directory_for_installers(expanded, max_depth=3)


def _scan_directory_for_installers(root: str, max_depth: int = 3) -> List[InstallerInfo]:
    installers: List[InstallerInfo] = []
    if max_depth < 0:
        return installers

    try:
        entries = list(os.scandir(root))
    except (PermissionError, OSError):
        return installers

    for entry in entries:
        try:
            if entry.is_dir(follow_symlinks=False):
                name = entry.name.lower()
                if (name.startswith("install macos ") or name.startswith("install os x ")) and name.endswith(".app"):
                    info = build_installer_info_from_app(entry.path)
                    if info:
                        installers.append(info)
                elif not name.endswith(".app") and not name.startswith("."):
                    installers.extend(_scan_directory_for_installers(entry.path, max_depth=max_depth - 1))
        except (PermissionError, OSError):
            continue

    return installers


# ---------------------------------------------------------
# Installer info extraction
# ---------------------------------------------------------

def build_installer_info_from_app(path: str) -> Optional[InstallerInfo]:
    info_plist_path = os.path.join(path, "Contents", "Info.plist")
    if not os.path.isfile(info_plist_path):
        return None

    bundle_name = os.path.basename(path).replace(".app", "")
    version = None
    try:
        with open(info_plist_path, "rb") as f:
            pl = plistlib.load(f)
        version = pl.get("CFBundleShortVersionString") or pl.get("CFBundleVersion")
    except Exception:
        version = None

    cim_path = os.path.join(path, "Contents", "Resources", "createinstallmedia")
    has_cim = os.path.isfile(cim_path)

    size_bytes = compute_directory_size(path)

    return InstallerInfo(
        path=path,
        name=bundle_name,
        version=str(version) if version else None,
        size_bytes=size_bytes,
        has_createinstallmedia=has_cim,
    )


def compute_directory_size(path: str) -> int:
    total = 0
    for root, _, files in os.walk(path, followlinks=False):
        for name in files:
            file_path = os.path.join(root, name)
            try:
                total += os.path.getsize(file_path)
            except OSError:
                continue
    return total
