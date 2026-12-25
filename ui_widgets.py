"""Matte Charcoal & Warm Yellow 2026 widgets for TabunKoko (pure Tk + Pillow)."""
import math
import tkinter as tk
import tkinter.font as tkfont
from PIL import Image, ImageDraw, ImageTk

# Matte Charcoal + Warm Electric Yellow + Emerald Live palette
BG = "#141416"
CARD = "#1c1c1f"
CARD_2 = "#242428"
BORDER = "#2d2d33"
BORDER_HI = "#404048"
RAISED = "#26262b"
HOVER = "#323239"
TEXT = "#f4f4f6"
MUTED = "#9e9ea8"
DIM = "#6a6a74"
ACCENT = "#f5d758"
ACCENT_HOVER = "#ffe373"
ACCENT_SOFT = "#2a2513"
ACCENT_BORDER = "#695a20"
ACCENT_INK = "#14120a"
LIVE = "#4ade80"
LIVE_BG = "#12291c"
LIVE_BORDER = "#225438"
IDLE = "#71717a"
WARN = "#f5d758"
VIEWPORT_BG = "#08080a"


def ui_font(size, weight="normal", display=False, mono=False):
    fams = set(tkfont.families())
    if mono:
        for fam in ("Cascadia Mono", "Consolas", "Segoe UI"):
            if fam in fams:
                return (fam, size, weight)
    prefs = (("Segoe UI Variable Display", "Segoe UI")
             if display else ("Segoe UI Variable Text", "Segoe UI"))
    for fam in prefs:
        if fam in fams:
            return (fam, size, weight)
    return ("Segoe UI", size, weight)


def dpi_scale(widget):
    try:
        return max(1.0, float(widget.winfo_fpixels("1i")) / 96.0)
    except tk.TclError:
        return 1.0


def _hex_rgba(color, alpha=255):
    c = color.lstrip("#")
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16), alpha


