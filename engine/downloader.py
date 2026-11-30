import hashlib
import os
import shutil
import struct
import subprocess
import threading
import time
from pathlib import Path
from typing import Callable, Dict, Any, Optional, Tuple

from engine.config import (
    get_download_dir,
    get_extension_subdir,
    get_free_space_bytes,
    get_temp_dir,
    normalize_apple_url,
    verify_directory_writable,
)
from engine.logger import log_info, log_warning, log_error


class DownloadCancelledError(RuntimeError):
    """Raised when the user cancels an active download (preserving .part for resume)."""


def format_bytes(num_bytes: int) -> str:
    if num_bytes is None or num_bytes <= 0:
        return "0 B"
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if num_bytes < 1024 or unit == "TB":
            return f"{num_bytes:.2f} {unit}" if unit in ("GB", "TB") else f"{num_bytes:.1f} {unit}"
        num_bytes /= 1024.0
    return f"{num_bytes:.2f} TB"


def probe_remote_file(url: str) -> Dict[str, Any]:
    """
    Query Apple server with HTTP HEAD to confirm reachability, size, and Range resume support.
    """
    safe_url = normalize_apple_url(url)
    res = subprocess.run(
        [
            "/usr/bin/curl",
            "--silent",
            "--show-error",
            "--head",
            "--location",
            "--connect-timeout", "15",
            "--max-time", "25",
            "--user-agent", "SoftwareUpdate/6 (Macintosh; macOS)",
            safe_url,
        ],
        capture_output=True,
        text=True,
    )
    if res.returncode != 0:
        raise RuntimeError(
            f"Não foi possível consultar o arquivo no servidor da Apple: {res.stderr.strip()}"
        )

    headers_blocks = [b for b in res.stdout.strip().split("\r\n\r\n") if b.strip()]
    last_block = headers_blocks[-1] if headers_blocks else res.stdout
    lines = [ln.strip() for ln in last_block.splitlines() if ln.strip()]

    status_code = 0
    if lines and lines[0].startswith("HTTP/"):
        parts = lines[0].split()
        if len(parts) >= 2 and parts[1].isdigit():
            status_code = int(parts[1])

    headers: Dict[str, str] = {}
    for ln in lines[1:]:
        if ":" in ln:
            k, v = ln.split(":", 1)
            headers[k.strip().lower()] = v.strip()

    content_length = int(headers["content-length"]) if headers.get("content-length", "").isdigit() else 0
    accept_ranges = "bytes" in headers.get("accept-ranges", "").lower()

    if status_code >= 400 or status_code == 0:
        raise RuntimeError(
            f"O servidor da Apple retornou HTTP {status_code} para:\n{safe_url}"
        )

    return {
        "status_code": status_code,
        "content_length": content_length,
        "accept_ranges": accept_ranges,
        "content_type": headers.get("content-type", ""),
        "etag": headers.get("etag", ""),
    }


def compute_sha1(
    file_path: Path,
    on_progress: Optional[Callable[[int], None]] = None,
    cancel_event: Optional[threading.Event] = None,
) -> str:
    h = hashlib.sha1()
    total = file_path.stat().st_size or 1
    read_so_far = 0
    chunk_size = 4 * 1024 * 1024  # 4 MB
    with open(file_path, "rb") as f:
        while True:
            if cancel_event and cancel_event.is_set():
                raise DownloadCancelledError("Verificação cancelada pelo usuário.")
            chunk = f.read(chunk_size)
            if not chunk:
                break
            h.update(chunk)
            read_so_far += len(chunk)
            if on_progress:
                on_progress(min(100, int(read_so_far * 100 / total)))
    return h.hexdigest().lower()


