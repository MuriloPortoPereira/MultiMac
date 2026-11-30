import json
import os
import platform
import pwd
import shutil
import subprocess
from pathlib import Path
from typing import Dict, Any, List, Optional
from urllib.parse import urlparse

# ---------------------------------------------------------
# Canonical Desktop Workspace Layout
# ---------------------------------------------------------

def _resolve_real_home() -> Path:
    """
    Resolve the real interactive user's home directory even if
    launched via sudo or an AppleScript wrapper.
    """
    sudo_user = os.environ.get("SUDO_USER")
    if sudo_user and sudo_user != "root":
        try:
            return Path(pwd.getpwnam(sudo_user).pw_dir)
        except KeyError:
            pass
    try:
        real_uid = os.getuid()
        pw = pwd.getpwuid(real_uid)
        if pw.pw_dir and not pw.pw_dir.startswith("/var/root"):
            return Path(pw.pw_dir)
    except Exception:
        pass
    return Path.home()


REAL_HOME: Path = _resolve_real_home()
BASE_DIR: Path = REAL_HOME / "Desktop" / "MultiMac"
DEFAULT_INSTALLERS_DIR: Path = BASE_DIR / "Instaladores"
TOOLS_DIR: Path = BASE_DIR / "Ferramentas"
TEMP_DIR: Path = BASE_DIR / "Temporarios"
CONFIG_DIR: Path = BASE_DIR / "Configuracoes"
LOGS_DIR: Path = BASE_DIR / "Logs"
CONFIG_FILE: Path = CONFIG_DIR / "config.json"
CATALOG_CACHE_FILE: Path = CONFIG_DIR / "catalog_cache.json"
LOG_FILE: Path = LOGS_DIR / "multimac.log"

EXTENSION_SUBDIRS: Dict[str, str] = {
    ".app": "APP",
    ".pkg": "PKG",
    ".dmg": "DMG",
    ".iso": "ISO",
    ".ipsw": "IPSW",
}

OFFICIAL_APPLE_DOMAINS = (
    "swcdn.apple.com",
    "swscan.apple.com",
    "swdist.apple.com",
    "updates.cdn-apple.com",
    "updates-http.cdn-apple.com",
    "mesu.apple.com",
    "osrecovery.apple.com",
    "apple.com",
    "cdn-apple.com",
)


def is_official_apple_url(url: str) -> bool:
    """
    Strictly validate that a download URL points exclusively to an official Apple server
    over HTTPS (or HTTP only when Apple's own catalog provides http://swcdn.apple.com,
    which we upgrade to HTTPS).
    """
    if not url or not isinstance(url, str):
        return False
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("https", "http"):
        return False
    host = (parsed.hostname or "").lower()
    if not host:
        return False
    return any(host == d or host.endswith("." + d) for d in OFFICIAL_APPLE_DOMAINS)


def normalize_apple_url(url: str) -> str:
    """
    Upgrade plain http:// official Apple CDN links to https:// and reject non-Apple URLs.
    """
    if not is_official_apple_url(url):
        raise ValueError(
            f"URL bloqueada por segurança (não pertence a servidores oficiais da Apple): {url}"
        )
    url = url.strip()
    if url.startswith("http://"):
        url = "https://" + url[len("http://"):]
    return url


def ensure_installer_subdirs(base_installers_dir: str | Path) -> Path:
    """
    Ensure base_installers_dir and its extension-based subdirectories
    (APP, PKG, DMG, ISO, IPSW) exist with safe user permissions (0755).
    """
    base = Path(os.path.expanduser(str(base_installers_dir))).resolve()
    try:
        base.mkdir(parents=True, exist_ok=True)
        for sub in EXTENSION_SUBDIRS.values():
            (base / sub).mkdir(parents=True, exist_ok=True)
    except PermissionError as e:
        raise PermissionError(
            f"Sem permissão para criar pastas em '{base}'.\n"
            f"Verifique em Ajustes do Sistema > Privacidade e Segurança > Arquivos e Pastas "
            f"se o MultiMac tem permissão de acesso à Mesa (Desktop).\nDetalhe: {e}"
        ) from e
    return base