def _render_pill(w, h, radius, fill, bg, outline=None, outline_w=1, sheen=False):
    """3x supersampled antialiased rounded rectangle composited onto bg."""
    w, h = max(2, int(w)), max(2, int(h))
    ss = 3
    W, H = w * ss, h * ss
    r = min(int(radius * ss), min(W, H) // 2)
    img = Image.new("RGBA", (W, H), _hex_rgba(bg, 255))
    draw = ImageDraw.Draw(img)
    pad = max(1, ss // 2)
    box = [pad, pad, W - 1 - pad, H - 1 - pad]
    draw.rounded_rectangle(box, radius=r, fill=_hex_rgba(fill, 255))
    if sheen and h >= 18:
        overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        od = ImageDraw.Draw(overlay)
        od.rounded_rectangle(
            [pad + ss, pad + ss, W - 1 - pad - ss, pad + max(ss * 2, H // 3)],
            radius=max(1, r - ss),
            fill=(255, 255, 255, 14),
        )
        mask = Image.new("L", (W, H), 0)
        ImageDraw.Draw(mask).rounded_rectangle(box, radius=r, fill=255)
        img = Image.composite(Image.alpha_composite(img, overlay), img, mask)
        draw = ImageDraw.Draw(img)
    if outline:
        draw.rounded_rectangle(box, radius=r, outline=_hex_rgba(outline, 255), width=max(1, round(outline_w * ss)))
    return img.convert("RGB").resize((w, h), Image.LANCZOS)


def sleepy_lid(t):
    """How far the lids are down (0 open .. 1 shut) `t` seconds into dozing off, then jerking awake."""
    t %= 4.4
    ease = lambda x: x * x * (3. - 2. * x)
    if t < 2.7:
        return .48 + .52 * ease(t / 2.7)
    if t < 3.4:
        return 1.
    if t < 3.6:
        return 1. - .68 * ease((t - 3.4) / .2)
    return .32 + .16 * ease((t - 3.6) / .8)


def render_eyes(w, h, look=(0., 0.), awake=True, bg=VIEWPORT_BG, lid=0.):
    """Two big eyes looking toward `look` (-1..1 on each axis); half-closed until calibrated.

    `lid` lowers the upper eyelids: 0 is open, 1 is shut.
    """
    ss = 3
    img = Image.new("RGB", (w * ss, h * ss), bg)
    r = h * ss * .30
    cy, ry = h * ss * .43, r if awake else r * .42
    length = max(1., math.hypot(*look))
    for side in (-1, 1):
        cx = w * ss / 2 + side * r * 1.12
        eye = Image.new("L", img.size, 0)
        ImageDraw.Draw(eye).ellipse((cx - r, cy - ry, cx + r, cy + ry), fill=255)
        face = Image.new("RGB", img.size, "#ffffff")
        d = ImageDraw.Draw(face)
        px, py = cx + look[0] / length * r * .46, cy + look[1] / length * r * .46
        d.ellipse((px - r * .5, py - r * .5, px + r * .5, py + r * .5), fill=ACCENT_INK)
        hx, hy = px - r * .16, py - r * .18
        d.ellipse((hx - r * .13, hy - r * .13, hx + r * .13, hy + r * .13), fill="#ffffff")
        if lid > 0.:
            edge = cy - ry + 2 * ry * min(1., lid)
            d.rectangle((cx - r, cy - ry, cx + r, edge), fill="#3a3315")
            d.line((cx - r, edge, cx + r, edge), fill=ACCENT, width=round(r * .08))
        img.paste(face, (0, 0), eye)
        ImageDraw.Draw(img).ellipse((cx - r, cy - ry, cx + r, cy + ry), outline=ACCENT, width=round(r * .08))
    return img.resize((w, h), Image.LANCZOS)


class Card(tk.Frame):
    """Hairline-bordered dark matte card."""
    def __init__(self, parent, bg=CARD, border=BORDER, padx=14, pady=12, **kw):
        super().__init__(
            parent, bg=bg, padx=padx, pady=pady,
            highlightthickness=1, highlightbackground=border, highlightcolor=border, **kw,
        )


class ToggleSwitch(tk.Canvas):
    """Antialiased warm-yellow pill toggle switch."""
    def __init__(self, parent, value=False, command=None, bg=CARD):
        s = dpi_scale(parent)
        self._bw = round(42 * s)
        self._bh = round(23 * s)
        self._bg = bg
        self._on = bool(value)
        self._hover = False
        self._command = command
        self._photo = None
        super().__init__(
            parent, width=self._bw, height=self._bh, bg=bg,
            highlightthickness=0, bd=0, cursor="hand2",
        )
        self.bind("<Enter>", self._enter)
        self.bind("<Leave>", self._leave)
        self.bind("<ButtonRelease-1>", self._click)
        self._draw()

    def get(self):
        return self._on

    def set(self, value, silent=True):
        self._on = bool(value)
        self._draw()
        if not silent and self._command:
            self._command()

    def _enter(self, _):
        self._hover = True
        self._draw()

    def _leave(self, _):
        self._hover = False
        self._draw()

    def _click(self, ev):
        if 0 <= ev.x < self._bw and 0 <= ev.y < self._bh:
            self._on = not self._on
            self._draw()
            if self._command:
                self._command()

    def _draw(self):
        w, h = self._bw, self._bh
        ss = 3
        W, H = w * ss, h * ss
        img = Image.new("RGBA", (W, H), _hex_rgba(self._bg, 255))
        draw = ImageDraw.Draw(img)
        if self._on:
            track = ACCENT_HOVER if self._hover else ACCENT
            border = "#ffea8f" if self._hover else "#f5d758"
            thumb = "#ffffff"
        else:
            track = "#34343c" if self._hover else "#2a2a30"
            border = "#4a4a55" if self._hover else "#3a3a42"
            thumb = "#d4d4dc" if self._hover else "#9e9ea8"
        pad = ss
        draw.rounded_rectangle([pad, pad, W - 1 - pad, H - 1 - pad], radius=H // 2,
                               fill=_hex_rgba(track), outline=_hex_rgba(border), width=ss)
        m = round(3.0 * ss)
        d = H - 2 * m
        tx = (W - m - d) if self._on else m
        draw.ellipse([tx, m + ss // 2, tx + d, m + d + ss // 2], fill=(0, 0, 0, 60))
        draw.ellipse([tx, m, tx + d, m + d], fill=_hex_rgba(thumb))
        self._photo = ImageTk.PhotoImage(img.convert("RGB").resize((w, h), Image.LANCZOS))
        self.delete("all")
        self.create_image(0, 0, anchor="nw", image=self._photo)


class WarmSlider(tk.Canvas):
    """Smooth antialiased warm-yellow slider (for pointer speed)."""
    def __init__(self, parent, value=1.0, min_val=0.5, max_val=2.0, step=0.1, command=None, bg=CARD, width=150):
        s = dpi_scale(parent)
        self._scale = s
        self._bw = round(width * s)
        self._bh = round(24 * s)
        self._bg = bg
        self._min = float(min_val)
        self._max = float(max_val)
        self._step = float(step)
        self._val = float(value)
        self._command = command
        self._hover = False
        self._drag = False
        self._photo = None
        super().__init__(
            parent, width=self._bw, height=self._bh, bg=bg,
            highlightthickness=0, bd=0, cursor="hand2",
        )
        self.bind("<Enter>", lambda _: self._set_hover(True))
        self.bind("<Leave>", lambda _: self._set_hover(False))
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<B1-Motion>", self._move)
        self.bind("<ButtonRelease-1>", self._release)
        self._draw()

    def _set_hover(self, on):
        self._hover = on
        self._draw()

    def set(self, val):
        self._val = max(self._min, min(self._max, float(val)))
        self._draw()

    def _update_from_x(self, x):
        pad = round(9 * self._scale)
        span = max(1, self._bw - 2 * pad)
        frac = max(0.0, min(1.0, (x - pad) / span))
        raw = self._min + frac * (self._max - self._min)
        snapped = round(round(raw / self._step) * self._step, 2)
        snapped = max(self._min, min(self._max, snapped))
        if snapped != self._val:
            self._val = snapped
            self._draw()
            if self._command:
                self._command(self._val)

    def _press(self, ev):
        self._drag = True
        self._update_from_x(ev.x)

    def _move(self, ev):
        if self._drag:
            self._update_from_x(ev.x)

    def _release(self, _):
        self._drag = False
        self._draw()

    def _draw(self):
        w, h = self._bw, self._bh
        ss = 3
        W, H = w * ss, h * ss
        img = Image.new("RGBA", (W, H), _hex_rgba(self._bg, 255))
        draw = ImageDraw.Draw(img)
        pad = round(9 * self._scale * ss)
        cy = H // 2
        th = max(2, round(2.5 * self._scale * ss))
        frac = (self._val - self._min) / max(1e-6, self._max - self._min)
        kx = round(pad + frac * (W - 2 * pad))
        # Track background
        draw.rounded_rectangle([pad, cy - th, W - pad, cy + th], radius=th, fill=_hex_rgba("#32323a"))
        # Active warm-yellow track
        if kx > pad + th:
            draw.rounded_rectangle([pad, cy - th, kx, cy + th], radius=th, fill=_hex_rgba(ACCENT))
        # Knob
        kr = round((7.2 if (self._hover or self._drag) else 6.4) * self._scale * ss)
        draw.ellipse([kx - kr, cy - kr + ss, kx + kr, cy + kr + ss], fill=(0, 0, 0, 70))
        draw.ellipse([kx - kr, cy - kr, kx + kr, cy + kr],
                     fill=_hex_rgba(ACCENT_HOVER if self._drag else ACCENT),
                     outline=_hex_rgba("#fff4b8"), width=ss)
        self._photo = ImageTk.PhotoImage(img.convert("RGB").resize((w, h), Image.LANCZOS))
        self.delete("all")
        self.create_image(0, 0, anchor="nw", image=self._photo)


def _draw_gear(img, cx, cy, outer_r, color, hole_fill):
    """Draw a crisp 8-tooth mechanical gear icon onto an RGBA supersampled image."""
    d = ImageDraw.Draw(img)
    col = _hex_rgba(color, 255)
    teeth = 8
    r_root = outer_r * 0.72
    r_tip = outer_r
    r_hole = outer_r * 0.34
    half_base = math.pi / teeth * 0.44
    half_tip = math.pi / teeth * 0.30
    pts = []
    for i in range(teeth):
        a = (2 * math.pi * i) / teeth
        pts.append((cx + r_root * math.cos(a - half_base), cy + r_root * math.sin(a - half_base)))
        pts.append((cx + r_tip * math.cos(a - half_tip), cy + r_tip * math.sin(a - half_tip)))
        pts.append((cx + r_tip * math.cos(a + half_tip), cy + r_tip * math.sin(a + half_tip)))
        pts.append((cx + r_root * math.cos(a + half_base), cy + r_root * math.sin(a + half_base)))
    d.polygon(pts, fill=col)
    d.ellipse([cx - r_root * 1.03, cy - r_root * 1.03, cx + r_root * 1.03, cy + r_root * 1.03], fill=col)
    d.ellipse([cx - r_hole, cy - r_hole, cx + r_hole, cy + r_hole], fill=_hex_rgba(hole_fill, 255))


class PillButton(tk.Canvas):
    """Crisp antialiased rounded button/pill that auto-fits its text at any DPI."""
    def __init__(
        self, parent, text, command, *,
        variant="secondary", primary=False, selected=None, disabled=False,
        bg=None, padx=12, pady=6, radius=9, font=None, expand=False,
        keycap=None, icon=None,
    ):
        self._parent_bg = bg if bg is not None else parent.cget("bg")
        self._scale = dpi_scale(parent)
        self._text = text
        self._icon = icon
        self._keycap = keycap
        self._command = command
        self._padx = round(padx * self._scale)
        self._pady = round(pady * self._scale)
        self._radius = round(radius * self._scale)
        self._expand = expand
        self._hover = False
        self._pressed = False
        self._disabled = bool(disabled)
        self._primary = bool(primary)
        self._selected = selected
        self._variant = "primary" if primary else variant
        self._font = font or ui_font(10 if primary else 9, "bold" if primary else "normal")
        self._font_obj = tkfont.Font(font=self._font)
        self._kc_font = ui_font(8, "bold", mono=True)
        self._kc_font_obj = tkfont.Font(font=self._kc_font)
        self._photo = None
        w, h = self._measure()
        super().__init__(
            parent, width=w, height=h, bg=self._parent_bg,
            highlightthickness=0, bd=0, cursor="arrow" if self._disabled else "hand2",
        )
        self._cur_w, self._cur_h = w, h
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        if expand:
            self.bind("<Configure>", self._on_configure)
        self._draw()

    def _measure(self):
        if self._icon and not self._text:
            sz = round(34 * self._scale)
            return sz, sz
        tw = self._font_obj.measure(self._text)
        th = self._font_obj.metrics("linespace")
        extra = 0
        if self._keycap:
            extra = self._kc_font_obj.measure(self._keycap) + round(22 * self._scale)
        return max(round(28 * self._scale), tw + extra + 2 * self._padx), max(round(24 * self._scale), th + 2 * self._pady)

    def _palette(self):
        if self._disabled:
            return (CARD_2, CARD_2, BORDER, DIM, False)
        v = self._variant
        if v == "primary" or self._primary:
            return (ACCENT, ACCENT_HOVER, "#ffea8f", ACCENT_INK, True)
        if v == "pause_cta":
            return (CARD_2, HOVER, BORDER_HI, TEXT, True)
        if v == "keycap":
            if self._selected:
                return (ACCENT_SOFT, "#352e16", ACCENT, ACCENT, False)
            return ("#19191d", "#24242a", BORDER_HI, TEXT, True)
        if v == "segment":
            if self._selected:
                return ("#32323a", "#3b3b44", "#4b4b56", TEXT, True)
            return (self._parent_bg, "#28282e", None, MUTED, False)
        if v == "ghost":
            if self._selected:
                return (ACCENT_SOFT, "#352e16", ACCENT_BORDER, ACCENT, False)
            return (self._parent_bg, RAISED, None, MUTED, False)
        if self._selected is True:
            return (ACCENT_SOFT, "#352e16", ACCENT_BORDER, ACCENT, True)
        if self._selected is False:
            return (CARD_2, RAISED, BORDER, MUTED, False)
        return (RAISED, HOVER, BORDER_HI, TEXT, True)

    def style(self, primary=False, selected=None, disabled=False, variant=None, keycap=...):
        self._disabled = bool(disabled)
        self._primary = bool(primary)
        if selected is not None:
            self._selected = selected
        elif primary:
            self._selected = None
        if variant is not None:
            self._variant = variant
        elif primary:
            self._variant = "primary"
        if keycap is not ...:
            self._keycap = keycap
        self.configure(cursor="arrow" if self._disabled else "hand2")
        self._draw()

    def set_text(self, text, keycap=...):
        changed = text != self._text or (keycap is not ... and keycap != self._keycap)
        if not changed:
            return
        self._text = text
        if keycap is not ...:
            self._keycap = keycap
        w, h = self._measure()
        if not self._expand:
            self._cur_w, self._cur_h = w, h
            super().configure(width=w, height=h)
        else:
            self._cur_h = h
            super().configure(height=h)
        self._draw()

    def configure(self, cnf=None, **kw):
        text = kw.pop("text", None)
        if kw or cnf:
            super().configure(cnf, **kw)
        if text is not None:
            self.set_text(text)

    config = configure

    def _on_configure(self, ev):
        if ev.width > 4 and ev.width != self._cur_w:
            self._cur_w = ev.width
            self._draw()

    def _on_enter(self, _):
        if not self._disabled:
            self._hover = True
            self._draw()

    def _on_leave(self, _):
        self._hover = False
        self._pressed = False
        self._draw()

    def _on_press(self, _):
        if not self._disabled:
            self._pressed = True
            self._draw()

    def _on_release(self, ev):
        was_pressed = self._pressed
        self._pressed = False
        self._draw()
        if (was_pressed and not self._disabled and self._command
                and 0 <= ev.x < self._cur_w and 0 <= ev.y < self._cur_h):
            self._command()

    def _draw(self):
        w, h = max(4, self._cur_w), max(4, self._cur_h)
        fill, hover_fill, border, fg, sheen = self._palette()
        bg_fill = hover_fill if (self._hover and not self._disabled) else fill
        dy = 1 if self._pressed else 0
        if self._icon == "gear":
            ss = 3
            W, H = w * ss, h * ss
            r = min(int(self._radius * ss), min(W, H) // 2)
            base = Image.new("RGBA", (W, H), _hex_rgba(self._parent_bg, 255))
            d = ImageDraw.Draw(base)
            pad = max(1, ss // 2)
            box = [pad, pad, W - 1 - pad, H - 1 - pad]
            d.rounded_rectangle(box, radius=r, fill=_hex_rgba(bg_fill, 255))
            if border:
                d.rounded_rectangle(box, radius=r, outline=_hex_rgba(border, 255), width=ss)
            _draw_gear(base, W / 2, H / 2 + dy * ss, min(W, H) * 0.27, fg, bg_fill)
            self._photo = ImageTk.PhotoImage(base.convert("RGB").resize((w, h), Image.LANCZOS))
            self.delete("all")
            self.create_image(0, 0, anchor="nw", image=self._photo)
            return
        if bg_fill == self._parent_bg and border is None:
            self.delete("all")
            self._photo = None
        else:
            img = _render_pill(w, h, self._radius, bg_fill, self._parent_bg,
                               outline=border, outline_w=1, sheen=sheen)
            self._photo = ImageTk.PhotoImage(img)
            self.delete("all")
            self.create_image(0, 0, anchor="nw", image=self._photo)
        if self._keycap and not self._disabled:
            s = self._scale
            tw = self._font_obj.measure(self._text)
            kw = self._kc_font_obj.measure(self._keycap) + round(12 * s)
            kh = self._kc_font_obj.metrics("linespace") + round(4 * s)
            gap = round(10 * s)
            total = tw + gap + kw
            x0 = (w - total) / 2
            self.create_text(x0, h / 2 + dy, text=self._text, fill=fg, font=self._font, anchor="w")
            kx = x0 + tw + gap
            ky = (h - kh) / 2 + dy
            kc_outline = "#3a3316" if self._primary else "#4a4a55"
            kc_fg = ACCENT_INK if self._primary else MUTED
            self.create_rectangle(kx, ky, kx + kw, ky + kh, outline=kc_outline, width=1)
            self.create_text(kx + kw / 2, h / 2 + dy, text=self._keycap, fill=kc_fg, font=self._kc_font, anchor="center")
        else:
            self.create_text(w / 2, h / 2 + dy, text=self._text, fill=fg, font=self._font, anchor="center")


class LiveDot(tk.Canvas):
    """Crisp antialiased glowing status indicator dot (green/gray/yellow)."""
    def __init__(self, parent, color=WARN, bg=BG):
        s = dpi_scale(parent)
        self._bw = round(14 * s)
        self._bh = round(14 * s)
        self._bg = bg
        self._color = color
        self._photo = None
        super().__init__(parent, width=self._bw, height=self._bh, bg=bg, highlightthickness=0, bd=0)
        self._draw()

    def set_color(self, color):
        if color != self._color:
            self._color = color
            self._draw()

    def _draw(self):
        w, h = self._bw, self._bh
        ss = 3
        W, H = w * ss, h * ss
        img = Image.new("RGBA", (W, H), _hex_rgba(self._bg, 255))
        d = ImageDraw.Draw(img)
        cx, cy = W // 2, H // 2
        r_glow = round(W * 0.44)
        r_dot = round(W * 0.30)
        d.ellipse([cx - r_glow, cy - r_glow, cx + r_glow, cy + r_glow], fill=_hex_rgba(self._color, 55))
        d.ellipse([cx - r_dot, cy - r_dot, cx + r_dot, cy + r_dot], fill=_hex_rgba(self._color, 255))
        self._photo = ImageTk.PhotoImage(img.convert("RGB").resize((w, h), Image.LANCZOS))
        self.delete("all")
        self.create_image(0, 0, anchor="nw", image=self._photo)


def make_app_icon(size=64):
    """Iconic TabunKoko double-eye mark in warm yellow on matte dark charcoal."""
    ss = 3
    S = size * ss
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    pad = round(2 * ss)
    d.rounded_rectangle([pad, pad, S - 1 - pad, S - 1 - pad], radius=round(16 * ss),
                        fill=_hex_rgba("#161618"), outline=_hex_rgba("#303036"), width=round(2 * ss))
    cy = S // 2
    rx = round(11 * ss)
    ry = round(13 * ss)
    for cx in (round(S * 0.34), round(S * 0.66)):
        d.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=_hex_rgba(ACCENT, 255))
        px = cx + round(3 * ss)
        pr = round(5.2 * ss)
        d.ellipse([px - pr, cy - pr, px + pr, cy + pr], fill=_hex_rgba("#141416", 255))
        hr = round(1.8 * ss)
        d.ellipse([px - hr - round(1.5 * ss), cy - hr - round(2 * ss),
                   px + hr - round(1.5 * ss), cy + hr - round(2 * ss)], fill=(255, 255, 255, 220))
    return ImageTk.PhotoImage(img.resize((size, size), Image.LANCZOS))
