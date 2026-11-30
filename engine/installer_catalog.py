"""
Official Apple macOS Installer Catalog accessor.

All non-Apple URLs (such as archive.org torrents) and stale 403/404 hardcoded
links from the original MultiMac 2.2 have been removed. Installers are resolved
dynamically from Apple's official Software Update and CDN servers.
"""

from engine.installer_index import (
    OFFICIAL_APPLE_LEGACY_DIRECT,
    build_installers,
    get_official_installers,
    load_cached_installers,
)


def get_installer_catalog(force_refresh: bool = False):
    items, _ = get_official_installers(force_refresh=force_refresh)
    return items


# Backward-compatible export (populated from cache or official Apple legacy entry)
_cached_items, _ = load_cached_installers()
INSTALLER_CATALOG = _cached_items if _cached_items else list(OFFICIAL_APPLE_LEGACY_DIRECT)
