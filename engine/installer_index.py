import concurrent.futures
import datetime
import json
import os
import plistlib
import re
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple

from engine.apple_catalog import fetch_apple_catalog, fetch_apple_ipsw_catalog
from engine.config import (
    CATALOG_CACHE_FILE,
    get_temp_dir,
    load_config,
    normalize_apple_url,
    save_config,
)
from engine.logger import log_info, log_warning, log_error

# Icon lookup by macOS major version
ICON_MAP = {
    "10.12": "sierra.png",
    "10.13": "highsierra.png",
    "10.14": "mojave.png",
    "10.15": "catalina.png",
    "11": "bigsur.png",
    "12": "monterey.png",
    "13": "ventura.png",
    "14": "sonoma.png",
    "15": "sequoia.png",
    "26": "tahoe.png",
    "27": "tahoe.png",
}

CANONICAL_NAME_BY_MAJOR = {
    "10.12": "Sierra",
    "10.13": "High Sierra",
    "10.14": "Mojave",
    "10.15": "Catalina",
    "11": "Big Sur",
    "12": "Monterey",
    "13": "Ventura",
    "14": "Sonoma",
    "15": "Sequoia",
    "26": "Tahoe",
    "27": "Golden Gate",
}

# Official Apple direct legacy installer (not in modern sucatalog, hosted on updates.cdn-apple.com)
OFFICIAL_APPLE_LEGACY_DIRECT: List[Dict[str, Any]] = [
    {
        "identifier": "10.12.6-16G29-direct-dmg",
        "product_id": "061-39476",
        "name": "Sierra",
        "display_name": "macOS Sierra",
        "version": "10.12.6",
        "build": "16G29",
        "url": "https://updates.cdn-apple.com/2019/cert/061-39476-20191023-48f365f4-0015-4c41-9f44-39d3d2aca067/InstallOS.dmg",
        "size": 5007882126,
        "digest": None,
        "file_ext": ".dmg",
        "filename": "macOS_Sierra_10.12.6_InstallOS.dmg",
        "kind": "dmg",
        "arch_support": "Intel (x86_64)",
        "source": "Apple Official CDN (updates.cdn-apple.com)",
        "icon": "assets/icons/sierra.png",
    },
]


def _major_key(version: str) -> str:
    parts = (version or "").split(".")
    if len(parts) >= 2 and parts[0] == "10":
        return f"10.{parts[1]}"
    return parts[0] if parts else ""


def _version_tuple(version: str) -> Tuple[int, ...]:
    nums = []
    for p in re.findall(r"\d+", version or ""):
        nums.append(int(p))
    return tuple(nums) if nums else (0,)


def _arch_support_for_version(version: str, kind: str = "pkg") -> str:
    if kind == "ipsw":
        return "Apple Silicon (arm64)"
    vt = _version_tuple(version)
    major = vt[0] if vt else 0
    if major <= 10:
        return "Intel (x86_64)"
    if major >= 27:
        return "Apple Silicon (arm64)"
    return "Intel + Apple Silicon"


def _canonical_name(title: str, version: str) -> str:
    mk = _major_key(version)
    if mk in CANONICAL_NAME_BY_MAJOR:
        return CANONICAL_NAME_BY_MAJOR[mk]
    cleaned = (title or "macOS").replace("Install macOS", "").replace("macOS", "").strip()
    return cleaned or "macOS"


def _icon_for_version(version: str, name: str) -> Optional[str]:
    mk = _major_key(version)
    icon_file = ICON_MAP.get(mk)
    if icon_file:
        return f"assets/icons/{icon_file}"
    low = (name or "").lower().replace(" ", "")
    for v in ICON_MAP.values():
        if v.replace(".png", "") in low:
            return f"assets/icons/{v}"
    return "assets/icons/tahoe.png"


def _fetch_dist_text(url: str) -> str:
    safe_url = normalize_apple_url(url)
    res = subprocess.run(
        [
            "/usr/bin/curl",
            "--fail",
            "--location",
            "--silent",
            "--show-error",
            "--compressed",
            "--connect-timeout", "15",
            "--max-time", "25",
            "--user-agent", "SoftwareUpdate/6 (Macintosh; macOS)",
            safe_url,
        ],
        capture_output=True,
        text=True,
    )
    if res.returncode != 0:
        raise RuntimeError(f"curl {res.returncode}: {res.stderr.strip()}")
    return res.stdout


