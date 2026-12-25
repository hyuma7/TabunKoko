import unittest
from focus_actions import IDLE_RESET, WindowTrail, choose_field, choose_spatial_window

# Window lists are in Windows' Alt+Tab (most recently used) order.

class WindowTrailTests(unittest.TestCase):
    def test_reverse_revisits_origin_then_intermediates(self):
        trail = WindowTrail()
        windows = [0, 1, 2, 3]
        source = 0
        for direction, expected in [(1,1),(1,2),(1,3),(-1,0),(-1,1),(-1,2)]:
            target, order = trail.plan(windows, source, direction)
            self.assertEqual(target, expected)
            trail.activated(target, order, direction)
            source = target
            windows.sort(key=lambda hwnd: hwnd != source)

    def test_first_swipe_goes_to_alt_tab_partner(self):
        # After Alt+Tab between 7 and 3 they are the top two in Windows' list.
        for direction in (1, -1):
            self.assertEqual(WindowTrail().plan([7, 3, 5, 9], 7, direction)[0], 3)

    def test_passed_through_windows_are_demoted_like_real_alt_tab(self):
        # Simulates Windows Z-order: activating a window moves it to index 0,
        # and demote_behind(src, anchor) moves src directly after anchor.
        z = ["A", "B", "C", "D"]
        trail = WindowTrail()

        def step(direction, t):
            src = z[0]
            target, order = trail.plan(z, src, direction, now=t)
            demote = trail.demote_plan(src, target, z)
            # Windows promotes target to front
            z.remove(target)
            z.insert(0, target)
            if demote is not None:
                s, anchor = demote
                z.remove(s)
                z.insert(z.index(anchor) + 1, s)
                trail.record_demoted(src, target)
            trail.activated(target, order, direction)
            trail.last = t
            return target

        # Browse A -> B -> C -> D within IDLE_RESET (passing through B and C)
        self.assertEqual(step(1, 0.0), "B")
        self.assertEqual(z, ["B", "A", "C", "D"])
        self.assertEqual(step(1, 1.0), "C")
        self.assertEqual(z, ["C", "A", "B", "D"])  # B did NOT jump ahead of A!
        self.assertEqual(step(1, 2.0), "D")
        self.assertEqual(z, ["D", "A", "B", "C"])  # Exact real Alt+Tab x3 order!
        # After settling on D (> IDLE_RESET), the next swipe goes straight back to A!
        self.assertEqual(trail.plan(z, "D", 1, now=2.0 + IDLE_RESET + 1.0)[0], "A")
        self.assertEqual(trail.plan(z, "D", -1, now=2.0 + IDLE_RESET + 1.0)[0], "A")

    def test_external_switch_restarts_from_windows_order(self):
        trail = WindowTrail()
        target, order = trail.plan([1, 2, 3, 4], 1, 1)
        trail.activated(target, order, 1)
        # The user Alt+Tabs from 2 to 4 outside TabunKoko.
        self.assertEqual(trail.plan([4, 2, 1, 3], 4, 1)[0], 2)

    def test_pause_restarts_from_windows_order(self):
        trail = WindowTrail()
        target, order = trail.plan([1, 2, 3, 4], 1, 1, now=0)
        trail.activated(target, order, 1)
        trail.last = 0
        # Quick follow-up swipe keeps browsing deeper.
        self.assertEqual(trail.plan([2, 1, 3, 4], 2, 1, now=IDLE_RESET - .1)[0], 3)
        # After a pause, the next swipe toggles back like a fresh Alt+Tab.
        self.assertEqual(trail.plan([2, 1, 3, 4], 2, 1, now=IDLE_RESET + .1)[0], 1)

    def test_closed_origin_and_unsuccessful_switch(self):
        trail = WindowTrail()
        trail.activated(3,[0,1,2,3],1)
        windows = [3, 2, 1]
        self.assertEqual(trail.plan(windows,3,-1)[0],1)
        self.assertEqual(trail.plan(windows,3,-1)[0],1)
        # The switch to 1 never registered; the user then focused 1 directly.
        self.assertEqual(trail.plan([1, 3, 2],1,1)[0],3)

    def test_reverse_after_late_foreground_change(self):
        trail = WindowTrail()
        rows = [1, 2, 3, 4]
        # Windows only reports the new foreground after the command has returned.
        for source in (1,2,3):
            target, order = trail.plan(rows, source, 1)
            trail.pending = (target, order, 1)
        for source, expected in ((4,1),(1,2),(2,3)):
            target, order = trail.plan(rows, source, -1)
            self.assertEqual(target, expected)
            trail.activated(target, order, -1)


