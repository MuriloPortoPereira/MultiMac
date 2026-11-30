import os
import subprocess
from pathlib import Path
from typing import Optional

from engine.config import get_temp_dir, normalize_apple_url
from engine.logger import log_info, log_warning, log_error

# Official Apple Software Update Catalogs (newest to oldest fallback)
APPLE_CATALOG_URLS = [
    (
        "https://swscan.apple.com/content/catalogs/others/"
        "index-27-26-15-14-13-12-10.16-10.15-10.14-10.13-10.12-10.11-10.10-10.9-"
        "mountainlion-lion-snowleopard-leopard.merged-1.sucatalog"
    ),
    (
        "https://swscan.apple.com/content/catalogs/others/"
        "index-26-15-14-13-12-10.16-10.15-10.14-10.13-10.12-10.11-10.10-10.9-"
        "mountainlion-lion-snowleopard-leopard.merged-1.sucatalog"
    ),
    (
        "https://swscan.apple.com/content/catalogs/others/"
        "index-15-14-13-12-10.16-10.15-10.14-10.13-10.12-10.11-10.10-10.9-"
        "mountainlion-lion-snowleopard-leopard.merged-1.sucatalog"
    ),
]

APPLE_CATALOG_URL = APPLE_CATALOG_URLS[0]

APPLE_IPSW_CATALOG_URL = (
    "https://mesu.apple.com/assets/macos/com_apple_macOSIPSW/com_apple_macOSIPSW.xml"
)


def _curl_fetch(url: str, dest_path: Path, timeout: int = 60) -> Path:
    safe_url = normalize_apple_url(url)
    dest_path = Path(dest_path).resolve()
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = dest_path.with_suffix(dest_path.suffix + f".tmp.{os.getpid()}")

    curl_cmd = [
        "/usr/bin/curl",
        "--fail",
        "--location",
        "--silent",
        "--show-error",
        "--compressed",
        "--connect-timeout", "20",
        "--max-time", str(timeout),
        "--retry", "3",
        "--retry-delay", "2",
        "--user-agent", "SoftwareUpdate/6 (Macintosh; macOS)",
        "--output", str(tmp_path),
        safe_url,
    ]

    try:
        result = subprocess.run(
            curl_cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        if result.returncode != 0:
            raise RuntimeError(
                f"Falha ao acessar servidor da Apple (HTTP/curl {result.returncode}): "
                f"{result.stderr.strip()}"
            )
        os.replace(tmp_path, dest_path)
        os.chmod(dest_path, 0o644)
        return dest_path
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


def fetch_apple_catalog(dest_path: Optional[str | Path] = None) -> str:
    """
    Downloads Apple's latest official software update catalog (sucatalog) over HTTPS.
    """
    target = Path(dest_path) if dest_path else (get_temp_dir() / "apple_sucatalog.plist")
    last_error = None

    for url in APPLE_CATALOG_URLS:
        try:
            log_info(f"[Catalog] Consultando catálogo oficial Apple: {url}")
            _curl_fetch(url, target, timeout=90)
            log_info(f"[Catalog] Catálogo oficial Apple salvo em: {target}")
            return str(target)
        except Exception as e:
            log_warning(f"[Catalog] Catálogo indisponível ({url}): {e}")
            last_error = e

    log_error(f"[Catalog] Falha ao baixar catálogo oficial da Apple: {last_error}")
    raise RuntimeError(
        f"Não foi possível conectar aos servidores oficiais da Apple (swscan.apple.com).\n"
        f"Verifique sua conexão com a internet.\nDetalhe: {last_error}"
    )


def fetch_apple_ipsw_catalog(dest_path: Optional[str | Path] = None) -> str:
    """
    Downloads Apple's official macOS IPSW restore catalog over HTTPS.
    """
    target = Path(dest_path) if dest_path else (get_temp_dir() / "apple_ipsw_catalog.xml")
    log_info(f"[Catalog] Consultando catálogo oficial IPSW Apple: {APPLE_IPSW_CATALOG_URL}")
    _curl_fetch(APPLE_IPSW_CATALOG_URL, target, timeout=45)
    return str(target)


def test_apple_connectivity() -> tuple[bool, str]:
    """
    Quick connectivity check against Apple's official Software Update catalog endpoint.
    """
    try:
        res = subprocess.run(
            [
                "/usr/bin/curl",
                "-sI",
                "--connect-timeout", "10",
                "--max-time", "15",
                "-o", "/dev/null",
                "-w", "%{http_code}",
                APPLE_CATALOG_URLS[0],
            ],
            capture_output=True,
            text=True,
        )
        code = res.stdout.strip()
        if code == "200":
            return True, f"Conexão OK com swscan.apple.com (HTTP {code})"
        return False, f"Resposta inesperada de swscan.apple.com (HTTP {code or res.stderr.strip()})"
    except Exception as e:
        return False, f"Erro de conexão com a Apple: {e}"