def parse_dist_xml(xml_text: str) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    """
    Parse Apple .dist XML (including <auxinfo><dict> and localized SU_TITLE strings).
    """
    title = None
    version = None
    build = None

    try:
        root = ET.fromstring(xml_text)

        t_el = root.find(".//title")
        if t_el is not None and t_el.text:
            title = t_el.text.strip()

        aux = root.find(".//auxinfo/dict")
        if aux is not None:
            elems = list(aux)
            kv: Dict[str, str] = {}
            for i in range(0, len(elems) - 1, 2):
                if elems[i].tag == "key" and elems[i].text:
                    kv[elems[i].text.strip()] = (elems[i + 1].text or "").strip()
            version = kv.get("VERSION") or version
            build = kv.get("BUILD") or build

        if not version:
            v_el = root.find(".//version")
            if v_el is not None and v_el.text:
                version = v_el.text.strip()
        if not build:
            b_el = root.find(".//build")
            if b_el is not None and b_el.text:
                build = b_el.text.strip()
    except Exception:
        pass

    if not title or title == "SU_TITLE":
        m = re.search(r'"SU_TITLE"\s*=\s*"([^"]+)"', xml_text)
        if m:
            title = m.group(1).strip()

    if not version:
        m = re.search(r"<key>VERSION</key>\s*<string>([^<]+)</string>", xml_text)
        if m:
            version = m.group(1).strip()

    if not build:
        m = re.search(r"<key>BUILD</key>\s*<string>([^<]+)</string>", xml_text)
        if m:
            build = m.group(1).strip()

    return title, version, build