class FieldGazeTests(unittest.TestCase):
    rects = [
        (100, 50, 900, 90),     # 0: top address bar
        (100, 300, 500, 340),   # 1: middle search box
        (100, 900, 900, 960),   # 2: bottom chat input
    ]

    def test_picks_field_nearest_rough_gaze(self):
        # Looking roughly near the bottom chat box jumps straight to index 2
        self.assertEqual(choose_field(self.rects, current=0, gaze_point=(450, 820)), 2)
        # Looking roughly near the middle search box jumps to index 1
        self.assertEqual(choose_field(self.rects, current=0, gaze_point=(320, 360)), 1)

    def test_already_focused_nearest_field_walks_to_next_closest(self):
        # Gaze lands near already-focused field 0 -> picks next closest (1), then (2)
        self.assertEqual(choose_field(self.rects, current=0, gaze_point=(400, 80)), 1)
        self.assertEqual(choose_field(self.rects, current=0, gaze_point=(400, 80), recent=[0, 1]), 2)

    def test_without_gaze_falls_back_to_cycle(self):
        self.assertEqual(choose_field(self.rects, current=0, gaze_point=None), 1)
        self.assertEqual(choose_field(self.rects, current=2, gaze_point=None), 0)


class SpatialSwitchTests(unittest.TestCase):
    def test_swipe_right_picks_right_window_and_swipe_left_picks_left_window(self):
        # Three side-by-side windows: 1 (left), 2 (middle), 3 (right)
        items = [
            (2, (640, 0, 1280, 1000)),
            (1, (0, 0, 640, 1000)),
            (3, (1280, 0, 1920, 1000)),
        ]
        # From middle (2): swipe right -> right app (3); swipe left -> left app (1)
        self.assertEqual(choose_spatial_window(items, 2, "right"), 3)
        self.assertEqual(choose_spatial_window(items, 2, "left"), 1)
        # At outer edges: returns None cleanly
        self.assertIsNone(choose_spatial_window(items, 1, "left"))
        self.assertIsNone(choose_spatial_window(items, 3, "right"))

    def test_prefers_visible_side_window_over_buried_background_window(self):
        # 1 (right half) and 2 (left half) cover a maximized background window 99
        items = [
            (1, (960, 0, 1920, 1040)),
            (2, (0, 0, 960, 1040)),
            (99, (0, 0, 1920, 1040)),
        ]
        # Swiping left from right half (1) jumps to visible left half (2), not buried 99
        self.assertEqual(choose_spatial_window(items, 1, "left"), 2)
        # Swiping right from left half (2) jumps to visible right half (1)
        self.assertEqual(choose_spatial_window(items, 2, "right"), 1)

    def test_multi_monitor_negative_coordinates(self):
        items = [
            (10, (0, 0, 1920, 1080)),       # main monitor
            (20, (-1920, 0, 0, 1080)),      # left monitor
            (30, (1920, 0, 3840, 1080)),    # right monitor
        ]
        self.assertEqual(choose_spatial_window(items, 10, "left"), 20)
        self.assertEqual(choose_spatial_window(items, 10, "right"), 30)

    def test_window_trail_peek_does_not_mutate_state(self):
        trail = WindowTrail()
        rows = [1, 2, 3, 4]
        target, order = trail.plan(rows, 1, 1, now=10.)
        trail.activated(target, order, 1)
        trail.last = 10.
        snap = (list(trail.order), trail.current, trail.direction, trail.pending)
        # Mid-browse on window 2: swipe right -> 3, swipe left -> back to 1
        self.assertEqual(trail.peek([2, 1, 3, 4], 2, 1, now=11.), 3)
        self.assertEqual(trail.peek([2, 1, 3, 4], 2, -1, now=11.), 1)
        # State remained untouched by peek()
        self.assertEqual((trail.order, trail.current, trail.direction, trail.pending), snap)

    def test_switchable_window_filter_excludes_hidden_overlays_like_claude_quickwrite(self):
        from focus_actions import is_switchable_window
        # Claude QuickWrite hidden click-through layered overlay (ex=0x280028, st=0x04000000)
        self.assertFalse(is_switchable_window(0x280028, False, win_style=0x04000000, layered_alpha=0,
                                              size=(762, 885), label=("Claude", "Claude")))
        # Claude QuickWrite even when active/visible without WS_EX_TRANSPARENT (ex=0x280008, st=0x14000000)
        self.assertFalse(is_switchable_window(0x280008, False, win_style=0x14000000, layered_alpha=255,
                                              size=(762, 885), label=("Claude", "Claude")))
        # Click-through overlay even with non-zero alpha
        self.assertFalse(is_switchable_window(0x80028, False, layered_alpha=255, size=(762, 885)))
        # Fully transparent layered window without WS_EX_TRANSPARENT
        self.assertFalse(is_switchable_window(0x280100, False, layered_alpha=0, size=(800, 600)))
        # Tiny 1x1 non-minimized helper host
        self.assertFalse(is_switchable_window(0x100, False, size=(1, 1), iconic=False))
        # Normal Claude main window (including when minimized or bare title with WS_CAPTION) passes cleanly
        self.assertTrue(is_switchable_window(0x280100, False, win_style=0x34c70000, layered_alpha=255,
                                             size=(1200, 900), iconic=False, label=("Claude", "Claude")))
        self.assertTrue(is_switchable_window(0x280100, False, win_style=0x34c70000, layered_alpha=255,
                                             size=(219, 30), iconic=True, label=("Claude", "Chat — Claude")))