def verify_apple_chunklist(
    file_path: Path,
    integrity_url: str,
    on_progress: Optional[Callable[[int], None]] = None,
    cancel_event: Optional[threading.Event] = None,
) -> Tuple[bool, str]:
    """
    Verify file integrity against Apple's official IntegrityDataV1 (CNKL) SHA-256 chunklist.
    """
    safe_url = normalize_apple_url(integrity_url)
    res = subprocess.run(
        [
            "/usr/bin/curl",
            "--fail",
            "--location",
            "--silent",
            "--show-error",
            "--connect-timeout", "15",
            "--max-time", "30",
            "--user-agent", "SoftwareUpdate/6 (Macintosh; macOS)",
            safe_url,
        ],
        capture_output=True,
    )
    if res.returncode != 0:
        return False, f"Falha ao baixar chunklist oficial da Apple: {res.stderr.decode('utf-8', 'ignore').strip()}"

    cl_data = res.stdout
    if len(cl_data) < 36 or cl_data[:4] != b"CNKL":
        return False, "Formato de chunklist Apple (CNKL) inválido."

    magic, hdr_sz, file_ver, chunk_method, sig_method, pad, chunk_count, chunk_offset, sig_offset = struct.unpack(
        "<4sIBBBBQQQ", cl_data[:36]
    )
    total_size = file_path.stat().st_size or 1
    verified_bytes = 0

    with open(file_path, "rb") as f:
        for i in range(chunk_count):
            if cancel_event and cancel_event.is_set():
                raise DownloadCancelledError("Verificação cancelada pelo usuário.")
            entry_off = chunk_offset + i * 36
            if entry_off + 36 > len(cl_data):
                return False, "Chunklist Apple truncado."
            chunk_size, expected_sha256 = struct.unpack("<I32s", cl_data[entry_off:entry_off + 36])
            h = hashlib.sha256()
            remaining = chunk_size
            while remaining > 0:
                buf = f.read(min(remaining, 4 * 1024 * 1024))
                if not buf:
                    return False, f"Arquivo truncado durante verificação do bloco {i}."
                h.update(buf)
                remaining -= len(buf)
                verified_bytes += len(buf)
            if h.digest() != expected_sha256:
                return False, f"Falha de integridade SHA-256 no bloco {i + 1}/{chunk_count} (chunklist Apple)."
            if on_progress:
                on_progress(min(100, int(verified_bytes * 100 / total_size)))

    if verified_bytes != file_path.stat().st_size:
        return (
            False,
            f"Tamanho verificado ({verified_bytes}) difere do arquivo ({file_path.stat().st_size}).",
        )
    return True, f"Chunklist SHA-256 Apple verificado ({chunk_count} blocos)."


def verify_file_integrity(
    file_path: str | Path,
    expected_size: Optional[int] = None,
    expected_sha1: Optional[str] = None,
    integrity_url: Optional[str] = None,
    check_signature: bool = True,
    on_progress: Optional[Callable[[int], None]] = None,
    cancel_event: Optional[threading.Event] = None,
) -> Tuple[bool, str]:
    """
    Verify integrity of a downloaded Apple installer file:
      1. File exists and is non-empty
      2. Magic bytes sanity check (rejects HTML error pages or BitTorrent files)
      3. Exact byte size check (when expected_size > 0)
      4. Apple official CNKL SHA-256 chunklist check (when integrity_url provided)
      5. Whole-file SHA-1 digest match (for IPSW FirmwareSHA1)
      6. Apple cryptographic signature check for .pkg via `pkgutil --check-signature`
    """
    path = Path(file_path)
    if not path.is_file():
        return False, f"Arquivo não encontrado: {path}"

    actual_size = path.stat().st_size
    if actual_size == 0:
        return False, "Arquivo vazio (0 bytes)."

    # 1. Magic bytes check
    with open(path, "rb") as f:
        head = f.read(64)

    clean_name = path.stem if path.suffix.lower() == ".part" else path.name
    ext = Path(clean_name).suffix.lower() or path.suffix.lower()

    if head.startswith(b"d8:announce") or b":announce" in head:
        return False, "Arquivo inválido: detectado arquivo BitTorrent em vez de instalador Apple."

    # Arquivos plist/xml oficiais legitimamente começam com <?xml ou <!DOCTYPE plist
    if ext in (".plist", ".xml"):
        if head.lstrip().lower().startswith((b"<!doctype html", b"<html")):
            return False, "Arquivo inválido: resposta HTML inesperada em vez de arquivo plist."
    else:
        if head.lstrip().lower().startswith((b"<!doctype", b"<html", b"<?xml")):
            return False, "Arquivo inválido: resposta HTML/XML inesperada em vez de instalador binário."
    if ext == ".pkg" and not head.startswith(b"xar!"):
        return False, "Arquivo .pkg inválido ou corrompido (cabeçalho XAR ausente)."
    if ext == ".ipsw" and not head.startswith(b"PK\x03\x04"):
        return False, "Arquivo .ipsw inválido ou corrompido (cabeçalho ZIP ausente)."
    if ext == ".dmg":
        if actual_size >= 512:
            with open(path, "rb") as f:
                f.seek(-512, os.SEEK_END)
                trailer = f.read(4)
            if trailer != b"koly":
                log_warning(f"[Verify] DMG {path.name} sem trailer koly (verificando tamanho/assinatura).")

    # 2. Exact size check
    if expected_size and expected_size > 0 and actual_size != expected_size:
        return (
            False,
            f"Tamanho divergente: esperado {format_bytes(expected_size)} ({expected_size} bytes), "
            f"obtido {format_bytes(actual_size)} ({actual_size} bytes).",
        )

    # 3. Apple official CNKL SHA-256 chunklist verification
    if integrity_url:
        log_info(f"[Verify] Verificando chunklist SHA-256 Apple de {path.name}...")
        ok_cl, msg_cl = verify_apple_chunklist(
            path, integrity_url, on_progress=on_progress, cancel_event=cancel_event
        )
        if not ok_cl:
            return False, msg_cl
        log_info(f"[Verify] {msg_cl}")

    # 4. Whole-file SHA-1 digest check (e.g. IPSW FirmwareSHA1)
    elif expected_sha1:
        log_info(f"[Verify] Calculando SHA-1 de {path.name}...")
        actual_sha1 = compute_sha1(path, on_progress=on_progress, cancel_event=cancel_event)
        if actual_sha1 != expected_sha1.lower():
            return (
                False,
                f"SHA-1 inválido!\nEsperado: {expected_sha1.lower()}\nObtido:   {actual_sha1}",
            )
        log_info(f"[Verify] SHA-1 confirmado para {path.name}: {actual_sha1}")

    # 5. Apple pkg signature check
    if check_signature and ext == ".pkg":
        sig = subprocess.run(
            ["/usr/sbin/pkgutil", "--check-signature", str(path)],
            capture_output=True,
            text=True,
        )
        out = (sig.stdout or "") + "\n" + (sig.stderr or "")
        if sig.returncode != 0 and "Apple" not in out:
            return False, f"Assinatura Apple inválida para {path.name}:\n{out.strip()}"
        log_info(f"[Verify] Assinatura Apple verificada para {path.name}")

    return True, "Integridade verificada com sucesso."


