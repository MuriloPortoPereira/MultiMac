import os
import shutil
import subprocess
import threading
from pathlib import Path
from typing import Dict, Any, Optional

import wx

from engine.config import (
    LOG_FILE,
    get_download_dir,
    get_extension_subdir,
    get_free_space_bytes,
    get_system_info,
    load_config,
    set_download_dir,
)
from engine.downloader import (
    DownloadCancelledError,
    download_installer,
    download_legacy_esd_bundle,
    format_bytes,
    get_part_path,
    resolve_destination_path,
    verify_file_integrity,
)
from engine.installer_extractor import InstallerExtractor
from engine.installer_index import get_official_installers
from engine.installer_scanner import scan_all_installers, scan_local_artifacts
from engine.logger import log_error, log_info, log_warning
from engine.utils import resource_path
from theme import DARK_BG, DARK_PANEL, DARK_SUBTEXT, DARK_TEXT, apply_dark


class DownloadInstallersPanel(wx.Panel):
    def __init__(self, parent, on_back, on_refresh_installers):
        super().__init__(parent)
        self.on_back = on_back
        self.on_refresh_installers = on_refresh_installers
        self.extractor = InstallerExtractor(logger=log_info)

        self.rows: Dict[str, Dict[str, Any]] = {}
        self.active_cancels: Dict[str, threading.Event] = {}
        self._catalog_loading = False

        main_sizer = wx.BoxSizer(wx.VERTICAL)

        # Title
        title = wx.StaticText(self, label="Download macOS Installers (Fontes Oficiais Apple)")
        title.SetFont(wx.Font(18, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD))
        main_sizer.Add(title, 0, wx.LEFT | wx.TOP | wx.RIGHT, 12)

        # System & Space info bar
        self.sys_info_label = wx.StaticText(self, label="")
        self.sys_info_label.SetForegroundColour(DARK_SUBTEXT)
        main_sizer.Add(self.sys_info_label, 0, wx.LEFT | wx.RIGHT | wx.TOP, 6)

        # Download directory selector bar (persisted permanently)
        dir_bar = wx.BoxSizer(wx.HORIZONTAL)
        dir_lbl = wx.StaticText(self, label="Pasta de Download:")
        dir_lbl.SetForegroundColour(DARK_TEXT)
        dir_bar.Add(dir_lbl, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)

        self.dir_display = wx.TextCtrl(self, value=str(get_download_dir()), style=wx.TE_READONLY)
        dir_bar.Add(self.dir_display, 1, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)

        self.btn_choose_dir = wx.Button(self, label="Alterar Pasta...")
        self.btn_choose_dir.Bind(wx.EVT_BUTTON, self._on_choose_download_dir)
        dir_bar.Add(self.btn_choose_dir, 0, wx.RIGHT, 6)

        self.btn_open_dir = wx.Button(self, label="Abrir Pasta")
        self.btn_open_dir.Bind(wx.EVT_BUTTON, self._on_open_download_dir)
        dir_bar.Add(self.btn_open_dir, 0, wx.RIGHT, 6)

        main_sizer.Add(dir_bar, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, 10)

        # Action toolbar
        toolbar = wx.BoxSizer(wx.HORIZONTAL)
        self.refresh_btn = wx.Button(self, label="Atualizar Catálogo Apple")
        self.refresh_btn.Bind(wx.EVT_BUTTON, lambda evt: self.load_installers(force_refresh=True))
        toolbar.Add(self.refresh_btn, 0, wx.RIGHT, 8)

        self.btn_import_local = wx.Button(self, label="Usar Instalador Local...")
        self.btn_import_local.Bind(wx.EVT_BUTTON, self._on_import_local_installer)
        toolbar.Add(self.btn_import_local, 0, wx.RIGHT, 8)

        self.catalog_status = wx.StaticText(self, label="")
        self.catalog_status.SetForegroundColour(DARK_SUBTEXT)
        toolbar.Add(self.catalog_status, 1, wx.ALIGN_CENTER_VERTICAL | wx.LEFT, 6)

        main_sizer.Add(toolbar, 0, wx.EXPAND | wx.ALL, 10)

        # Scroll area
        self.scroller = wx.ScrolledWindow(self, style=wx.VSCROLL)
        self.scroller.SetScrollRate(5, 10)
        self.list_sizer = wx.BoxSizer(wx.VERTICAL)
        self.scroller.SetSizer(self.list_sizer)
        main_sizer.Add(self.scroller, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 10)

        # Bottom navigation
        bottom_bar = wx.BoxSizer(wx.HORIZONTAL)
        back_btn = wx.Button(self, label="Back")
        back_btn.Bind(wx.EVT_BUTTON, lambda evt: self.on_back())
        bottom_bar.Add(back_btn, 0, wx.ALL, 10)

        self.btn_open_logs = wx.Button(self, label="Ver Logs")
        self.btn_open_logs.Bind(wx.EVT_BUTTON, self._on_open_logs)
        bottom_bar.Add(self.btn_open_logs, 0, wx.ALL, 10)

        main_sizer.Add(bottom_bar, 0, wx.ALIGN_LEFT)

        self.SetSizer(main_sizer)

        apply_dark(self)
        self.SetBackgroundColour(DARK_BG)
        self._update_system_info_bar()

        # Load official Apple catalog (cached first, then live if empty)
        self.load_installers(force_refresh=False)

    # ---------------------------------------------------------
    # System info & Folder management
    # ---------------------------------------------------------
    def _update_system_info_bar(self):
        sys_info = get_system_info()
        dl_dir = get_download_dir()
        self.dir_display.SetValue(str(dl_dir))
        try:
            free = format_bytes(get_free_space_bytes(dl_dir))
        except Exception:
            free = "Desconhecido"
        self.sys_info_label.SetLabel(
            f"Mac: {sys_info['arch_label']} • macOS {sys_info['macos_version']} • "
            f"Espaço livre: {free} • Organização automática: APP / PKG / DMG / ISO / IPSW"
        )

    def _on_choose_download_dir(self, event):
        current = str(get_download_dir())
        dlg = wx.DirDialog(
            self,
            message="Selecione o diretório padrão de download dos instaladores macOS",
            defaultPath=current,
            style=wx.DD_DEFAULT_STYLE | wx.DD_DIR_MUST_EXIST,
        )
        try:
            if dlg.ShowModal() == wx.ID_OK:
                chosen = dlg.GetPath()
                try:
                    saved_path = set_download_dir(chosen)
                    log_info(f"[Config] Diretório de download alterado para: {saved_path}")
                    self._update_system_info_bar()
                    self._refresh_local_statuses()
                    if self.on_refresh_installers:
                        self.on_refresh_installers()
                    wx.MessageBox(
                        f"Diretório padrão salvo permanentemente:\n{saved_path}\n\n"
                        f"Subpastas organizadas por extensão (APP, PKG, DMG, ISO, IPSW) prontas.",
                        "Diretório Atualizado",
                        wx.OK | wx.ICON_INFORMATION,
                    )
                except Exception as e:
                    log_error(f"[Config] Falha ao alterar diretório de download: {e}")
                    wx.MessageBox(
                        f"Não foi possível usar a pasta selecionada:\n\n{e}",
                        "Erro de Permissão",
                        wx.OK | wx.ICON_ERROR,
                    )
        finally:
            dlg.Destroy()

    def _on_open_download_dir(self, event):
        dl_dir = str(get_download_dir())
        if os.path.isdir(dl_dir):
            subprocess.Popen(["/usr/bin/open", dl_dir])

    def _on_open_logs(self, event):
        if LOG_FILE.exists():
            subprocess.Popen(["/usr/bin/open", "-R", str(LOG_FILE)])
        else:
            subprocess.Popen(["/usr/bin/open", str(LOG_FILE.parent)])

    def _on_import_local_installer(self, event):
        """
        Allow selecting a previously downloaded installer (.pkg, .dmg, .iso, .ipsw, or .app)
        and organizing/extracting it into the MultiMac Desktop structure.
        """
        wildcard = (
            "Instaladores macOS (*.pkg;*.dmg;*.iso;*.ipsw)|*.pkg;*.dmg;*.iso;*.ipsw|"
            "Todos os arquivos (*.*)|*.*"
        )
        dlg = wx.FileDialog(
            self,
            message="Selecione um instalador macOS já baixado (.pkg, .dmg, .iso, .ipsw)",
            defaultDir=str(get_download_dir()),
            wildcard=wildcard,
            style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST,
        )
        try:
            if dlg.ShowModal() != wx.ID_OK:
                return
            src = Path(dlg.GetPath()).resolve()
        finally:
            dlg.Destroy()

        dl_dir = get_download_dir()
        target_sub = get_extension_subdir(dl_dir, src.name)
        dest = (target_sub / src.name).resolve()

        try:
            ok, reason = verify_file_integrity(src, check_signature=(src.suffix.lower() == ".pkg"))
            if not ok:
                wx.MessageBox(
                    f"O arquivo selecionado não passou na verificação de integridade:\n\n{reason}",
                    "Arquivo Inválido",
                    wx.OK | wx.ICON_WARNING,
                )
                return

            if src != dest:
                if dest.exists():
                    log_info(f"[Local] Instalador já existe em {dest}; reutilizando.")
                else:
                    shutil.copy2(src, dest)
                    os.chmod(dest, 0o644)
                    log_info(f"[Local] Instalador organizado em: {dest}")

            if dest.suffix.lower() in (".pkg", ".dmg"):
                ans = wx.MessageBox(
                    f"Instalador verificado e salvo em:\n{dest}\n\n"
                    f"Deseja extrair o aplicativo 'Install macOS *.app' para {dl_dir / 'APP'} agora?",
                    "Instalador Local Pronto",
                    wx.YES_NO | wx.ICON_QUESTION,
                )
                if ans == wx.YES:
                    self._extract_local_file_async(dest)
            else:
                wx.MessageBox(
                    f"Instalador local verificado e organizado em:\n{dest}",
                    "Instalador Local Adicionado",
                    wx.OK | wx.ICON_INFORMATION,
                )

            self._refresh_local_statuses()
            if self.on_refresh_installers:
                self.on_refresh_installers()
        except Exception as e:
            log_error(f"[Local] Falha ao importar instalador local: {e}")
            wx.MessageBox(f"Erro ao importar instalador local:\n{e}", "Erro", wx.OK | wx.ICON_ERROR)

    def _extract_local_file_async(self, src_path: Path):
        self.catalog_status.SetLabel(f"Extraindo {src_path.name}...")

        def worker():
            try:
                app_path = self.extractor.extract(src_path)
                wx.CallAfter(self.catalog_status.SetLabel, f"Extraído: {os.path.basename(app_path)}")
                wx.CallAfter(self._refresh_local_statuses)
                if self.on_refresh_installers:
                    wx.CallAfter(self.on_refresh_installers)
                wx.CallAfter(
                    wx.MessageBox,
                    f"Instalador extraído com sucesso para:\n{app_path}",
                    "Extração Concluída",
                    wx.OK | wx.ICON_INFORMATION,
                )
            except Exception as e:
                log_error(f"[Extractor] Erro na extração local de {src_path}: {e}")
                wx.CallAfter(self.catalog_status.SetLabel, "Erro na extração")
                wx.CallAfter(
                    wx.MessageBox,
                    f"Falha ao extrair instalador:\n{e}\n\nConsulte o log em:\n{LOG_FILE}",
                    "Erro na Extração",
                    wx.OK | wx.ICON_ERROR,
                )

        threading.Thread(target=worker, daemon=True).start()

    # ---------------------------------------------------------
    # Load official Apple installer list (async)
    # ---------------------------------------------------------
    def load_installers(self, force_refresh: bool = False):
        if self._catalog_loading:
            return
        self._catalog_loading = True
        self.refresh_btn.Disable()
        self.catalog_status.SetLabel(
            "Consultando servidores oficiais da Apple..." if force_refresh else "Carregando catálogo oficial Apple..."
        )

        def worker():
            try:
                installers, updated_at = get_official_installers(force_refresh=force_refresh)
                wx.CallAfter(self._populate_installers, installers, updated_at)
            except Exception as e:
                log_error(f"[Catalog] Falha ao carregar catálogo Apple: {e}")
                wx.CallAfter(self._on_catalog_error, str(e))

        threading.Thread(target=worker, daemon=True).start()

    def _on_catalog_error(self, message: str):
        self._catalog_loading = False
        self.refresh_btn.Enable()
        self.catalog_status.SetLabel("Falha ao consultar servidores Apple")
        wx.MessageBox(
            f"Não foi possível atualizar o catálogo oficial da Apple:\n\n{message}\n\n"
            f"Log registrado em:\n{LOG_FILE}",
            "Erro de Catálogo",
            wx.OK | wx.ICON_ERROR,
        )

    def _populate_installers(self, installers, updated_at: Optional[str]):
        self._catalog_loading = False
        self.refresh_btn.Enable()
        self._update_system_info_bar()

        self.list_sizer.Clear(True)
        self.rows.clear()

        for entry in installers:
            self._add_row(entry)

        ts_label = f"Catálogo Apple atualizado em {updated_at}" if updated_at else "Catálogo Apple Oficial"
        self.catalog_status.SetLabel(f"{ts_label} ({len(installers)} itens)")

        self._refresh_local_statuses()
        self.Layout()
        self.scroller.Layout()
        self.scroller.FitInside()

    # ---------------------------------------------------------
    # Detect existing local downloads / partial files / extracted apps
    # ---------------------------------------------------------
    def _find_local_state(self, entry: Dict[str, Any]) -> Dict[str, Any]:
        dl_dir = get_download_dir()
        filename = entry.get("filename") or f"{entry['name']}{entry.get('file_ext', '.pkg')}"
        dest_file = resolve_destination_path(filename, dl_dir)
        part_file = get_part_path(filename)

        # Check if extracted .app already exists locally
        extracted_app = None
        target_low = entry.get("name", "").lower().replace(" (ipsw)", "").strip()
        for inst in scan_all_installers():
            inst_low = inst.name.lower()
            if target_low == "sierra":
                match = "sierra" in inst_low and "high" not in inst_low
            else:
                match = target_low and (target_low in inst_low)
            if match and entry.get("kind") != "ipsw":
                extracted_app = inst.path
                break

        if extracted_app:
            return {
                "state": "app_ready",
                "app_path": extracted_app,
                "file_path": str(dest_file) if dest_file.is_file() else None,
            }

        if dest_file.is_file() and dest_file.stat().st_size > 0:
            return {"state": "file_ready", "file_path": str(dest_file), "app_path": None}

        if part_file.is_file() and part_file.stat().st_size > 0:
            return {
                "state": "partial",
                "part_path": str(part_file),
                "part_size": part_file.stat().st_size,
                "file_path": str(dest_file),
                "app_path": None,
            }

        if entry.get("kind") == "legacy_esd":
            from engine.config import get_temp_dir
            pid = entry.get("product_id") or entry.get("identifier") or "legacy"
            esd_dir = get_temp_dir() / f"esd_{pid}"
            if esd_dir.is_dir():
                total_part = sum(
                    f.stat().st_size for f in esd_dir.iterdir() if f.is_file()
                )
                if total_part > 0:
                    return {
                        "state": "partial",
                        "part_path": str(esd_dir),
                        "part_size": total_part,
                        "file_path": str(dest_file),
                        "app_path": None,
                    }

        return {"state": "remote", "file_path": str(dest_file), "app_path": None}

    def _refresh_local_statuses(self):
        for identifier, row in self.rows.items():
            if identifier in self.active_cancels:
                continue
            entry = row["entry"]
            local = self._find_local_state(entry)
            row["local"] = local

            if local["state"] == "app_ready":
                row["status"].SetLabel("Pronto (.app local)")
                row["status"].SetForegroundColour(wx.Colour(80, 200, 120))
                row["progress"].SetValue(100)
                row["button"].SetLabel("Reverificar")
            elif local["state"] == "file_ready":
                ext = entry.get("file_ext", "").upper().lstrip(".")
                if entry.get("kind") == "ipsw":
                    row["status"].SetLabel(f"Local ({ext} pronto)")
                    row["button"].SetLabel("Verificar")
                else:
                    row["status"].SetLabel(f"Baixado ({ext} local)")
                    row["button"].SetLabel("Extrair .app")
                row["status"].SetForegroundColour(wx.Colour(80, 200, 120))
                row["progress"].SetValue(100)
            elif local["state"] == "partial":
                row["status"].SetLabel(f"Parcial ({format_bytes(local['part_size'])})")
                row["status"].SetForegroundColour(wx.Colour(255, 190, 60))
                total = entry.get("size") or 0
                pct = min(99, int(local["part_size"] * 100 / total)) if total > 0 else 10
                row["progress"].SetValue(pct)
                row["button"].SetLabel("Retomar")
            else:
                row["status"].SetLabel("Disponível (Apple)")
                row["status"].SetForegroundColour(DARK_SUBTEXT)
                row["progress"].SetValue(0)
                row["button"].SetLabel("Download")

            row["panel"].Layout()

    # ---------------------------------------------------------
    # Add a row for each installer
    # ---------------------------------------------------------
    def _add_row(self, entry: Dict[str, Any]):
        identifier = entry["identifier"]

        row_panel = wx.Panel(self.scroller)
        apply_dark(row_panel)
        row_panel.SetBackgroundColour(DARK_PANEL)

        row_sizer = wx.BoxSizer(wx.HORIZONTAL)

        name = entry.get("display_name") or entry.get("name", "macOS")
        version = entry.get("version", "Unknown")
        build = entry.get("build", "Unknown")
        size = entry.get("size") or 0
        arch = entry.get("arch_support", "Intel + Apple Silicon")
        kind_tag = (entry.get("file_ext") or ".pkg").upper().lstrip(".")
        size_str = f" • {format_bytes(size)}" if size > 0 else ""

        # ICON
        icon_path = entry.get("icon")
        bmp = None
        if icon_path:
            abs_path = resource_path(icon_path)
            if os.path.exists(abs_path):
                try:
                    img = wx.Image(abs_path, wx.BITMAP_TYPE_PNG)
                    if img.IsOk():
                        img = img.Scale(42, 42, wx.IMAGE_QUALITY_HIGH)
                        bmp = wx.Bitmap(img)
                except Exception:
                    bmp = None

        if bmp:
            icon = wx.StaticBitmap(row_panel, -1, bmp, size=(42, 42))
            row_sizer.Add(icon, 0, wx.ALIGN_CENTER_VERTICAL | wx.ALL, 6)
        else:
            row_sizer.Add((42, 42), 0, wx.ALL, 6)

        # LABEL (two-line clean summary)
        text_col = wx.BoxSizer(wx.VERTICAL)
        main_lbl = wx.StaticText(row_panel, label=f"{name}  ({version})  Build {build}{size_str}")
        main_lbl.SetFont(wx.Font(11, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD))
        main_lbl.SetForegroundColour(DARK_TEXT)
        text_col.Add(main_lbl, 0, wx.BOTTOM, 2)

        sub_lbl = wx.StaticText(row_panel, label=f"Formato: {kind_tag}  •  Compatibilidade: {arch}")
        sub_lbl.SetFont(wx.Font(10, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_NORMAL))
        sub_lbl.SetForegroundColour(DARK_SUBTEXT)
        text_col.Add(sub_lbl, 0)

        row_sizer.Add(text_col, 1, wx.ALIGN_CENTER_VERTICAL | wx.ALL, 4)

        # STATUS
        status = wx.StaticText(row_panel, label="Disponível", size=(185, -1))
        status.SetForegroundColour(DARK_SUBTEXT)
        row_sizer.Add(status, 0, wx.ALIGN_CENTER_VERTICAL | wx.ALL, 4)

        # PROGRESS
        progress = wx.Gauge(row_panel, range=100, size=(110, 18))
        row_sizer.Add(progress, 0, wx.ALIGN_CENTER_VERTICAL | wx.ALL, 4)

        # BUTTON
        btn = wx.Button(row_panel, label="Download", size=(105, -1))
        btn.Bind(wx.EVT_BUTTON, lambda evt, e=entry: self._on_row_button(e))
        row_sizer.Add(btn, 0, wx.ALIGN_CENTER_VERTICAL | wx.ALL, 6)

        row_panel.SetSizer(row_sizer)
        self.list_sizer.Add(row_panel, 0, wx.EXPAND | wx.ALL, 4)

        self.rows[identifier] = {
            "entry": entry,
            "panel": row_panel,
            "status": status,
            "progress": progress,
            "button": btn,
            "local": {},
        }

    # ---------------------------------------------------------
    # Download / Cancel / Extract button handler
    # ---------------------------------------------------------
    def _on_row_button(self, entry: Dict[str, Any]):
        identifier = entry["identifier"]
        if identifier in self.active_cancels:
            # Cancel active download (preserving .part for resume)
            self.active_cancels[identifier].set()
            row = self.rows.get(identifier)
            if row:
                row["status"].SetLabel("Cancelando...")
            return

        cancel_evt = threading.Event()
        self.active_cancels[identifier] = cancel_evt
        t = threading.Thread(target=self._download_worker, args=(entry, cancel_evt), daemon=True)
        t.start()

    # ---------------------------------------------------------
    # Unified Download + Verify + Extract Worker (NO duplicate downloads!)
    # ---------------------------------------------------------
    def _download_worker(self, entry: Dict[str, Any], cancel_evt: threading.Event):
        identifier = entry["identifier"]
        row = self.rows.get(identifier)
        if not row:
            self.active_cancels.pop(identifier, None)
            return

        def set_ui(status_text: str, pct: Optional[int] = None, btn_label: Optional[str] = None, color=None):
            def _apply():
                r = self.rows.get(identifier)
                if not r:
                    return
                r["status"].SetLabel(status_text)
                if color is not None:
                    r["status"].SetForegroundColour(color)
                if pct is not None:
                    r["progress"].SetValue(max(0, min(100, int(pct))))
                if btn_label is not None:
                    r["button"].SetLabel(btn_label)
                r["panel"].Layout()
            wx.CallAfter(_apply)

        try:
            cfg = load_config()
            dl_dir = get_download_dir()
            verify = bool(cfg.get("verify_integrity", True))
            auto_extract = bool(cfg.get("auto_extract_pkg", True))
            kind = entry.get("kind", "pkg")

            set_ui("Preparando...", 2, "Cancelar", DARK_TEXT)

            def on_progress(pct: int, msg: str):
                set_ui(msg, pct)

            if kind == "legacy_esd":
                bundle_dir = download_legacy_esd_bundle(
                    entry,
                    download_dir=dl_dir,
                    on_progress=on_progress,
                    cancel_event=cancel_evt,
                )
                set_ui("Montando instalador .app...", 99, "Aguarde...")
                app_path = self.extractor.assemble_legacy_esd(bundle_dir)
                set_ui("Concluído (.app pronto)", 100, "Reverificar", wx.Colour(80, 200, 120))
                log_info(f"[UI] Instalador legado concluído: {app_path}")
                if self.on_refresh_installers:
                    wx.CallAfter(self.on_refresh_installers)
                wx.CallAfter(self._update_system_info_bar)
                return

            filename = entry.get("filename") or f"{entry['name']}{entry.get('file_ext', '.pkg')}"
            dest_path = download_installer(
                entry["url"],
                filename=filename,
                download_dir=dl_dir,
                expected_size=int(entry.get("size") or 0),
                expected_sha1=entry.get("digest"),
                integrity_url=entry.get("integrity_url"),
                verify=verify,
                on_progress=on_progress,
                cancel_event=cancel_evt,
            )

            # IPSW files are complete as-is (no .app extraction)
            if kind == "ipsw":
                set_ui("IPSW verificado", 100, "Verificar", wx.Colour(80, 200, 120))
                wx.CallAfter(self._update_system_info_bar)
                wx.CallAfter(
                    wx.MessageBox,
                    f"Imagem IPSW oficial da Apple salva e verificada em:\n{dest_path}",
                    "Download Concluído",
                    wx.OK | wx.ICON_INFORMATION,
                )
                return

            # Extract .pkg or .dmg into <download_dir>/APP/
            if auto_extract:
                set_ui("Extraindo .app...", 99, "Extraindo...")
                app_path = self.extractor.extract(dest_path)
                set_ui("Pronto (.app local)", 100, "Reverificar", wx.Colour(80, 200, 120))
                log_info(f"[UI] Download e extração concluídos: {dest_path} -> {app_path}")
                if self.on_refresh_installers:
                    wx.CallAfter(self.on_refresh_installers)
                wx.CallAfter(self._update_system_info_bar)
            else:
                set_ui("Baixado e verificado", 100, "Extrair .app", wx.Colour(80, 200, 120))
                wx.CallAfter(self._update_system_info_bar)

        except DownloadCancelledError as e:
            log_warning(f"[UI] Download pausado/cancelado para {entry.get('name')}: {e}")
            set_ui("Pausado (retomável)", None, "Retomar", wx.Colour(255, 190, 60))

        except Exception as e:
            log_error(f"[UI] Falha no download de {entry.get('name')}: {e}")
            set_ui("Erro", None, "Tentar novamente", wx.Colour(255, 90, 90))
            wx.CallAfter(
                wx.MessageBox,
                f"Download falhou ({entry.get('display_name', entry.get('name'))}):\n\n"
                f"{e}\n\nDetalhes registrados em:\n{LOG_FILE}",
                "Erro no Download",
                wx.OK | wx.ICON_ERROR,
            )
        finally:
            self.active_cancels.pop(identifier, None)
            wx.CallAfter(self._refresh_local_statuses)

    # ---------------------------------------------------------
    # Backward-compatible callbacks
    # ---------------------------------------------------------
    def update_progress(self, entry, percent):
        row = self.rows.get(entry["identifier"])
        if row:
            row["progress"].SetValue(percent)

    def download_complete(self, entry, app_path):
        row = self.rows.get(entry["identifier"])
        if row:
            row["status"].SetLabel("Pronto (.app local)")
            row["progress"].SetValue(100)

    def download_error(self, entry, message):
        row = self.rows.get(entry["identifier"])
        if row:
            row["status"].SetLabel("Erro")
        wx.MessageBox(message, "Error", wx.OK | wx.ICON_ERROR)