def ensure_workspace_structure(download_dir: Optional[str] = None) -> Dict[str, Path]:
    """
    Create the complete ~/Desktop/MultiMac folder hierarchy with safe permissions.
    Never uses chmod 777.
    """
    dirs = [
        BASE_DIR,
        DEFAULT_INSTALLERS_DIR,
        TOOLS_DIR,
        TEMP_DIR,
        CONFIG_DIR,
        LOGS_DIR,
    ]
    try:
        for d in dirs:
            d.mkdir(parents=True, exist_ok=True)
        ensure_installer_subdirs(DEFAULT_INSTALLERS_DIR)
        if download_dir:
            ensure_installer_subdirs(download_dir)
    except PermissionError as e:
        raise PermissionError(
            f"Acesso bloqueado pelo macOS (TCC) ao criar a estrutura em '{BASE_DIR}'.\n"
            f"Autorize o MultiMac em: Ajustes do Sistema > Privacidade e Segurança > "
            f"Arquivos e Pastas > Mesa (Desktop).\nDetalhe: {e}"
        ) from e

    return {
        "base": BASE_DIR,
        "installers": DEFAULT_INSTALLERS_DIR,
        "tools": TOOLS_DIR,
        "temp": TEMP_DIR,
        "config": CONFIG_DIR,
        "logs": LOGS_DIR,
    }


def verify_directory_writable(directory: str | Path) -> None:
    """
    Verify read/write permission by creating and removing a small probe file.
    Raises PermissionError with clear macOS TCC guidance if blocked.
    """
    path = Path(os.path.expanduser(str(directory))).resolve()
    path.mkdir(parents=True, exist_ok=True)
    probe = path / f".multimac_write_test_{os.getpid()}"
    try:
        with open(probe, "w", encoding="utf-8") as f:
            f.write("ok")
        probe.unlink()
    except PermissionError as e:
        raise PermissionError(
            f"Sem permissão de escrita em '{path}' ({e}).\n\n"
            f"No macOS, abra:\n"
            f"Ajustes do Sistema > Privacidade e Segurança > Arquivos e Pastas\n"
            f"e habilite o acesso à pasta Mesa (Desktop) para o MultiMac."
        ) from e
    except OSError as e:
        raise PermissionError(
            f"Erro ao gravar em '{path}': {e}.\n"
            f"Verifique permissões da pasta, proprietário e restrições de privacidade (TCC) do macOS."
        ) from e


def get_extension_subdir(base_download_dir: str | Path, filename_or_ext: str) -> Path:
    """
    Automatically route a file to APP/, PKG/, DMG/, ISO/, or IPSW/ based on its extension.
    """
    base = Path(os.path.expanduser(str(base_download_dir))).resolve()
    ext = filename_or_ext.lower()
    if not ext.startswith("."):
        ext = os.path.splitext(ext)[1].lower()
    sub = EXTENSION_SUBDIRS.get(ext)
    target = base / sub if sub else base
    target.mkdir(parents=True, exist_ok=True)
    return target


def default_config() -> Dict[str, Any]:
    return {
        "download_dir": str(DEFAULT_INSTALLERS_DIR),
        "iso_output_dir": str(DEFAULT_INSTALLERS_DIR / "ISO"),
        "temp_dir": str(TEMP_DIR),
        "verify_integrity": True,
        "auto_extract_pkg": True,
        "extra_installer_dirs": [str(DEFAULT_INSTALLERS_DIR)],
        "last_catalog_refresh": None,
    }


