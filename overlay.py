"""Brief on-screen confirmations that never take focus or clicks.

Both windows stay mapped for the app's lifetime and are shown and hidden by
alpha only. Mapping a Tk window can activate it, which would steal the
foreground from the window a gesture just switched to.
"""
import atexit
import ctypes
from ctypes import wintypes as w
import tkinter as tk
import tkinter.font as tkfont
from focus_actions import user

gdi32 = ctypes.windll.gdi32
OCR_NORMAL = 32512
OCR_HAND = 32649
SPI_SETCURSORS = 0x0057


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", w.DWORD), ("biWidth", w.LONG), ("biHeight", w.LONG),
                ("biPlanes", w.WORD), ("biBitCount", w.WORD), ("biCompression", w.DWORD),
                ("biSizeImage", w.DWORD), ("biXPelsPerMeter", w.LONG), ("biYPelsPerMeter", w.LONG),
                ("biClrUsed", w.DWORD), ("biClrImportant", w.DWORD)]


class ICONINFO(ctypes.Structure):
    _fields_ = [("fIcon", w.BOOL), ("xHotspot", w.DWORD), ("yHotspot", w.DWORD),
                ("hbmMask", w.HBITMAP), ("hbmColor", w.HBITMAP)]


user.CreateIconIndirect.argtypes = (ctypes.POINTER(ICONINFO),)
user.CreateIconIndirect.restype = w.HANDLE
user.CopyIcon.argtypes = (w.HANDLE,)
user.CopyIcon.restype = w.HANDLE
user.DestroyIcon.argtypes = (w.HANDLE,)
user.DestroyIcon.restype = w.BOOL
user.SetSystemCursor.argtypes = (w.HANDLE, w.DWORD)
user.SetSystemCursor.restype = w.BOOL
user.SystemParametersInfoW.argtypes = (w.UINT, w.UINT, w.LPVOID, w.UINT)
user.SystemParametersInfoW.restype = w.BOOL
gdi32.CreateDIBSection.argtypes = (w.HDC, ctypes.POINTER(BITMAPINFOHEADER), w.UINT,
                                   ctypes.POINTER(ctypes.c_void_p), w.HANDLE, w.DWORD)
gdi32.CreateDIBSection.restype = w.HBITMAP
gdi32.CreateBitmap.argtypes = (ctypes.c_int, ctypes.c_int, w.UINT, w.UINT, w.LPVOID)
gdi32.CreateBitmap.restype = w.HBITMAP
gdi32.DeleteObject.argtypes = (w.HGDIOBJ,)
gdi32.DeleteObject.restype = w.BOOL


