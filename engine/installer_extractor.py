import os
import plistlib
import shutil
import subprocess
from pathlib import Path
from typing import Optional

from engine.config import get_download_dir, get_extension_subdir, get_temp_dir
from engine.logger import log_info, log_warning, log_error


class InstallerExtractor:
    def __init__(self, logger=log_info):
        self.log = logger

    def _default_app_output_dir(self, output_dir: Optional[str | Path] = None) -> Path:
        if output_dir:
            p = Path(os.path.expanduser(str(output_dir))).resolve()
            p.mkdir(parents=True, exist_ok=True)
            return p
        return get_extension_subdir(get_download_dir(), ".app")

    def extract(self, pkg_path: str | Path, output_dir: Optional[str | Path] = None) -> str:
        """
        Extract an Apple InstallAssistant.pkg (or legacy InstallOS.dmg) into
        ~/Desktop/MultiMac/Instaladores/APP/ (or the configured download_dir/APP/).
        Uses ~/Desktop/MultiMac/Temporarios/ for temporary workspace and cleans up afterward.
        """
        src = Path(os.path.expanduser(str(pkg_path))).resolve()
        if not src.exists():
            raise FileNotFoundError(f"Instalador não encontrado: {src}")

        ext = src.suffix.lower()
        if ext == ".dmg":
            return self.extract_dmg(src, output_dir=output_dir)
        if ext == ".pkg":
            return self.extract_pkg(src, output_dir=output_dir)
        if ext == ".app" and src.is_dir():
            return str(src)

        raise RuntimeError(f"Formato não suportado para extração automática: {src.name}")

    def extract_pkg(self, pkg_path: Path, output_dir: Optional[str | Path] = None) -> str:
        target_dir = self._default_app_output_dir(output_dir)
        work_root = get_temp_dir() / f"extract_{pkg_path.stem}_{os.getpid()}"
        work_dir = work_root / "expanded_pkg"
        extract_dir = work_root / "extracted_app"

        if work_root.exists():
            shutil.rmtree(work_root, ignore_errors=True)
        work_root.mkdir(parents=True, exist_ok=True)

        try:
            self.log(f"[Extractor] Expandindo pacote oficial: {pkg_path}")
            res = subprocess.run(
                ["/usr/sbin/pkgutil", "--expand-full", str(pkg_path), str(work_dir)],
                capture_output=True,
                text=True,
            )
            if res.returncode != 0:
                raise RuntimeError(
                    f"pkgutil falhou ao expandir {pkg_path.name}:\n{res.stderr.strip()}"
                )

            # With --expand-full, pkgutil already expands Payload into a directory containing Applications/Install macOS *.app
            installer_app = self._find_installer_app(work_dir)

            # Fallback: if Payload exists as a file, extract with tar
            if not installer_app:
                payload = None
                for root, _, files in os.walk(work_dir):
                    if "Payload" in files:
                        payload = Path(root) / "Payload"
                        break
                if payload:
                    extract_dir.mkdir(parents=True, exist_ok=True)
                    self.log(f"[Extractor] Extraindo Payload: {payload}")
                    subprocess.run(
                        ["/usr/bin/tar", "-xf", str(payload), "-C", str(extract_dir)],
                        check=True,
                    )
                    installer_app = self._find_installer_app(extract_dir)

            if not installer_app:
                raise RuntimeError(
                    f"Aplicativo 'Install macOS *.app' não encontrado dentro de {pkg_path.name}."
                )

            # Modern macOS InstallAssistant.pkg places SharedSupport.dmg outside Payload;
            # embed it into Contents/SharedSupport/SharedSupport.dmg so the .app is complete and bootable!
            shared_dmg = None
            for root, _, files in os.walk(work_dir):
                if "SharedSupport.dmg" in files:
                    candidate = Path(root) / "SharedSupport.dmg"
                    if not str(candidate).startswith(str(installer_app)):
                        shared_dmg = candidate
                        break
            if shared_dmg and shared_dmg.is_file():
                ss_dir = installer_app / "Contents" / "SharedSupport"
                ss_dir.mkdir(parents=True, exist_ok=True)
                dest_ss = ss_dir / "SharedSupport.dmg"
                if dest_ss.exists():
                    dest_ss.unlink()
                shutil.move(str(shared_dmg), str(dest_ss))
                self.log(f"[Extractor] SharedSupport.dmg integrado em: {dest_ss}")

            final_path = target_dir / installer_app.name
            if final_path.exists():
                shutil.rmtree(final_path)

            shutil.move(str(installer_app), str(final_path))
            self.log(f"[Extractor] Instalador .app pronto em: {final_path}")
            return str(final_path)

        finally:
            if work_root.exists():
                shutil.rmtree(work_root, ignore_errors=True)

    def extract_dmg(self, dmg_path: Path, output_dir: Optional[str | Path] = None) -> str:
        """
        Extract official Apple legacy DMG (e.g. Sierra InstallOS.dmg -> InstallOS.pkg -> Install macOS Sierra.app).
        """
        target_dir = self._default_app_output_dir(output_dir)
        mount_point = None
        work_root = get_temp_dir() / f"extract_dmg_{dmg_path.stem}_{os.getpid()}"
        work_dir = work_root / "expanded_pkg"

        try:
            self.log(f"[Extractor] Montando imagem oficial DMG: {dmg_path}")
            attach = subprocess.run(
                [
                    "/usr/bin/hdiutil",
                    "attach",
                    str(dmg_path),
                    "-readonly",
                    "-nobrowse",
                    "-plist",
                ],
                capture_output=True,
                check=True,
            )
            pl = plistlib.loads(attach.stdout)
            for ent in pl.get("system-entities", []):
                mp = ent.get("mount-point")
                if mp:
                    mount_point = mp
                    break

            if not mount_point:
                raise RuntimeError(f"Não foi possível montar {dmg_path.name}.")

            inner_pkg = None
            for entry in Path(mount_point).iterdir():
                if entry.suffix.lower() == ".pkg":
                    inner_pkg = entry
                    break

            if not inner_pkg:
                raise RuntimeError(f"Nenhum .pkg encontrado dentro de {dmg_path.name}.")

            work_root.mkdir(parents=True, exist_ok=True)
            self.log(f"[Extractor] Expandindo pacote interno: {inner_pkg.name}")
            subprocess.run(
                ["/usr/sbin/pkgutil", "--expand-full", str(inner_pkg), str(work_dir)],
                check=True,
            )

            installer_app = self._find_installer_app(work_dir)
            if not installer_app:
                raise RuntimeError(f"Aplicativo instalador não encontrado em {inner_pkg.name}.")

            # Locate InstallESD.dmg inside expanded package and embed it into Contents/SharedSupport/
            esd_dmg = None
            for root, _, files in os.walk(work_dir):
                if "InstallESD.dmg" in files:
                    esd_dmg = Path(root) / "InstallESD.dmg"
                    break

            if esd_dmg:
                shared_support = installer_app / "Contents" / "SharedSupport"
                shared_support.mkdir(parents=True, exist_ok=True)
                dest_esd = shared_support / "InstallESD.dmg"
                if not dest_esd.exists():
                    shutil.move(str(esd_dmg), str(dest_esd))

            # Fix Apple's known Sierra 10.12.6 CFBundleShortVersionString bug (12.6.06 -> 12.6.03)
            # required by Sierra's createinstallmedia binary
            if "sierra" in installer_app.name.lower() and "high" not in installer_app.name.lower():
                info_plist = installer_app / "Contents" / "Info.plist"
                if info_plist.is_file():
                    subprocess.run(
                        [
                            "/usr/bin/plutil",
                            "-replace",
                            "CFBundleShortVersionString",
                            "-string",
                            "12.6.03",
                            str(info_plist),
                        ],
                        capture_output=True,
                    )
                    self.log("[Extractor] Corrigido CFBundleShortVersionString do Sierra para 12.6.03.")

            final_path = target_dir / installer_app.name
            if final_path.exists():
                shutil.rmtree(final_path)

            shutil.move(str(installer_app), str(final_path))
            self.log(f"[Extractor] Instalador legado pronto em: {final_path}")
            return str(final_path)

        finally:
            if mount_point:
                subprocess.run(
                    ["/usr/bin/hdiutil", "detach", "-force", mount_point],
                    capture_output=True,
                )
            if work_root.exists():
                shutil.rmtree(work_root, ignore_errors=True)

    def assemble_legacy_esd(
        self,
        bundle_dir: Path,
        output_dir: Optional[str | Path] = None,
    ) -> str:
        """
        Assemble a genuine macOS 10.13-10.15 Install macOS *.app from Apple's official
        downloaded ESD bundle components (InstallAssistantAuto.pkg + InstallESDDmg.pkg + BaseSystem.dmg...).
        """
        target_dir = self._default_app_output_dir(output_dir)
        auto_pkg = bundle_dir / "InstallAssistantAuto.pkg"
        if not auto_pkg.is_file():
            raise RuntimeError("InstallAssistantAuto.pkg não encontrado no pacote baixado.")

        app_path_str = self.extract_pkg(auto_pkg, output_dir=target_dir)
        app_path = Path(app_path_str)
        shared_support = app_path / "Contents" / "SharedSupport"
        shared_support.mkdir(parents=True, exist_ok=True)

        # Copy Apple's official SharedSupport components
        mapping = {
            "InstallESDDmg.pkg": "InstallESD.dmg",
            "BaseSystem.dmg": "BaseSystem.dmg",
            "BaseSystem.chunklist": "BaseSystem.chunklist",
            "AppleDiagnostics.dmg": "AppleDiagnostics.dmg",
            "AppleDiagnostics.chunklist": "AppleDiagnostics.chunklist",
            "InstallInfo.plist": "InstallInfo.plist",
        }
        for src_name, dst_name in mapping.items():
            src_file = bundle_dir / src_name
            if src_file.is_file():
                dst_file = shared_support / dst_name
                if dst_file.exists():
                    dst_file.unlink()
                shutil.move(str(src_file), str(dst_file))

        # Clean up temporary ESD download folder once .app is cleanly assembled
        shutil.rmtree(bundle_dir, ignore_errors=True)
        self.log(f"[Extractor] Instalador legado montado com sucesso em: {app_path}")
        return str(app_path)

    @staticmethod
    def _find_installer_app(root_dir: Path) -> Optional[Path]:
        for root, dirs, _ in os.walk(root_dir):
            for d in dirs:
                low = d.lower()
                if (low.startswith("install macos") or low.startswith("install os x")) and low.endswith(".app"):
                    return Path(root) / d
        return None