def load_config() -> Dict[str, Any]:
    """
    Load persistent configuration from ~/Desktop/MultiMac/Configuracoes/config.json.
    Creates default config if not found.
    """
    cfg = default_config()
    try:
        ensure_workspace_structure()
    except Exception:
        pass

    if CONFIG_FILE.is_file():
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                saved = json.load(f)
            if isinstance(saved, dict):
                cfg.update(saved)
        except Exception:
            pass
    else:
        try:
            save_config(cfg)
        except Exception:
            pass

    # Normalize paths
    dl_dir = os.path.expanduser(cfg.get("download_dir") or str(DEFAULT_INSTALLERS_DIR))
    cfg["download_dir"] = str(Path(dl_dir).resolve())

    iso_dir = os.path.expanduser(
        cfg.get("iso_output_dir") or str(Path(cfg["download_dir"]) / "ISO")
    )
    cfg["iso_output_dir"] = str(Path(iso_dir).resolve())

    temp_dir = os.path.expanduser(cfg.get("temp_dir") or str(TEMP_DIR))
    cfg["temp_dir"] = str(Path(temp_dir).resolve())

    return cfg


def save_config(cfg: Dict[str, Any]) -> Dict[str, Any]:
    """
    Persist configuration atomically to ~/Desktop/MultiMac/Configuracoes/config.json.
    """
    ensure_workspace_structure(cfg.get("download_dir"))
    merged = default_config()
    merged.update(cfg)

    tmp_path = CONFIG_FILE.with_suffix(".json.tmp")
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(merged, f, indent=2, ensure_ascii=False)
    os.replace(tmp_path, CONFIG_FILE)
    os.chmod(CONFIG_FILE, 0o644)
    return merged


def get_download_dir() -> Path:
    cfg = load_config()
    return ensure_installer_subdirs(cfg["download_dir"])


def set_download_dir(new_dir: str | Path) -> Path:
    """
    Validate, prepare, and permanently save a new download directory.
    Also updates default ISO output dir if it was tracking the old download dir.
    """
    resolved = ensure_installer_subdirs(new_dir)
    verify_directory_writable(resolved)

    cfg = load_config()
    old_dl = Path(cfg["download_dir"]).resolve()
    old_iso = Path(cfg["iso_output_dir"]).resolve()

    cfg["download_dir"] = str(resolved)
    if old_iso == old_dl / "ISO":
        cfg["iso_output_dir"] = str(resolved / "ISO")

    extras: List[str] = list(cfg.get("extra_installer_dirs") or [])
    for p in (str(DEFAULT_INSTALLERS_DIR), str(resolved)):
        if p not in extras:
            extras.append(p)
    cfg["extra_installer_dirs"] = extras

    save_config(cfg)
    return resolved


def get_iso_output_dir() -> Path:
    cfg = load_config()
    p = Path(cfg["iso_output_dir"])
    p.mkdir(parents=True, exist_ok=True)
    return p


def get_temp_dir() -> Path:
    cfg = load_config()
    p = Path(cfg["temp_dir"])
    p.mkdir(parents=True, exist_ok=True)
    return p


def get_free_space_bytes(path: str | Path) -> int:
    target = Path(os.path.expanduser(str(path)))
    while not target.exists() and target.parent != target:
        target = target.parent
    usage = shutil.disk_usage(target)
    return usage.free


def get_system_info() -> Dict[str, str]:
    """
    Detect macOS version, build, and CPU architecture (Apple Silicon vs Intel),
    including Rosetta 2 translation detection.
    """
    machine = platform.machine().lower()
    is_rosetta = False
    try:
        out = subprocess.check_output(
            ["sysctl", "-n", "sysctl.proc_translated"],
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        is_rosetta = (out == "1")
    except Exception:
        is_rosetta = False

    if machine == "arm64" or is_rosetta:
        arch = "arm64"
        arch_label = "Apple Silicon (arm64)" + (" [Rosetta 2]" if is_rosetta else "")
    else:
        arch = "x86_64"
        arch_label = "Intel (x86_64)"

    macos_ver = platform.mac_ver()[0] or "Unknown"
    macos_build = ""
    try:
        macos_ver = subprocess.check_output(["sw_vers", "-productVersion"], text=True).strip()
        macos_build = subprocess.check_output(["sw_vers", "-buildVersion"], text=True).strip()
    except Exception:
        pass

    return {
        "arch": arch,
        "arch_label": arch_label,
        "is_rosetta": "yes" if is_rosetta else "no",
        "macos_version": macos_ver,
        "macos_build": macos_build,
    }
