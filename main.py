import os
import sys
import wx

from engine.config import ensure_workspace_structure
from engine.utils import resource_path
from ui.ui_mainframe import MainFrame


class SplashFrame(wx.Frame):
    def __init__(self):
        splash_path = resource_path("assets/splash_2.0.png")

        bmp = None
        if os.path.exists(splash_path):
            try:
                raw_bmp = wx.Bitmap(splash_path, wx.BITMAP_TYPE_PNG)
                if raw_bmp.IsOk():
                    scale = 0.60
                    w = int(raw_bmp.GetWidth() * scale)
                    h = int(raw_bmp.GetHeight() * scale)
                    bmp = wx.Bitmap(raw_bmp.ConvertToImage().Scale(w, h, wx.IMAGE_QUALITY_HIGH))
            except Exception:
                bmp = None

        if bmp is None:
            self._open_main()
            return

        w, h = bmp.GetWidth(), bmp.GetHeight()
        style = wx.FRAME_NO_TASKBAR | wx.STAY_ON_TOP | wx.BORDER_NONE
        super().__init__(None, style=style)

        panel = wx.Panel(self)
        wx.StaticBitmap(panel, -1, bmp)

        self.SetSize((w, h))

        screen = wx.Display().GetGeometry()
        x = screen.x + (screen.width - w) // 2
        y = screen.y + (screen.height - h) // 2
        self.SetPosition((x, y))

        self.SetTransparent(0)
        self.Show()
        self.Raise()

        self.opacity = 0
        self.fade_in_timer = wx.Timer(self)
        self.Bind(wx.EVT_TIMER, self.on_fade_in, self.fade_in_timer)
        self.fade_in_timer.Start(10)

    def on_fade_in(self, event):
        if self.opacity < 255:
            self.opacity = min(255, self.opacity + 15)
            self.SetTransparent(self.opacity)
        else:
            self.fade_in_timer.Stop()
            wx.CallLater(900, self.start_fade_out)

    def start_fade_out(self):
        self.fade_out_timer = wx.Timer(self)
        self.Bind(wx.EVT_TIMER, self.on_fade_out, self.fade_out_timer)
        self.fade_out_timer.Start(10)

    def on_fade_out(self, event):
        if self.opacity > 0:
            self.opacity = max(0, self.opacity - 15)
            self.SetTransparent(self.opacity)
        else:
            self.fade_out_timer.Stop()
            self.finish()

    def _open_main(self):
        frame = MainFrame(None)
        frame.Show()

    def finish(self):
        self.Destroy()
        self._open_main()


class MyApp(wx.App):
    def OnInit(self):
        try:
            ensure_workspace_structure()
        except Exception:
            pass

        if os.environ.get("MULTIMAC_SKIP_SPLASH") == "1":
            frame = MainFrame(None)
            frame.Show()
        else:
            SplashFrame()
        return True


if __name__ == "__main__":
    app = MyApp(False)
    app.MainLoop()