def check_disk_space(target_dir: Path, required_bytes: int, safety_margin_bytes: int = 2 * 1024**3) -> None:
    """
    Ensure sufficient free disk space before starting a download.
    """
    free = get_free_space_bytes(target_dir)
    needed = max(0, required_bytes) + safety_margin_bytes
    if free < needed:
        raise RuntimeError(
            f"Espaço em disco insuficiente em '{target_dir}'.\n"
            f"Necessário: {format_bytes(needed)} (incluindo margem de segurança de 2 GB)\n"
            f"Disponível: {format_bytes(free)}"
        )


def resolve_destination_path(
    filename: str,
    download_dir: Optional[str | Path] = None,
) -> Path:
    """
    Compute the final organized path inside <download_dir>/<EXT_SUBDIR>/<filename>.
    """
    base = Path(download_dir) if download_dir else get_download_dir()
    sub = get_extension_subdir(base, filename)
    return sub / filename


def get_part_path(filename: str) -> Path:
    """
    Deterministic partial download path in ~/Desktop/MultiMac/Temporarios/ for resume support.
    """
    temp_dir = get_temp_dir()
    return temp_dir / f"{filename}.part"


def download_installer(
    url: str,
    dest: Optional[str | Path] = None,
    *,
    filename: Optional[str] = None,
    download_dir: Optional[str | Path] = None,
    expected_size: int = 0,
    expected_sha1: Optional[str] = None,
    integrity_url: Optional[str] = None,
    part_path_override: Optional[str | Path] = None,
    verify: bool = True,
    on_progress: Optional[Callable[[int, str], None]] = None,
    cancel_event: Optional[threading.Event] = None,
) -> str:
    """
    Robust, resumable, integrity-verified downloader exclusively for official Apple URLs.

    Features:
      - Enforces official Apple HTTPS domains only
      - Organizes files automatically by extension (APP, PKG, DMG, ISO, IPSW)
      - Pre-flight write permission check with clear macOS TCC error messages
      - Pre-flight free disk space check
      - Duplicate avoidance (verifies and reuses existing valid local file)
      - Resumable downloads via /usr/bin/curl --continue-at - in ~/Desktop/MultiMac/Temporarios/
      - Live progress reporting (percentage, MB, speed)
      - Integrity verification (magic bytes, exact size, SHA-1, Apple pkgutil signature)
      - Atomic move into final Desktop folder with safe 0644 permissions (never 777)
    """
    safe_url = normalize_apple_url(url)

    if dest is not None:
        dest_path = Path(os.path.expanduser(str(dest))).resolve()
        # Automatically route into extension subfolder if dest is a directory
        if dest_path.is_dir():
            fname = filename or safe_url.rsplit("/", 1)[-1]
            dest_path = resolve_destination_path(fname, dest_path)
        else:
            fname = dest_path.name
    else:
        fname = filename or safe_url.rsplit("/", 1)[-1]
        dest_path = resolve_destination_path(fname, download_dir)

    dest_dir = dest_path.parent
    temp_dir = get_temp_dir()

    # 1. Pre-flight write permission checks (detects TCC Desktop blocks immediately)
    verify_directory_writable(dest_dir)
    verify_directory_writable(temp_dir)

    # 2. Probe remote file (gets real size if unknown + validates URL before downloading)
    remote_info = probe_remote_file(safe_url)
    total_size = expected_size if expected_size > 0 else remote_info.get("content_length", 0)
    if remote_info.get("content_length", 0) > 0:
        total_size = remote_info["content_length"]

    # 3. Duplicate avoidance: check if final file already exists & is valid
    if dest_path.is_file():
        log_info(f"[Download] Arquivo local já existe: {dest_path}. Verificando integridade...")
        if on_progress:
            on_progress(5, "Verificando arquivo local existente...")
        ok, reason = verify_file_integrity(
            dest_path,
            expected_size=total_size,
            expected_sha1=expected_sha1,
            integrity_url=integrity_url,
            check_signature=verify,
            cancel_event=cancel_event,
        )
        if ok:
            log_info(f"[Download] Arquivo local válido reutilizado (download duplicado evitado): {dest_path}")
            if on_progress:
                on_progress(100, "Arquivo local verificado (reutilizado)")
            return str(dest_path)
        else:
            log_warning(f"[Download] Arquivo local inválido/incompleto ({reason}). Será baixado novamente.")
            try:
                dest_path.unlink()
            except OSError as e:
                raise PermissionError(
                    f"Não foi possível substituir o arquivo corrompido '{dest_path}': {e}"
                ) from e

    if dest:
        part_path = dest_path.with_name(f"{dest_path.name}.part")
    else:
        part_path = (
        Path(os.path.expanduser(str(part_path_override))).resolve()
        if part_path_override
        else get_part_path(dest_path.name)
    )
    part_path.parent.mkdir(parents=True, exist_ok=True)

    # If stale .part is larger than expected total_size, reset it
    existing_part_size = part_path.stat().st_size if part_path.is_file() else 0
    if total_size > 0 and existing_part_size > total_size:
        log_warning(f"[Download] Arquivo parcial excede o tamanho esperado; reiniciando: {part_path}")
        part_path.unlink()
        existing_part_size = 0

    # 4. Pre-flight disk space check (remaining bytes to download + 2 GB safety margin)
    remaining_bytes = max(0, total_size - existing_part_size) if total_size > 0 else 0
    check_disk_space(temp_dir, remaining_bytes)
    if temp_dir.stat().st_dev != dest_dir.stat().st_dev:
        check_disk_space(dest_dir, total_size)

    if existing_part_size > 0 and remote_info.get("accept_ranges", True):
        log_info(
            f"[Download] Retomando download de {dest_path.name} a partir de "
            f"{format_bytes(existing_part_size)} / {format_bytes(total_size)}"
        )
        if on_progress:
            pct = int(existing_part_size * 100 / total_size) if total_size else 0
            on_progress(pct, f"Retomando de {format_bytes(existing_part_size)}...")
    else:
        if part_path.exists() and not remote_info.get("accept_ranges", True):
            part_path.unlink()
            existing_part_size = 0
        log_info(f"[Download] Iniciando download oficial Apple: {safe_url} -> {dest_path}")
        if on_progress:
            on_progress(0, "Conectando ao servidor da Apple...")

    # 5. Execute Apple's native /usr/bin/curl with resume & retries
    curl_cmd = [
        "/usr/bin/curl",
        "--fail",
        "--location",
        "--silent",
        "--show-error",
        "--retry", "5",
        "--retry-delay", "3",
        "--connect-timeout", "30",
        "--continue-at", "-",
        "--user-agent", "SoftwareUpdate/6 (Macintosh; macOS)",
        "--output", str(part_path),
        safe_url,
    ]

    proc = subprocess.Popen(
        curl_cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    last_size = existing_part_size
    last_time = time.monotonic()

    try:
        while proc.poll() is None:
            if cancel_event and cancel_event.is_set():
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                log_warning(f"[Download] Download cancelado pelo usuário. Parcial preservado para retomada: {part_path}")
                raise DownloadCancelledError(
                    "Download pausado/cancelado. O progresso parcial foi salvo em Temporarios para retomada."
                )

            if part_path.is_file():
                now = time.monotonic()
                cur_size = part_path.stat().st_size
                dt = max(0.05, now - last_time)
                if dt >= 0.4:
                    speed = max(0.0, (cur_size - last_size) / dt)
                    last_size = cur_size
                    last_time = now
                    if total_size > 0:
                        pct = min(99, int(cur_size * 100 / total_size))
                        status = (
                            f"{format_bytes(cur_size)} / {format_bytes(total_size)} "
                            f"({format_bytes(int(speed))}/s)"
                        )
                    else:
                        pct = 50
                        status = f"{format_bytes(cur_size)} ({format_bytes(int(speed))}/s)"
                    if on_progress:
                        on_progress(pct, status)

            time.sleep(0.25)

        _, stderr_out = proc.communicate()
        if proc.returncode != 0:
            err_msg = (stderr_out or "").strip()
            log_error(f"[Download] curl falhou (código {proc.returncode}) para {safe_url}: {err_msg}")
            raise RuntimeError(
                f"Falha no download (curl código {proc.returncode}).\n"
                f"O arquivo parcial foi mantido em '{part_path}' para retomada.\n"
                f"Detalhe: {err_msg}"
            )

        # 6. Verify downloaded file integrity BEFORE moving to final destination
        if verify:
            if on_progress:
                on_progress(99, "Verificando integridade (SHA-256/assinatura Apple)...")
            ok, reason = verify_file_integrity(
                part_path,
                expected_size=total_size,
                expected_sha1=expected_sha1,
                integrity_url=integrity_url,
                check_signature=True,
                on_progress=(
                    (lambda vp: on_progress(99, f"Verificando integridade ({vp}%)..."))
                    if on_progress
                    else None
                ),
                cancel_event=cancel_event,
            )
            if not ok:
                log_error(f"[Download] Falha na verificação de integridade de {part_path}: {reason}")
                try:
                    part_path.unlink()
                except OSError:
                    pass
                raise RuntimeError(f"Verificação de integridade falhou:\n{reason}")

        # 7. Move atomically into organized destination folder with safe 0644 permissions
        os.chmod(part_path, 0o644)
        try:
            os.replace(part_path, dest_path)
        except OSError:
            shutil.move(str(part_path), str(dest_path))
            os.chmod(dest_path, 0o644)

        log_info(f"[Download] Concluído e verificado: {dest_path}")
        if on_progress:
            on_progress(100, "Download verificado com sucesso")
        return str(dest_path)

    except DownloadCancelledError:
        raise
    except Exception:
        raise


def download_legacy_esd_bundle(
    entry: Dict[str, Any],
    download_dir: Optional[str | Path] = None,
    on_progress: Optional[Callable[[int, str], None]] = None,
    cancel_event: Optional[threading.Event] = None,
) -> Path:
    """
    Download all official Apple components for legacy macOS 10.13-10.15 installers
    (High Sierra, Mojave, Catalina) into ~/Desktop/MultiMac/Temporarios/<product_id>/
    with full resume and integrity verification.
    """
    packages = entry.get("packages") or []
    if not packages:
        raise RuntimeError("Entrada legada sem lista de pacotes oficiais da Apple.")

    pid = entry.get("product_id") or entry.get("identifier") or "legacy"
    bundle_dir = get_temp_dir() / f"esd_{pid}"
    bundle_dir.mkdir(parents=True, exist_ok=True)
    verify_directory_writable(bundle_dir)

    total_all = sum(int(p.get("size") or 0) for p in packages)
    check_disk_space(bundle_dir, total_all)

    downloaded_prev = 0
    for idx, pkg in enumerate(packages, start=1):
        fname = pkg["filename"]
        pkg_size = int(pkg.get("size") or 0)
        dest_file = bundle_dir / fname

        def _sub_progress(pct: int, msg: str, base=downloaded_prev, sz=pkg_size, i=idx, n=len(packages), fn=fname):
            if on_progress and total_all > 0:
                overall = min(99, int((base + (sz * pct / 100.0)) * 100 / total_all))
                on_progress(overall, f"[{i}/{n}] {fn}: {msg}")

        download_installer(
            pkg["url"],
            dest=dest_file,
            expected_size=pkg_size,
            expected_sha1=pkg.get("digest"),
            integrity_url=pkg.get("integrity_url"),
            part_path_override=bundle_dir / f"{fname}.part",
            verify=True,
            on_progress=_sub_progress,
            cancel_event=cancel_event,
        )
        downloaded_prev += pkg_size

    return bundle_dir
