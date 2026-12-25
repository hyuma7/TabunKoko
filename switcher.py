"""Windows native Task View (Win+Tab) overview with eye + hand selection.

Swipe UP with an open hand (like macOS Mission Control) opens Windows' live
window preview overview. Gaze jumps to the window you look at, your hand
fine-tunes smoothly with One-Euro filtering and pre-pinch stabilization, and
a thumb-index pinch clicks the live preview to switch directly to that app.
"""
from collections import deque
import ctypes
from ctypes import wintypes as w
import math
import os
import time

from focus_actions import user
from pointer import HandNudge, clamp

kernel32 = ctypes.windll.kernel32
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
kernel32.OpenProcess.argtypes = (w.DWORD, w.BOOL, w.DWORD)
kernel32.OpenProcess.restype = w.HANDLE
kernel32.CloseHandle.argtypes = (w.HANDLE,)
kernel32.QueryFullProcessImageNameW.argtypes = (w.HANDLE, w.DWORD, w.LPWSTR, ctypes.POINTER(w.DWORD))
kernel32.QueryFullProcessImageNameW.restype = w.BOOL

user.GetClassNameW.argtypes = (w.HWND, w.LPWSTR, ctypes.c_int)
user.GetClassNameW.restype = ctypes.c_int

ULONG_PTR = ctypes.c_uint64 if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_uint32
INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
VK_LWIN = 0x5B
VK_TAB = 0x09
VK_ESCAPE = 0x1B

TASK_VIEW_CLASSES = ("XamlExplorerHostIslandWindow", "MultitaskingViewFrame")
TASK_VIEW_TITLES = ("Task View", "タスク ビュー")


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", w.LONG), ("dy", w.LONG), ("mouseData", w.DWORD),
                ("dwFlags", w.DWORD), ("time", w.DWORD), ("dwExtraInfo", ULONG_PTR)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", w.WORD), ("wScan", w.WORD), ("dwFlags", w.DWORD),
                ("time", w.DWORD), ("dwExtraInfo", ULONG_PTR)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", w.DWORD), ("wParamL", w.WORD), ("wParamH", w.WORD)]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", w.DWORD), ("union", _INPUT_UNION)]