def _inspect_product(pid: str, product: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    pkgs = product.get("Packages", [])
    ia_pkg = None
    esd_pkg = None

    for pkg in pkgs:
        url = pkg.get("URL", "")
        if url.endswith("InstallAssistant.pkg"):
            ia_pkg = pkg
            break
        if url.endswith("InstallESDDmg.pkg"):
            esd_pkg = pkg

    if not ia_pkg and not (
        esd_pkg and product.get("ExtendedMetaInfo", {}).get("InstallAssistantPackageIdentifiers")
    ):
        return None

    dist_map = product.get("Distributions") or {}
    dist_url = dist_map.get("English") or dist_map.get("en") or product.get("ServerMetadataURL")

    title = None
    version = None
    build = None
    if dist_url:
        try:
            xml_text = _fetch_dist_text(dist_url)
            title, version, build = parse_dist_xml(xml_text)
        except Exception as e:
            log_warning(f"[Catalog] Metadados .dist indisponíveis para {pid}: {e}")

    # Skip beta installers unless no stable exists
    if title and "beta" in title.lower():
        return None

    version = version or "Unknown"
    build = build or "Unknown"
    canonical = _canonical_name(title or "", version)
    display_name = title or f"macOS {canonical}"
    icon_path = _icon_for_version(version, canonical)
    post_date = product.get("PostDate")
    post_date_str = post_date.isoformat() if hasattr(post_date, "isoformat") else str(post_date or "")

    safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", f"macOS_{canonical}_{version}_{build}").strip("_")

    if ia_pkg:
        pkg_url = normalize_apple_url(ia_pkg["URL"])
        return {
            "identifier": f"{version}-{build}-{pid}",
            "product_id": pid,
            "name": canonical,
            "display_name": display_name,
            "version": version,
            "build": build,
            "url": pkg_url,
            "size": int(ia_pkg.get("Size") or 0),
            "digest": None,  # Apple sucatalog Digest is pre-signing; use IntegrityDataURL (CNKL SHA-256)
            "integrity_url": normalize_apple_url(ia_pkg["IntegrityDataURL"])
            if ia_pkg.get("IntegrityDataURL")
            else None,
            "file_ext": ".pkg",
            "filename": f"{safe_name}_InstallAssistant.pkg",
            "kind": "pkg",
            "arch_support": _arch_support_for_version(version, "pkg"),
            "source": "Apple Official Software Update (swcdn.apple.com)",
            "post_date": post_date_str,
            "icon": icon_path,
        }

    # Legacy 10.13-10.15 multi-package ESD installer (exclusively official swcdn.apple.com)
    required_names = {
        "InstallAssistantAuto.pkg",
        "InstallESDDmg.pkg",
        "BaseSystem.dmg",
        "BaseSystem.chunklist",
        "AppleDiagnostics.dmg",
        "AppleDiagnostics.chunklist",
        "InstallInfo.plist",
    }
    component_pkgs = []
    total_size = 0
    for pkg in pkgs:
        u = pkg.get("URL", "")
        fname = u.rsplit("/", 1)[-1]
        if fname in required_names:
            component_pkgs.append({
                "filename": fname,
                "url": normalize_apple_url(u),
                "size": int(pkg.get("Size") or 0),
                "digest": None,
                "integrity_url": normalize_apple_url(pkg["IntegrityDataURL"])
                if pkg.get("IntegrityDataURL")
                else None,
            })
            total_size += int(pkg.get("Size") or 0)

    if not any(c["filename"] == "InstallESDDmg.pkg" for c in component_pkgs):
        return None

    return {
        "identifier": f"{version}-{build}-{pid}",
        "product_id": pid,
        "name": canonical,
        "display_name": display_name,
        "version": version,
        "build": build,
        "url": normalize_apple_url(esd_pkg["URL"]),
        "size": total_size,
        "digest": esd_pkg.get("Digest"),
        "packages": component_pkgs,
        "file_ext": ".app",
        "filename": f"Install macOS {canonical}.app",
        "kind": "legacy_esd",
        "arch_support": _arch_support_for_version(version, "legacy_esd"),
        "source": "Apple Official Software Update (swcdn.apple.com)",
        "post_date": post_date_str,
        "icon": icon_path,
    }


def _natural_build_key(build: str):
    parts = re.split(r"(\d+)", build or "")
    return tuple((0, int(p)) if p.isdigit() else (1, p.lower()) for p in parts if p)


def _fetch_latest_ipsw_entries(workdir: Path) -> List[Dict[str, Any]]:
    entries: List[Dict[str, Any]] = []
    try:
        ipsw_xml = fetch_apple_ipsw_catalog(workdir / "apple_ipsw_catalog.xml")
        with open(ipsw_xml, "rb") as f:
            pl = plistlib.load(f)

        seen_urls = set()
        for ver_val in pl.get("MobileDeviceSoftwareVersionsByVersion", {}).values():
            devs = ver_val.get("MobileDeviceSoftwareVersions", {})
            for dev_name, builds in devs.items():
                if not (dev_name.startswith("VirtualMac") or dev_name.startswith("Mac")):
                    continue
                for build_id, info in builds.items():
                    restore = info.get("Restore") or {}
                    fw_url = restore.get("FirmwareURL")
                    ver = restore.get("ProductVersion")
                    bld = restore.get("BuildVersion") or build_id
                    sha1 = restore.get("FirmwareSHA1")
                    if not fw_url or not ver or fw_url in seen_urls:
                        continue
                    safe_url = normalize_apple_url(fw_url)
                    seen_urls.add(fw_url)
                    fname = safe_url.rsplit("/", 1)[-1]
                    canonical = _canonical_name("macOS", ver)
                    # Resolve IPSW size via quick HEAD request
                    ipsw_size = 0
                    try:
                        hr = subprocess.run(
                            ["/usr/bin/curl", "-sI", "-L", "--max-time", "8", safe_url],
                            capture_output=True,
                            text=True,
                        )
                        for ln in hr.stdout.splitlines():
                            if ln.lower().startswith("content-length:"):
                                val = ln.split(":", 1)[1].strip()
                                if val.isdigit():
                                    ipsw_size = int(val)
                    except Exception:
                        pass
                    entries.append({
                        "identifier": f"ipsw-{ver}-{bld}",
                        "product_id": f"IPSW-{bld}",
                        "name": f"{canonical} (IPSW)",
                        "display_name": f"macOS {canonical} Restore IPSW",
                        "version": ver,
                        "build": bld,
                        "url": safe_url,
                        "size": ipsw_size,
                        "digest": sha1,
                        "file_ext": ".ipsw",
                        "filename": fname,
                        "kind": "ipsw",
                        "arch_support": "Apple Silicon (arm64)",
                        "source": "Apple Official IPSW (mesu.apple.com / updates.cdn-apple.com)",
                        "post_date": "",
                        "icon": _icon_for_version(ver, canonical),
                    })
                    break
                if entries:
                    break
            if entries:
                break
    except Exception as e:
        log_warning(f"[Catalog] Não foi possível ler catálogo IPSW (não crítico): {e}")
    return entries


def build_installers(
    workdir: Optional[str | Path] = None,
    latest_per_major: bool = True,
) -> List[Dict[str, Any]]:
    """
    Fetch and parse Apple's live official catalogs, returning only verified Apple HTTPS installers.
    Caches results in ~/Desktop/MultiMac/Configuracoes/catalog_cache.json.
    """
    wdir = Path(workdir) if workdir else get_temp_dir()
    wdir.mkdir(parents=True, exist_ok=True)

    catalog_path = wdir / "apple_sucatalog.plist"
    fetch_apple_catalog(catalog_path)

    with open(catalog_path, "rb") as f:
        catalog = plistlib.load(f)

    products = catalog.get("Products", {})
    candidates = []
    for pid, prod in products.items():
        pkgs = prod.get("Packages", [])
        if any(p.get("URL", "").endswith("InstallAssistant.pkg") for p in pkgs) or (
            any(p.get("URL", "").endswith("InstallESDDmg.pkg") for p in pkgs)
            and prod.get("ExtendedMetaInfo", {}).get("InstallAssistantPackageIdentifiers")
        ):
            candidates.append((pid, prod))

    installers: List[Dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        futs = [pool.submit(_inspect_product, pid, prod) for pid, prod in candidates]
        for fut in concurrent.futures.as_completed(futs):
            try:
                item = fut.result()
                if item:
                    installers.append(item)
            except Exception as e:
                log_warning(f"[Catalog] Erro ao processar produto: {e}")

    # Deduplicate by (version, build, kind) preferring largest/newest
    dedup: Dict[Tuple[str, str, str], Dict[str, Any]] = {}
    for item in installers:
        key = (item["version"], item["build"], item["kind"])
        prev = dedup.get(key)
        if prev is None or item.get("size", 0) > prev.get("size", 0):
            dedup[key] = item
    installers = list(dedup.values())

    # Sort newest version first; for same version prefer larger universal build then natural build order
    installers.sort(
        key=lambda x: (
            _version_tuple(x.get("version", "")),
            x.get("size", 0),
            _natural_build_key(x.get("build", "")),
        ),
        reverse=True,
    )

    if latest_per_major:
        # Keep the newest official build for each major macOS release
        seen_majors = set()
        filtered = []
        for item in installers:
            mk = _major_key(item.get("version", ""))
            if mk not in seen_majors:
                seen_majors.add(mk)
                filtered.append(item)
        installers = filtered

    # Append official Apple direct Sierra 10.12.6 DMG
    installers.extend(OFFICIAL_APPLE_LEGACY_DIRECT)

    # Append latest official Apple Silicon IPSW
    installers.extend(_fetch_latest_ipsw_entries(wdir))

    # Persist cache
    try:
        CATALOG_CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        cache_payload = {
            "updated_at": datetime.datetime.now().isoformat(timespec="seconds"),
            "installers": installers,
        }
        tmp_cache = CATALOG_CACHE_FILE.with_suffix(".json.tmp")
        with open(tmp_cache, "w", encoding="utf-8") as f:
            json.dump(cache_payload, f, indent=2, ensure_ascii=False)
        os.replace(tmp_cache, CATALOG_CACHE_FILE)
        os.chmod(CATALOG_CACHE_FILE, 0o644)

        cfg = load_config()
        cfg["last_catalog_refresh"] = cache_payload["updated_at"]
        save_config(cfg)
    except Exception as e:
        log_warning(f"[Catalog] Falha ao salvar cache do catálogo: {e}")

    log_info(f"[Catalog] {len(installers)} instaladores oficiais da Apple carregados.")
    return installers


def load_cached_installers() -> Tuple[List[Dict[str, Any]], Optional[str]]:
    """
    Load cached Apple catalog if available.
    """
    if CATALOG_CACHE_FILE.is_file():
        try:
            with open(CATALOG_CACHE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            items = data.get("installers") or []
            updated_at = data.get("updated_at")
            if items:
                return items, updated_at
        except Exception as e:
            log_warning(f"[Catalog] Cache inválido, será recarregado: {e}")
    return [], None


def get_official_installers(force_refresh: bool = False) -> Tuple[List[Dict[str, Any]], Optional[str]]:
    """
    Return official Apple installers from live catalog (or cache if not forced).
    """
    if not force_refresh:
        cached, updated_at = load_cached_installers()
        if cached:
            return cached, updated_at

    items = build_installers()
    _, updated_at = load_cached_installers()
    return items, updated_at
