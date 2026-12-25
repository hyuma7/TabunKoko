"""Which monitors are connected, where they are and how large their pixels are.

All rectangles are (left, top, right, bottom) in physical pixels of the virtual
desktop, so a monitor to the left of the main one has negative coordinates.
"""
import ctypes
from ctypes import wintypes as w
from collections import namedtuple
import math
import time

Screen = namedtuple("Screen", "id rect work primary scale")

_user = ctypes.WinDLL("user32")  # own instance: argtypes set here never affect other modules
_CACHE_TIME = 1.0
_cache = (-math.inf, [])


class _MONITORINFOEX(ctypes.Structure):
    _fields_ = [("cbSize", w.DWORD), ("rcMonitor", w.RECT), ("rcWork", w.RECT), ("dwFlags", w.DWORD),
                ("szDevice", w.WCHAR * 32)]


class _DISPLAY_DEVICE(ctypes.Structure):
    _fields_ = [("cb", w.DWORD), ("DeviceName", w.WCHAR * 32), ("DeviceString", w.WCHAR * 128),
                ("StateFlags", w.DWORD), ("DeviceID", w.WCHAR * 128), ("DeviceKey", w.WCHAR * 128)]


_ENUM_PROC = ctypes.WINFUNCTYPE(w.BOOL, w.HANDLE, w.HDC, ctypes.POINTER(w.RECT), w.LPARAM)
_user.EnumDisplayMonitors.argtypes = (w.HDC, ctypes.POINTER(w.RECT), _ENUM_PROC, w.LPARAM)
_user.GetMonitorInfoW.argtypes = (w.HANDLE, ctypes.POINTER(_MONITORINFOEX))
_user.EnumDisplayDevicesW.argtypes = (w.LPCWSTR, w.DWORD, ctypes.POINTER(_DISPLAY_DEVICE), w.DWORD)


def _device_id(name):
    """A name that stays with the physical monitor when the arrangement changes."""
    dev = _DISPLAY_DEVICE(cb=ctypes.sizeof(_DISPLAY_DEVICE))
    if _user.EnumDisplayDevicesW(name, 0, ctypes.byref(dev), 1) and dev.DeviceID:  # EDD_GET_DEVICE_INTERFACE_NAME
        return dev.DeviceID
    return name


def _scale(handle):
    dx, dy = w.UINT(), w.UINT()
    try:
        if ctypes.windll.shcore.GetDpiForMonitor(w.HANDLE(handle), 0, ctypes.byref(dx), ctypes.byref(dy)) == 0:
            return max(1.0, dx.value / 96.0)
    except (AttributeError, OSError):
        pass
    return max(1.0, (_user.GetDpiForSystem() or 96) / 96.0)


def _query():
    found = []

    def add(handle, _dc, _rect, _data):
        info = _MONITORINFOEX(cbSize=ctypes.sizeof(_MONITORINFOEX))
        if _user.GetMonitorInfoW(handle, ctypes.byref(info)):
            m, a = info.rcMonitor, info.rcWork
            found.append(Screen(_device_id(info.szDevice), (m.left, m.top, m.right, m.bottom),
                                (a.left, a.top, a.right, a.bottom), bool(info.dwFlags & 1), _scale(handle)))
        return True

    _user.EnumDisplayMonitors(None, None, _ENUM_PROC(add), 0)
    if not found:
        rect = (0, 0, _user.GetSystemMetrics(0), _user.GetSystemMetrics(1))
        found.append(Screen("main", rect, rect, True, 1.0))
    # The main monitor first, the others from left to right.
    return sorted(found, key=lambda s: (not s.primary, s.rect[0], s.rect[1]))


def connected():
    """The monitors in use now, main one first. Cheap enough to call for every camera frame."""
    global _cache
    now = time.monotonic()
    if now - _cache[0] > _CACHE_TIME:
        _cache = (now, _query())
    return _cache[1]


def outside(point, rect):
    """Distance from point to rect; 0 inside."""
    return math.hypot(max(rect[0] - point[0], 0, point[0] - rect[2] + 1),
                      max(rect[1] - point[1], 0, point[1] - rect[3] + 1))


def nearest(point, screens=None):
    return min(connected() if screens is None else screens, key=lambda s: outside(point, s.rect))


def on_screen(point, screens=None):
    """The closest point that is really visible: monitors of different sizes leave
    empty corners in the virtual desktop where nothing can be shown or clicked."""
    left, top, right, bottom = nearest(point, screens).rect
    return min(max(float(point[0]), left), right - 1.), min(max(float(point[1]), top), bottom - 1.)


def scale_at(point):
    """Display scaling (1.0 = 100%) of the monitor that shows point."""
    return nearest(point).scale


def middle(points, screens=None):
    """Median of several gaze estimates, taken on the monitor most of them agree on.

    A plain median mixes two monitors when single frames jump between them.
    """
    import numpy as np
    screens = connected() if screens is None else screens
    groups = {}
    for p in points:
        groups.setdefault(nearest(p, screens).id, []).append((float(p[0]), float(p[1])))
    best = max(groups.values(), key=len)
    x, y = np.median(np.asarray(best), axis=0)
    return float(x), float(y)