user.SendInput.argtypes = (w.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
user.SendInput.restype = w.UINT


def _send_keys(events):
    """Send a sequence of (vk, key_up) keyboard inputs via Win32 SendInput."""
    arr = (INPUT * len(events))()
    for i, (vk, up) in enumerate(events):
        arr[i].type = INPUT_KEYBOARD
        arr[i].union.ki = KEYBDINPUT(vk, 0, KEYEVENTF_KEYUP if up else 0, 0, 0)
    user.SendInput(len(events), arr, ctypes.sizeof(INPUT))


def open_task_view():
    """Open Windows native Task View (Win+Tab)."""
    _send_keys(((VK_LWIN, False), (VK_TAB, False), (VK_TAB, True), (VK_LWIN, True)))


def close_task_view(tv_hwnd=None, confirmed_open=True):
    """Dismiss Windows Task View if it is currently active."""
    fg = user.GetForegroundWindow()
    if is_task_view_open() or (tv_hwnd and fg == tv_hwnd) or (not confirmed_open and not fg):
        _send_keys(((VK_ESCAPE, False), (VK_ESCAPE, True)))


def is_task_view_open():
    """True when Windows Task View (Win 10 or Win 11) is the foreground window."""
    hwnd = user.GetForegroundWindow()
    if not hwnd:
        return False
    cls = ctypes.create_unicode_buffer(128)
    user.GetClassNameW(w.HWND(hwnd), cls, len(cls))
    if cls.value in TASK_VIEW_CLASSES:
        return True
    title = ctypes.create_unicode_buffer(128)
    user.GetWindowTextW(w.HWND(hwnd), title, len(title))
    if title.value in TASK_VIEW_TITLES:
        return True
    # Windows 11 fallback: Explorer-owned XAML island host
    if "Multitasking" in cls.value or "XamlExplorerHost" in cls.value:
        return True
    return False


def move_cursor(x, y):
    """SetCursorPos that also lands exactly on a monitor with another display scaling.

    Crossing between such monitors, Windows can misplace the first move."""
    target, now = (round(x), round(y)), w.POINT()
    for _ in range(2):
        user.SetCursorPos(*target)
        if not user.GetCursorPos(ctypes.byref(now)) or (now.x, now.y) == target:
            break


def click_at(x, y):
    """Move cursor to (x, y) and send a left click with brief XAML settle pauses."""
    move_cursor(x, y)
    time.sleep(.015)
    user.mouse_event(0x0002, 0, 0, 0, 0)  # LEFTDOWN
    time.sleep(.025)
    user.mouse_event(0x0004, 0, 0, 0, 0)  # LEFTUP


def desktop_bounds():
    """Full virtual desktop bounds (multi-monitor aware)."""
    vx = user.GetSystemMetrics(76)
    vy = user.GetSystemMetrics(77)
    vw = user.GetSystemMetrics(78)
    vh = user.GetSystemMetrics(79)
    if vw > 0 and vh > 0:
        return (vx, vy, vx + vw, vy + vh)
    return (0, 0, user.GetSystemMetrics(0), user.GetSystemMetrics(1))


class TaskViewSession:
    """One-shot gaze jump at 1.0 s + smooth hand fine-tuning in Task View.

    - Waits GAZE_SETTLE (1.0 s) after Win+Tab opens so the user's eyes find
      the target app, then jumps the cursor ONCE to their gaze (just like the
      left-hand pointer, never fighting the hand afterward).
    - Keeps hand nudging paused until that initial jump lands (or GAZE_FALLBACK
      if no face/gaze is available) so swipe follow-through never drifts the cursor.
    - Thumb-index pinch selects immediately on contact with pre-pinch twitch
      rollback; dropping/closing the hand cancels Task View.
    """
    SWIPE_SETTLE = .25      # s to ignore swipe-up follow-through (no-gaze mode)
    GAZE_SETTLE = 1.0       # s after Win+Tab before the single eye jump
    GAZE_FALLBACK = 1.35    # s max wait for face/gaze before enabling hand-only
    CANCEL_AFTER = .75      # s of rest/missing hand to dismiss Task View
    EXTERNAL_GRACE = .85    # s before checking whether Task View closed externally
    ROLLBACK_LOOKBACK = .11
    ROLLBACK_MAX_PX = 45.

    def __init__(self, start_aim, bounds, now, *, sensitivity=1.0, has_gaze=True, prev_hwnd=None):
        self.bounds = bounds
        self.opened_at = now
        self.has_gaze = has_gaze
        self.prev_hwnd = prev_hwnd
        self.tv_hwnd = None
        self.confirmed_open = False
        self.aim = clamp(start_aim, bounds)
        self.screen_w = max(1, bounds[2] - bounds[0])
        self.nudge = HandNudge(self.screen_w, sensitivity=sensitivity)
        self.jumped = False
        self.jump_pos = None
        self.pinch_closed = False
        self.closed_since = None
        self.post_pinch_until = 0.
        self.history = deque([(now, self.aim)])
        self.pinch_aim = None

    def _move_to(self, x, y, now):
        self.aim = clamp((x, y), self.bounds)
        self.history.append((now, self.aim))
        while len(self.history) > 1 and now - self.history[0][0] > .30:
            self.history.popleft()

    def _hand_ready(self, now):
        elapsed = now - self.opened_at
        if self.has_gaze:
            return self.jumped or elapsed >= self.GAZE_FALLBACK
        return elapsed >= self.SWIPE_SETTLE

    def feed_gaze(self, gaze_point, now):
        """Jump ONCE to gaze at GAZE_SETTLE (1.0 s), then never fight the hand."""
        if gaze_point is None or self.jumped or self.pinch_closed:
            return False
        if now - self.opened_at < self.GAZE_SETTLE:
            return False
        gx, gy = clamp(gaze_point, self.bounds)
        self.jumped = True
        self.nudge.reset()
        self._move_to(gx, gy, now)
        self.jump_pos = self.aim
        return True

    def begin_pinch(self, now):
        chosen = self.aim
        cutoff = now - self.ROLLBACK_LOOKBACK
        earlier = None
        for t, aim in self.history:
            if t <= cutoff:
                earlier = aim
            else:
                break
        if earlier is not None and math.hypot(self.aim[0] - earlier[0], self.aim[1] - earlier[1]) <= self.ROLLBACK_MAX_PX:
            chosen = earlier
            self.aim = chosen
        self.pinch_aim = chosen

    def step_hand(self, pose, palm, size, pinch_event, pinch_closed, brake, now, click_allowed):
        """Process one camera frame.

        Selects immediately on pinch contact (with pre-pinch twitch rollback)
        since Task View has no pinch-scroll ambiguity.
        Returns ("select", (x, y)), ("cancel", None), or (None, None).
        """
        self.pinch_closed = pinch_closed
        if pinch_event == "pinch":
            self.begin_pinch(now)
            if now - self.opened_at >= self.SWIPE_SETTLE and click_allowed:
                aim = self.pinch_aim if self.pinch_aim is not None else self.aim
                self.pinch_aim = None
                return "select", aim
        elif pinch_event == "release":
            self.post_pinch_until = now + .10
            self.pinch_aim = None
        # Right after a fist-hold opens Task View, allow opening the fist during
        # the initial settle window without canceling.
        active_pose = (pinch_closed or pose in ("open", "one", "two")
                       or (pose == "fist" and now - self.opened_at < self.GAZE_SETTLE))
        if active_pose and palm is not None:
            self.closed_since = None
            if not self._hand_ready(now):
                self.nudge.step(None)
                return None, None
            held = pinch_closed or now < self.post_pinch_until
            dx, dy = self.nudge.step(palm, held, size=size, now=now, brake=brake)
            if dx != 0. or dy != 0.:
                self._move_to(self.aim[0] + dx, self.aim[1] + dy, now)
        else:
            self.nudge.step(None)
            if self.closed_since is None:
                self.closed_since = now
            elif now - self.closed_since >= self.CANCEL_AFTER:
                return "cancel", None
        return None, None