def _make_cursor(size, bgr, tight=0):
    """Build an in-memory 32-bit ARGB high-contrast ring+dot HCURSOR."""
    import cv2
    import numpy as np
    img = np.zeros((size, size, 4), dtype=np.uint8)
    center = (size // 2, size // 2)
    scale = size / 64.0
    radius = max(10, round((24 - tight) * scale))
    thick = max(3, round(4.5 * scale))
    # Dark outer backing ring + bright inner ring + center target dot
    cv2.circle(img, center, radius, (20, 24, 28, 255), thick + max(3, round(4 * scale)), cv2.LINE_AA)
    cv2.circle(img, center, radius, (*bgr, 255), thick, cv2.LINE_AA)
    cv2.circle(img, center, max(3, round(4.5 * scale)), (20, 24, 28, 255), -1, cv2.LINE_AA)
    cv2.circle(img, center, max(2, round(2.5 * scale)), (255, 255, 255, 255), -1, cv2.LINE_AA)
    # Premultiply BGR by alpha for Win32 32-bit ARGB cursor rendering.
    a = img[:, :, 3:4].astype(np.float32) / 255.0
    img[:, :, :3] = np.clip(img[:, :, :3].astype(np.float32) * a, 0, 255).astype(np.uint8)
    bmi = BITMAPINFOHEADER()
    bmi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bmi.biWidth = size
    bmi.biHeight = -size  # top-down DIB
    bmi.biPlanes = 1
    bmi.biBitCount = 32
    bits = ctypes.c_void_p()
    hbm_color = gdi32.CreateDIBSection(None, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0)
    hbm_mask = gdi32.CreateBitmap(size, size, 1, 1, None)
    if not hbm_color or not hbm_mask or not bits.value:
        if hbm_color:
            gdi32.DeleteObject(hbm_color)
        if hbm_mask:
            gdi32.DeleteObject(hbm_mask)
        return None
    try:
        ctypes.memmove(bits.value, img.tobytes(), img.nbytes)
        info = ICONINFO(False, size // 2, size // 2, hbm_mask, hbm_color)
        return user.CreateIconIndirect(ctypes.byref(info))
    finally:
        gdi32.DeleteObject(hbm_color)
        gdi32.DeleteObject(hbm_mask)


class BigCursor:
    """Temporarily swaps the live hardware Windows cursor with a large,
    high-contrast beacon so it renders ABOVE Windows Task View (Win+Tab).

    Never touches the registry; restores the user's normal cursor via
    SPI_SETCURSORS on deactivate and process exit (atexit).
    """
    PALETTE = {
        "aim": ((255, 205, 96), 0),     # cyan (#60cdff in BGR)
        "brake": ((0, 225, 252), 4),    # amber (#fce100 in BGR)
        "pinch": ((95, 203, 108), 8),   # green (#6ccb5f in BGR)
    }

    def __init__(self):
        self.active = False
        self.state = None
        self.cache = {}
        self.size = 0
        atexit.register(self.restore)

    def _get(self, state):
        dpi = user.GetDpiForSystem() or 96
        size = min(96, max(56, round(64 * dpi / 96)))
        if size != self.size:
            for handle in self.cache.values():
                user.DestroyIcon(handle)
            self.cache.clear()
            self.size = size
        if state not in self.cache:
            bgr, tight = self.PALETTE.get(state, self.PALETTE["aim"])
            handle = _make_cursor(size, bgr, tight)
            if handle:
                self.cache[state] = handle
        return self.cache.get(state)

    def set(self, state="aim"):
        if self.active and self.state == state:
            return
        handle = self._get(state)
        if not handle:
            return
        applied = False
        for ocr in (OCR_NORMAL, OCR_HAND):
            copy = user.CopyIcon(handle)
            if copy and user.SetSystemCursor(copy, ocr):
                applied = True
            elif copy:
                user.DestroyIcon(copy)
        if applied:
            self.active = True
            self.state = state

    def restore(self):
        if self.active:
            user.SystemParametersInfoW(SPI_SETCURSORS, 0, None, 0)
            self.active = False
            self.state = None

KEY = "#010203"  # color keyed out of the ring window
# WS_EX_TOOLWINDOW | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE | WS_EX_LAYERED | WS_EX_TOPMOST
EXSTYLE = 0x80 | 0x20 | 0x08000000 | 0x80000 | 0x8
NOACTIVATE = 0x10 | 0x02 | 0x01  # SWP_NOACTIVATE | SWP_NOMOVE | SWP_NOSIZE
MOVE_TOPMOST = 0x10 | 0x01       # SWP_NOACTIVATE | SWP_NOSIZE
HALO_BASE = 46                   # px diameter at 96 DPI
TOAST_MS, RING_MS = 1400, 650
NOTICE_MS = 2600  # the card in the middle of the screen
HOLD_MS = 10 * 60 * 1000  # an eye-pointer selection stays until unselected
TOAST_WIDTH = "320p"  # fixed, so the popup does not resize with the message


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", w.DWORD), ("rcMonitor", w.RECT), ("rcWork", w.RECT), ("dwFlags", w.DWORD)]


def monitor(rect):
    """Monitor and work-area rectangles nearest to rect, or to the foreground window."""
    info = MONITORINFO(cbSize=ctypes.sizeof(MONITORINFO))
    if rect:
        point = w.POINT((rect[0] + rect[2]) // 2, (rect[1] + rect[3]) // 2)
        handle = user.MonitorFromPoint(point, 2)  # MONITOR_DEFAULTTONEAREST
    else:
        handle = user.MonitorFromWindow(w.HWND(user.GetForegroundWindow()), 2)
    user.GetMonitorInfoW(w.HANDLE(handle), ctypes.byref(info))
    m, a = info.rcMonitor, info.rcWork
    return (m.left, m.top, m.right, m.bottom), (a.left, a.top, a.right, a.bottom)


user.MonitorFromPoint.argtypes = (w.POINT, w.DWORD)
user.MonitorFromPoint.restype = w.HANDLE
user.MonitorFromWindow.restype = w.HANDLE


class Overlay:
    def __init__(self, root, colors):
        self.root = root
        self.colors = colors  # card, border, text, muted, accent, warn
        card, border, text, muted, accent, warn = colors
        self.timers = {}

        self.toast = self._window()
        box = tk.Frame(self.toast, bg=card, padx=16, pady=10, highlightthickness=1, highlightbackground=border)
        box.pack(fill="both", expand=True)
        self.dot = tk.Label(box, text="●", bg=card, fg=accent, font=("Segoe UI", 10))
        self.dot.pack(side="left", padx=(0, 10))
        self.label = tk.Label(box, text="", bg=card, fg=text, font=("Segoe UI Variable Text", 12))
        self.label.pack(side="left")
        self.font = tkfont.Font(font=self.label.cget("font"))

        self.card = self._window()
        self.card_canvas = tk.Canvas(self.card, bg=card, highlightthickness=0, bd=0)
        self.card_canvas.pack(fill="both", expand=True)

        self.ring = self._window(keyed=True)
        self.canvas = tk.Canvas(self.ring, bg=KEY, highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)

        self.halo = self._window(keyed=True)
        self.halo_canvas = tk.Canvas(self.halo, bg=KEY, highlightthickness=0, bd=0)
        self.halo_canvas.pack(fill="both", expand=True)
        self.halo_state = None
        self.halo_size = 0
        self.halo_visible = False

        self.gaze_win = self._window(keyed=True)
        self.gaze_canvas = tk.Canvas(self.gaze_win, bg=KEY, highlightthickness=0, bd=0)
        self.gaze_canvas.pack(fill="both", expand=True)
        self.gaze_size = 0
        self.gaze_visible = False

        self.edge_pills = {}
        self.edge_state = {"left": None, "right": None}
        for side in ("left", "right"):
            win = self._window()
            box = tk.Frame(win, bg=card, padx=14, pady=9, highlightthickness=1, highlightbackground=border)
            box.pack(fill="both", expand=True)
            title_lbl = tk.Label(box, text="", bg=card, fg=text, font=("Segoe UI Variable Text", 11, "bold"),
                                 anchor="w" if side == "left" else "e")
            title_lbl.pack(fill="x")
            sub_lbl = tk.Label(box, text="", bg=card, fg=muted, font=("Segoe UI Variable Text", 9),
                               anchor="w" if side == "left" else "e")
            sub_lbl.pack(fill="x")
            self.edge_pills[side] = (win, title_lbl, sub_lbl)

    def _window(self, keyed=False):
        win = tk.Toplevel(self.root)
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.attributes("-alpha", 0.0)
        if keyed:
            win.configure(bg=KEY)
            win.attributes("-transparentcolor", KEY)
        win.geometry("1x1+0+0")
        win.update_idletasks()
        self._style(win)
        return win

    @staticmethod
    def _handle(win):
        return user.GetAncestor(w.HWND(win.winfo_id()), 2)  # GA_ROOT

    def _style(self, win):
        hwnd = w.HWND(self._handle(win))
        user.SetWindowLongW(hwnd, -20, user.GetWindowLongW(hwnd, -20) | EXSTYLE)

    def _place(self, win, x, y, width, height, alpha, ms):
        name = str(win)
        if name in self.timers:
            self.root.after_cancel(self.timers.pop(name))
        win.geometry(f"{max(1, width)}x{max(1, height)}+{x}+{y}")
        win.update_idletasks()
        self._style(win)
        # Re-assert topmost without activating, in case another topmost
        # window was raised since.
        user.SetWindowPos(w.HWND(self._handle(win)), w.HWND(-1), 0, 0, 0, 0, NOACTIVATE)
        win.attributes("-alpha", alpha)
        self.timers[name] = self.root.after(ms, lambda: self._fade(win, alpha, 4))

    def _fade(self, win, alpha, steps):
        name = str(win)
        if steps <= 0:
            win.attributes("-alpha", 0.0)
            self.timers.pop(name, None)
            return
        win.attributes("-alpha", alpha * steps / 5)
        self.timers[name] = self.root.after(35, lambda: self._fade(win, alpha, steps - 1))

    def show(self, text, ok=True, rect=None):
        """Toast near the bottom of the screen; outline rect on success."""
        card, border, fg, muted, accent, warn = self.colors
        self.dot.configure(fg=accent if ok else warn)
        self.label.configure(text="", fg=fg if ok else muted)
        self.toast.update_idletasks()
        width = round(self.root.winfo_fpixels(TOAST_WIDTH))
        room = width - (self.toast.winfo_reqwidth() - self.label.winfo_reqwidth()) - 4
        if self.font.measure(text) > room:
            while text and self.font.measure(text + "…") > room:
                text = text[:-1]
            text = text.rstrip() + "…"
        self.label.configure(text=text)
        self.toast.update_idletasks()
        height = self.toast.winfo_reqheight()
        screen, work = monitor(rect)
        dpi = user.GetDpiForWindow(w.HWND(self._handle(self.toast))) or 96
        x = (work[0] + work[2] - width) // 2
        y = work[3] - height - round(56 * dpi / 96)
        self._place(self.toast, x, y, width, height, .96, TOAST_MS)
        if ok and rect:
            self._outline(rect, screen, max(3, round(3 * dpi / 96)))

    def notice(self, title, detail, awake=False, ms=NOTICE_MS):
        """Card in the middle of the screen, for what must not be missed. Never takes focus or clicks.
        The eyes are closed for a problem, open (awake) for good news."""
        card, border, fg, muted, accent, warn = self.colors
        dpi = user.GetDpiForWindow(w.HWND(self._handle(self.card))) or 96
        k = dpi / 96
        c = self.card_canvas
        c.delete("all")
        if any(ch >= "\u3000" for ch in title):
            big, small = ("Yu Gothic UI", 22, "bold"), ("Yu Gothic UI", 13)
        else:
            big, small = ("Segoe UI Variable Display", 22, "bold"), ("Segoe UI Variable Text", 13)
        width = max(tkfont.Font(font=big).measure(title), tkfont.Font(font=small).measure(detail), round(260 * k)) + round(96 * k)
        height, mid = round(236 * k), width / 2
        c.create_rectangle(0, 0, width - 1, height - 1, fill=card, outline=border, width=max(1, round(k)))
        r, y = 34 * k, 66 * k
        for x in (mid - 42 * k, mid + 42 * k):
            if awake:
                for part, color in ((1., accent), (.88, "#ffffff"), (.46, "#14110a")):
                    c.create_oval(x - r * part, y - r * part, x + r * part, y + r * part, fill=color, outline="")
                c.create_oval(x - r * .34, y - r * .34, x - r * .06, y - r * .06, fill="#ffffff", outline="")
                continue
            # closed, lashes down
            c.create_arc(x - r, y - r, x + r, y + r * .6, start=200, extent=140, style="arc", outline=accent, width=round(5 * k))
            for dx, dy, lx in ((-.62, .30, -.85), (0, .60, 0), (.62, .30, .85)):
                c.create_line(x + r * dx, y + r * dy, x + r * lx, y + r * (dy + .34), fill=accent, width=round(4 * k), capstyle="round")
        c.create_text(mid, 142 * k, text=title, fill=fg, font=big)
        c.create_text(mid, 188 * k, text=detail, fill=muted, font=small)
        _, work = monitor(None)
        self._place(self.card, round((work[0] + work[2] - width) / 2), round((work[1] + work[3] - height) / 2),
                    width, height, 1.0, ms)

    def hide_notice(self):
        name = str(self.card)
        if name in self.timers:
            self.root.after_cancel(self.timers.pop(name))
            self.card.attributes("-alpha", 0.0)

    def select(self, rect):
        """Outline the eye pointer's current target until unselect()."""
        screen, _ = monitor(rect)
        dpi = user.GetDpiForWindow(w.HWND(self._handle(self.ring))) or 96
        thick = max(3, round(3 * dpi / 96))
        # Draw around the target, not over it: targets are often small.
        pad = thick + round(2 * dpi / 96)
        self._outline((rect[0]-pad, rect[1]-pad, rect[2]+pad, rect[3]+pad), screen, thick, HOLD_MS)

    def unselect(self):
        name = str(self.ring)
        if name in self.timers:
            self.root.after_cancel(self.timers.pop(name))
            self._fade(self.ring, 1.0, 4)

    def _active_center(self, work):
        """Center point (cx, cy) of the foreground window (clamped to work area),
        falling back to the monitor center if the foreground window is tiny/shell."""
        fg = user.GetForegroundWindow()
        if fg and fg != user.GetShellWindow():
            r = w.RECT()
            if ctypes.windll.dwmapi.DwmGetWindowAttribute(w.HWND(fg), 9, ctypes.byref(r), ctypes.sizeof(r)) != 0:
                user.GetWindowRect(w.HWND(fg), ctypes.byref(r))
            x0, y0 = max(r.left, work[0]), max(r.top, work[1])
            x1, y1 = min(r.right, work[2]), min(r.bottom, work[3])
            if x1 - x0 >= 320 and y1 - y0 >= 220:
                return (x0 + x1) // 2, y0 + round((y1 - y0) * .56)
        return (work[0] + work[2]) // 2, work[1] + round((work[3] - work[1]) * .56)

    def swipe_hints(self, left_info, right_info):
        """Show or hide paired left/right app-name pills centered in the active
        window so both swipe targets are readable in a single forward glance."""
        fg = user.GetForegroundWindow() if (left_info or right_info) else None
        state = (fg, left_info, right_info)
        if state == self.edge_state:
            return
        self.edge_state = state
        _, work = monitor(None)
        cx, cy = self._active_center(work)
        infos = {"left": left_info, "right": right_info}
        for side, info in infos.items():
            win, title_lbl, sub_lbl = self.edge_pills[side]
            if not info:
                win.attributes("-alpha", 0.0)
                continue
            app, title = info
            head = f"←  {app}" if side == "left" else f"{app}  →"
            sub = title if title.lower() != app.lower() else ""
            if len(sub) > 26:
                sub = sub[:25].rstrip() + "…"
            title_lbl.configure(text=head)
            sub_lbl.configure(text=sub)
            win.update_idletasks()
            dpi = user.GetDpiForWindow(w.HWND(self._handle(win))) or 96
            scale = max(1.0, dpi / 96.0)
            width = min(round(230 * scale), max(round(145 * scale), win.winfo_reqwidth() + round(8 * scale)))
            height = win.winfo_reqheight()
            gap_px = round(14 * scale)
            margin = round(12 * scale)
            if side == "left":
                x = max(work[0] + margin, cx - gap_px - width)
            else:
                x = min(work[2] - margin - width, cx + gap_px)
            y = min(work[3] - margin - height, max(work[1] + margin, cy - height // 2))
            win.geometry(f"{width}x{height}+{x}+{y}")
            win.update_idletasks()
            self._style(win)
            user.SetWindowPos(w.HWND(self._handle(win)), w.HWND(-1), 0, 0, 0, 0, NOACTIVATE)
            win.attributes("-alpha", .92)

    def cursor(self, point, state="aim"):
        """Show a high-contrast, click-through halo centered on the cursor.

        point: (x, y) screen pixels, or None to hide.
        state: 'aim' (cyan), 'brake' (amber), or 'pinch' (green).
        """
        if point is None:
            if self.halo_visible:
                self.halo.attributes("-alpha", 0.0)
                self.halo_visible = False
            return
        x, y = round(point[0]), round(point[1])
        dpi = user.GetDpiForWindow(w.HWND(self._handle(self.halo))) or 96
        size = max(36, round(HALO_BASE * dpi / 96))
        if size % 2:
            size += 1
        if state != self.halo_state or size != self.halo_size:
            self.halo_state, self.halo_size = state, size
            self._draw_halo(size, dpi, state)
        left, top = x - size // 2, y - size // 2
        hwnd = w.HWND(self._handle(self.halo))
        if not self.halo_visible:
            self.halo.geometry(f"{size}x{size}+{left}+{top}")
            self.halo.update_idletasks()
            self._style(self.halo)
            user.SetWindowPos(hwnd, w.HWND(-1), left, top, 0, 0, MOVE_TOPMOST)
            self.halo.attributes("-alpha", .92)
            self.halo_visible = True
        else:
            user.SetWindowPos(hwnd, w.HWND(-1), left, top, 0, 0, MOVE_TOPMOST)

    def _draw_halo(self, size, dpi, state):
        scale = max(1.0, dpi / 96.0)
        c = self.halo_canvas
        c.configure(width=size, height=size)
        c.delete("all")
        color = {"aim": self.colors[4], "brake": self.colors[5], "pinch": "#6ccb5f"}.get(state, self.colors[4])
        inset = round((9 if state == "pinch" else 6 if state == "brake" else 4) * scale)
        thick = max(3, round(3.5 * scale))
        # Dark outer backing ring ensures visibility on bright white backgrounds.
        c.create_oval(inset, inset, size - inset, size - inset, outline="#14181c", width=thick + max(2, round(2 * scale)))
        c.create_oval(inset, inset, size - inset, size - inset, outline=color, width=thick)

    def gaze_dot(self, point):
        """Show a click-through high-contrast bullseye at the recognized gaze point."""
        if point is None:
            if self.gaze_visible:
                self.gaze_win.attributes("-alpha", 0.0)
                self.gaze_visible = False
            return
        x, y = round(point[0]), round(point[1])
        dpi = user.GetDpiForWindow(w.HWND(self._handle(self.gaze_win))) or 96
        size = max(36, round(42 * dpi / 96))
        if size % 2:
            size += 1
        if size != self.gaze_size:
            self.gaze_size = size
            scale = max(1.0, dpi / 96.0)
            c = self.gaze_canvas
            c.configure(width=size, height=size)
            c.delete("all")
            mid = size / 2
            inset = round(5 * scale)
            thick = max(3, round(3 * scale))
            dot_r = max(3, round(4 * scale))
            c.create_oval(inset, inset, size - inset, size - inset,
                          outline="#14181c", width=thick + max(2, round(2 * scale)))
            c.create_oval(inset, inset, size - inset, size - inset,
                          outline="#ff4d8d", width=thick)
            c.create_oval(mid - dot_r - 1, mid - dot_r - 1, mid + dot_r + 1, mid + dot_r + 1,
                          fill="#14181c", outline="")
            c.create_oval(mid - dot_r, mid - dot_r, mid + dot_r, mid + dot_r,
                          fill="#ff4d8d", outline="#ffffff", width=max(1, round(1.2 * scale)))
        left, top = x - size // 2, y - size // 2
        hwnd = w.HWND(self._handle(self.gaze_win))
        if not self.gaze_visible:
            self.gaze_win.geometry(f"{size}x{size}+{left}+{top}")
            self.gaze_win.update_idletasks()
            self._style(self.gaze_win)
            user.SetWindowPos(hwnd, w.HWND(-1), left, top, 0, 0, MOVE_TOPMOST)
            self.gaze_win.attributes("-alpha", .94)
            self.gaze_visible = True
        else:
            user.SetWindowPos(hwnd, w.HWND(-1), left, top, 0, 0, MOVE_TOPMOST)

    def _outline(self, rect, screen, thick, ms=RING_MS):
        # Draw inside the target so maximized windows stay outlined on screen.
        left, top = max(rect[0], screen[0]), max(rect[1], screen[1])
        right, bottom = min(rect[2], screen[2]), min(rect[3], screen[3])
        if right - left < 2 * thick or bottom - top < 2 * thick:
            return
        width, height = right - left, bottom - top
        self.canvas.delete("all")
        self.canvas.configure(width=width, height=height)
        half = thick / 2
        self.canvas.create_rectangle(half, half, width - half, height - half,
                                     outline=self.colors[4], width=thick)
        self._place(self.ring, left, top, width, height, 1.0, ms)
