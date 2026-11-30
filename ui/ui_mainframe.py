import os
import wx

from engine.build_engine import BuildEngine, write_log
from engine.config import LOG_FILE, ensure_workspace_structure, get_system_info
from engine.installer_extractor import InstallerExtractor
from engine.utils import resource_path
from ui.download_installers_panel import DownloadInstallersPanel
from ui.ui_panels import (
    ConvertISOPanel,
    DrivePanel,
    ErrorPanel,
    InstallersPanel,
    OverviewPanel,
    ProgressPanel,
    SuccessPanel,
    TroubleshootingPanel,
    WelcomePanel,
)


class MainFrame(wx.Frame):
    def __init__(self, *args, **kwargs):
        try:
            ensure_workspace_structure()
        except PermissionError as e:
            wx.MessageBox(str(e), "Permissão Necessária no macOS", wx.OK | wx.ICON_WARNING)

        sys_info = get_system_info()
        write_log(
            f"=== APP STARTED === (Arch: {sys_info['arch_label']}, "
            f"macOS {sys_info['macos_version']} {sys_info['macos_build']}, UID: {os.geteuid()})"
        )

        super(MainFrame, self).__init__(*args, **kwargs)

        # Engines
        self.extractor = InstallerExtractor()
        self.engine = BuildEngine()

        self.SetSize((1000, 680))
        self.SetMinSize((900, 600))
        self.SetTitle("Multi‑macOS Installation Maker")

        # Habilita suporte nativo ao botão verde para entrar em tela cheia (Full Screen) no macOS
        if hasattr(self, "EnableFullScreenView"):
            self.EnableFullScreenView(True)

        icon_path = resource_path("assets/icon.icns")
        try:
            icon = wx.Icon(icon_path, wx.BITMAP_TYPE_ICON)
            self.SetIcon(icon)
        except Exception:
            pass

        # Main container panel
        self.panel_content = wx.Panel(self)
        self.sizer = wx.BoxSizer(wx.VERTICAL)
        self.panel_content.SetSizer(self.sizer)

        # State
        self.selected_drive = None
        self.selected_installers = []
        self.last_installers = []
        self.dynamic_panel = None

        # Static pages
        self.page_welcome = WelcomePanel(self.panel_content)

        self.page_convert_iso = ConvertISOPanel(
            parent=self.panel_content,
            mainframe=self,
        )

        self.page_drive = DrivePanel(
            self.panel_content,
            on_back=self.ShowWelcome,
            on_next=self.ShowInstallersWithDrive,
        )

        self.page_installers = InstallersPanel(
            self.panel_content,
            on_back=self.ShowDrive,
            on_next=self.OnInstallersNext,
        )

        self.page_overview = OverviewPanel(
            self.panel_content,
            on_back=self.ShowInstallers,
            on_start=self.StartBuildProcess,
        )

        self.page_download = DownloadInstallersPanel(
            self.panel_content,
            on_back=lambda: self.show_page("welcome"),
            on_refresh_installers=self._refresh_installers,
        )

        self.page_troubleshooting = TroubleshootingPanel(
            self.panel_content,
            on_back=self.show_error_panel,
        )

        self.page_error = ErrorPanel(
            self.panel_content,
            error_message="",
            on_back=self.ShowOverview,
            on_troubleshoot=self.show_troubleshooting_panel,
        )
        self.page_troubleshooting.Hide()
        self.page_error.Hide()

        # Registry
        self.pages = {
            "welcome": self.page_welcome,
            "drive": self.page_drive,
            "installers": self.page_installers,
            "overview": self.page_overview,
            "download": self.page_download,
            "error": self.page_error,
            "troubleshooting": self.page_troubleshooting,
            "convert_iso": self.page_convert_iso,
        }

        # Welcome buttons
        self.page_welcome.btn_begin.Bind(
            wx.EVT_BUTTON, lambda evt: self.ShowDrive()
        )
        self.page_welcome.btn_download.Bind(
            wx.EVT_BUTTON, lambda evt: self.show_page("download")
        )
        self.page_welcome.btn_iso.Bind(
            wx.EVT_BUTTON, lambda evt: self.show_page("convert_iso")
        )

        # Start on welcome
        self._show_page(self.page_welcome)

        self.Layout()
        self.Centre()
        self.Show()

    # ---------------------------------------------------------
    # Core page switching
    # ---------------------------------------------------------
    def _clear_sizer(self):
        while self.sizer.GetItemCount():
            item = self.sizer.GetItem(0)
            window = item.GetWindow()
            if window:
                self.sizer.Detach(window)
            else:
                self.sizer.Remove(0)

    def _show_page(self, page):
        try:
            if hasattr(self, "dynamic_panel") and hasattr(self.dynamic_panel, "stop_event"):
                self.dynamic_panel.stop_event.set()
        except Exception:
            pass

        try:
            if hasattr(self, "dynamic_panel") and hasattr(self.dynamic_panel, "spinner"):
                self.dynamic_panel.spinner.Stop()
        except Exception:
            pass

        for p in self.pages.values():
            p.Hide()

        if self.dynamic_panel and self.dynamic_panel in self.panel_content.GetChildren():
            try:
                self.dynamic_panel.Hide()
                self.dynamic_panel.Destroy()
            except Exception:
                pass
        self.dynamic_panel = None

        self._clear_sizer()
        if page.GetParent() is not self.panel_content:
            page.Reparent(self.panel_content)

        self.sizer.Add(page, 1, wx.EXPAND)
        page.Show()
        self.panel_content.Layout()

    def _switch_to_dynamic(self, panel):
        try:
            if hasattr(self, "dynamic_panel") and hasattr(self.dynamic_panel, "stop_event"):
                self.dynamic_panel.stop_event.set()
        except Exception:
            pass

        for p in self.pages.values():
            p.Hide()

        self.panel_content.Freeze()

        if self.dynamic_panel and self.dynamic_panel is not panel:
            if self.dynamic_panel in self.panel_content.GetChildren():
                try:
                    if hasattr(self.dynamic_panel, "spinner"):
                        self.dynamic_panel.spinner.Stop()
                    self.dynamic_panel.Hide()
                    self.dynamic_panel.Destroy()
                except Exception:
                    pass

        self.dynamic_panel = panel

        self._clear_sizer()
        if panel.GetParent() is not self.panel_content:
            panel.Reparent(self.panel_content)

        self.sizer.Add(panel, 1, wx.EXPAND)
        panel.Show()

        self.panel_content.Layout()
        self.panel_content.Thaw()

    def show_page(self, name):
        page = self.pages.get(name)
        if not page:
            write_log(f"Unknown page requested: {name}", level="WARNING")
            return
        if name == "convert_iso":
            self.page_convert_iso.refresh_installers()
        elif name == "download":
            self.page_download._update_system_info_bar()
            self.page_download._refresh_local_statuses()
        self._show_page(page)

    # ---------------------------------------------------------
    # Navigation helpers
    # ---------------------------------------------------------
    def ShowWelcome(self):
        self._show_page(self.page_welcome)

    def ShowDrive(self):
        self.page_drive.RefreshDrives()
        self._show_page(self.page_drive)

    def ShowInstallers(self):
        self.page_installers.RefreshInstallers()
        self._show_page(self.page_installers)

    def ShowInstallersWithDrive(self, drive):
        self.selected_drive = drive
        self.ShowInstallers()

    def ShowOverview(self):
        self.page_overview.selected_installers = self.selected_installers
        self.page_overview.selected_drive = self.selected_drive
        self.page_overview.RefreshSummary()
        self._show_page(self.page_overview)

    def show_troubleshooting_panel(self):
        self._show_page(self.page_troubleshooting)

    def show_error_panel(self):
        self._show_page(self.page_error)

    # ---------------------------------------------------------
    # Callbacks from panels
    # ---------------------------------------------------------
    def OnDriveSelected(self, device_id):
        self.selected_drive = device_id
        self.ShowInstallersWithDrive(device_id)

    def OnInstallersNext(self, selected_tiles):
        self.selected_installers = selected_tiles
        self.ShowOverview()

    def OnStartProcess(self):
        if self.selected_installers and self.selected_drive:
            self.StartBuildProcess(self.selected_installers, self.selected_drive)

    def StartBuildProcess(self, installers, drive):
        self.last_installers = installers
        self.selected_drive = drive
        self.ShowProgress(installers, drive)

    # ---------------------------------------------------------
    # Dynamic panels
    # ---------------------------------------------------------
    def ShowProgress(self, installers, drive):
        panel = ProgressPanel(
            parent=self.panel_content,
            installers=installers,
            drive=drive,
            on_complete=self.ShowComplete,
            on_error=self.ShowError,
            on_cancel=self.CancelBuild,
        )
        self._switch_to_dynamic(panel)

    def ShowComplete(self):
        drive_name = (
            self.selected_drive.get("name", "USB Drive")
            if isinstance(self.selected_drive, dict)
            else "USB Drive"
        )
        panel = SuccessPanel(
            parent=self.panel_content,
            installers=self.last_installers,
            drive_name=drive_name,
            on_finish=self.ShowWelcome,
        )
        self._switch_to_dynamic(panel)

    def ShowError(self, message="An unknown error occurred."):
        panel = ErrorPanel(
            parent=self.panel_content,
            error_message=f"{message}\n\nLog salvo em: {LOG_FILE}",
            on_back=self.ShowOverview,
            on_troubleshoot=self.show_troubleshooting_panel,
        )
        self._switch_to_dynamic(panel)

    def CancelBuild(self):
        self.ShowOverview()

    # ---------------------------------------------------------
    # Misc
    # ---------------------------------------------------------
    def _refresh_installers(self):
        self.page_installers.RefreshInstallers()
        self.page_convert_iso.refresh_installers()
