"""A click-through, per-pixel alpha surface owned by the Tk thread."""
import ctypes as ct
from time import monotonic

import numpy as np
import win32api
import win32con as c
import win32gui as gui

from .glyph import Renderer, STATES


class FloatingGlyph:
    def __init__(self, overlay):
        self.overlay = overlay
        self.timer = self.hwnd = self.dc = self.bitmap = self.font = None
        self.renderer = Renderer()
        self.mode = self.level = None
        self.caption = ""
        self.start = self.last = monotonic()
        self.fade = None
        self.exit_frame = None
        handle = win32api.MonitorFromWindow(gui.GetForegroundWindow(), c.MONITOR_DEFAULTTONEAREST)
        left, top, right, bottom = win32api.GetMonitorInfo(handle)["Work"]
        self.large = bottom-top >= 1250
        self.w, self.h = (460, 252) if self.large else (380, 206)
        self.pos = ((right+left-self.w)//2, bottom-self.h-max(8, (bottom-top)//24))
        y, x = np.ogrid[:self.h, :self.w]
        # Soft shadow behind the strokes, with fully transparent edges.
        self.shadow = (180*np.clip(1-((x-self.w/2)/(.48*self.w))**2
                                  -((y-(self.h-38)/2)/(.5*(self.h-38)))**2, 0, 1)**1.5).astype('uint8')
        try:
            self.create()
        except Exception:
            self.close()
            raise

    def create(self):
        styles = (c.WS_EX_LAYERED | c.WS_EX_TOOLWINDOW | c.WS_EX_NOACTIVATE |
                  c.WS_EX_TRANSPARENT | c.WS_EX_TOPMOST)
        self.hwnd = gui.CreateWindowEx(styles, "Static", "Glyph", c.WS_POPUP,
                                       *self.pos, self.w, self.h, 0, 0, 0, None)
        self.dc = gui.CreateCompatibleDC(0)
        # Top-down 32-bit DIB shared by NumPy and the Windows compositor.
        header = (ct.c_int32 * 10)(40, self.w, -self.h, (32 << 16) | 1)
        pointer = ct.c_void_p()
        create = ct.windll.gdi32.CreateDIBSection
        create.restype = ct.c_void_p
        self.bitmap = create(ct.c_void_p(self.dc), header, 0, ct.byref(pointer), None, 0)
        if not self.bitmap:
            raise ct.WinError()
        gui.SelectObject(self.dc, self.bitmap)
        raw = (ct.c_ubyte * (4*self.w*self.h)).from_address(pointer.value)
        self.pixels = np.ctypeslib.as_array(raw).reshape(self.h, self.w, 4)
        font = gui.LOGFONT()
        font.lfFaceName = "Segoe UI"
        font.lfHeight = -17 if self.large else -15
        font.lfWeight = 500
        self.font = gui.CreateFontIndirect(font)
        gui.SelectObject(self.dc, self.font)
        gui.SetTextColor(self.dc, 0xffffff)
        gui.SetBkMode(self.dc, c.TRANSPARENT)

    def update(self, state, caption="", hold=None):
        # Fade out the last visible glyph independently of the transcript.
        if hold is None:
            self.exit_frame = None
        elif self.mode is not None:
            self.exit_frame = self.pixels[:-42].copy()
            self.exit_start = monotonic()
        self.mode = STATES.get(state)
        self.caption = " ".join(caption.split())[:180]
        self.fade = None if hold is None else monotonic()+hold
        if state == "listening":
            self.level = 0
        if self.timer is None:
            self.draw()
            gui.ShowWindow(self.hwnd, c.SW_SHOWNOACTIVATE)

    def draw(self):
        self.timer = None
        now = monotonic()
        opacity = min(1, (now-self.start)/.10 + .12)
        if self.fade is not None:
            opacity = min(opacity, 1-(now-self.fade)/.18)
        if opacity <= 0:
            self.overlay.clear_progress()
            return
        opacity = opacity * opacity * (3 - 2 * opacity)
        p = self.pixels
        p.fill(0)
        if self.mode is not None:
            ink = self.renderer.frame(self.mode, now, max(.02, now-self.last), self.level, self.large)
            h, w = ink.shape
            x, y = (self.w-w)//2, (self.h-38-h)//2
            p[:, :, 3] = self.shadow
            region = p[y:y+h, x:x+w]
            region[:, :, :3] = ink[:, :, None]
            np.maximum(region[:, :, 3], ink, out=region[:, :, 3])
        elif self.exit_frame is not None:
            weight = 1 - (now-self.exit_start)/.16
            if weight > 0:
                p[:-42] = self.exit_frame * weight
            else:
                self.exit_frame = None
        if self.caption:
            self.draw_caption()
        self.last = now
        gui.UpdateLayeredWindow(self.hwnd, 0, self.pos, (self.w, self.h), self.dc, (0, 0),
                                0, (0, 0, int(255*opacity), c.AC_SRC_ALPHA), c.ULW_ALPHA)
        self.timer = self.overlay.root.after(32 if opacity == 1 and self.exit_frame is None else 16, self.draw)

    def draw_caption(self):
        w, h = self.w, self.h
        gui.DrawText(self.dc, self.caption, -1, (20, h-38, w-20, h-4),
                     c.DT_CENTER | c.DT_VCENTER | c.DT_SINGLELINE | c.DT_END_ELLIPSIS | c.DT_NOPREFIX)
        ct.windll.gdi32.GdiFlush()
        strip = self.pixels[-42:]
        width = min(w-40, gui.GetTextExtentPoint32(self.dc, self.caption)[0])
        y, x = np.ogrid[:42, :w]
        distance = np.hypot(np.maximum(0, abs(x-w/2)-width/2), y-21)
        alpha = np.clip((17-distance)*200, 0, 200).astype("uint8")
        strip[:, :, 3] = np.maximum(alpha, strip[:, :, :3].max(axis=2))

    def close(self):
        if self.timer is not None:
            self.overlay.root.after_cancel(self.timer)
            self.timer = None
        if self.hwnd:
            gui.DestroyWindow(self.hwnd)
            self.hwnd = None
        if self.dc:
            gui.DeleteDC(self.dc)
            self.dc = None
        for obj in (self.bitmap, self.font):
            if obj:
                gui.DeleteObject(obj)
        self.bitmap = self.font = None
