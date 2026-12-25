"""Tests for sideways / edge-on right-hand gestures, HandTracker, and pinch brake."""
import math
from types import SimpleNamespace as NS
import unittest
from shortcuts import (SideCheck, DistanceGate, FaceGuard, Gestures, HandTracker, MotionWake,
                       Pinch, finger_pose, in_ignore_zones, load_ignore_zones,
                       load_settings, pinch_brake, save_ignore_zones, save_settings, vk_label)


def make_hand_landmarks(ext_3d, ext_2d=None, offset_x=0.7, offset_y=0.5):
    """Build 21 world + image landmarks where each finger (index..little) can
    independently be extended or curled in 3D and 2D."""
    ext_2d = ext_3d if ext_2d is None else ext_2d
    world = [(0., 0., 0.)] * 21
    image = [(offset_x * 640, offset_y * 480)] * 21
    # Thumb
    for i, (dx, dy) in enumerate(((0.03, -0.02), (0.05, -0.04), (0.06, -0.06), (0.07, -0.08)), start=1):
        world[i] = (dx, dy, 0.)
        image[i] = (offset_x * 640 + dx * 800, offset_y * 480 + dy * 800)
    # Four fingers (MCP=5,9,13,17)
    for fi, base in enumerate((5, 9, 13, 17)):
        mx = (fi - 1.5) * 0.02
        my = -0.09
        world[base] = (mx, my, 0.)
        image[base] = (offset_x * 640 + mx * 800, offset_y * 480 + my * 800)
        if ext_3d[fi]:
            world[base + 1] = (mx, my - 0.035, 0.)
            world[base + 2] = (mx, my - 0.06, 0.)
            world[base + 3] = (mx, my - 0.085, 0.)
        else:
            # Bent/curled in 3D (e.g. severe depth error or curled finger)
            world[base + 1] = (mx, my - 0.035, 0.04)
            world[base + 2] = (mx, my - 0.01, -0.03)
            world[base + 3] = (mx, my + 0.02, -0.05)
        if ext_2d[fi]:
            image[base + 1] = (offset_x * 640 + mx * 800, offset_y * 480 + (my - 0.035) * 800)
            image[base + 2] = (offset_x * 640 + mx * 800, offset_y * 480 + (my - 0.06) * 800)
            image[base + 3] = (offset_x * 640 + mx * 800, offset_y * 480 + (my - 0.085) * 800)
        else:
            image[base + 1] = (offset_x * 640 + mx * 800, offset_y * 480 + (my - 0.025) * 800)
            image[base + 2] = (offset_x * 640 + mx * 800, offset_y * 480 + (my + 0.005) * 800)
            image[base + 3] = (offset_x * 640 + mx * 800, offset_y * 480 + (my + 0.03) * 800)
    return world, image


def fake_found(entries):
    """entries: list of (label, score, cx_norm, cy_norm)."""
    handedness, images, worlds = [], [], []
    for label, score, cx, cy in entries:
        handedness.append(NS(classification=[NS(label=label, score=score)]))
        lm = [NS(x=cx, y=cy, z=0.) for _ in range(21)]
        lm[0] = NS(x=cx, y=cy + 0.08, z=0.)
        lm[9] = NS(x=cx, y=cy - 0.04, z=0.)
        lm[5] = NS(x=cx - 0.04, y=cy - 0.03, z=0.)
        lm[17] = NS(x=cx + 0.04, y=cy - 0.03, z=0.)
        images.append(NS(landmark=lm))
        worlds.append(NS(landmark=lm))
    return NS(multi_handedness=handedness, multi_hand_landmarks=images, multi_hand_world_landmarks=worlds)


class SidewaysPoseTests(unittest.TestCase):
    def test_edge_on_3d_noise_rescued_by_2d_straightness(self):
        # 3D depth noise bends fingers, but 2D projection is straight (edge-on hand).
        world, image = make_hand_landmarks(ext_3d=(False, False, False, False),
                                           ext_2d=(True, True, True, True))
        self.assertEqual(finger_pose(world), "rest")
        self.assertEqual(finger_pose(world, image), "open")

        world2, image2 = make_hand_landmarks(ext_3d=(False, False, False, False),
                                             ext_2d=(True, True, False, False))
        self.assertEqual(finger_pose(world2, image2), "two")

    def test_curled_hand_remains_rest(self):
        world, image = make_hand_landmarks(ext_3d=(False, False, False, False),
                                           ext_2d=(False, False, False, False))
        self.assertEqual(finger_pose(world, image), "rest")


class HandTrackerTests(unittest.TestCase):
    def test_sideways_confidence_drop_and_brief_flip_stay_locked(self):
        tr = HandTracker()
        # Start with clear right hand on right side of mirrored frame
        res = tr.assign(fake_found([("Right", 0.92, 0.72, 0.5)]), 0.0)
        self.assertIsNotNone(res["Right"])
        # Turn sideways: confidence drops below 0.70 -> still Right
        res = tr.assign(fake_found([("Right", 0.54, 0.74, 0.5)]), 0.04)
        self.assertIsNotNone(res["Right"])
        # Turn edge-on: MediaPipe briefly mislabels as Left with low confidence -> continuity keeps Right!
        res = tr.assign(fake_found([("Left", 0.60, 0.76, 0.5)]), 0.08)
        self.assertIsNotNone(res["Right"])
        self.assertIsNone(res["Left"])

    def test_two_hands_same_label_disambiguated(self):
        tr = HandTracker()
        # Both hands mislabeled "Left", right hand is at x=0.75, left at x=0.25
        res = tr.assign(fake_found([("Left", 0.85, 0.25, 0.5), ("Left", 0.55, 0.75, 0.5)]), 0.0)
        self.assertIsNotNone(res["Right"])
        self.assertIsNotNone(res["Left"])
        self.assertGreater(res["Right"][0].landmark[0].x, res["Left"][0].landmark[0].x)


class SideCheckTests(unittest.TestCase):
    """Confidence values are from a recording: a left hand drinking from a can, and right-hand swipes."""

    @staticmethod
    def play(scores, action_at, dt=1 / 58):
        check, out = SideCheck(), []
        for i, conf in enumerate(scores):
            check.see(conf, i * dt)
            got = check.gate("left" if i == action_at else None, i * dt)
            if got:
                out.append((got, i - action_at))
        return out

    def test_other_hand_holding_a_can_does_not_swipe(self):
        can = [.52, .50, .82, .80, .61, .72, .59, .76, .63, .86, .84] + [.8] * 20
        self.assertEqual(self.play(can, 10), [])
        can = [.97, .94, .91, .94, .96, .96, .94, .91, .94, .95, .94, .92] + [.93] * 20
        self.assertEqual(self.play(can, 11), [])

    def test_real_swipe_passes_at_once_or_after_a_blink(self):
        steady = [.98] * 20
        self.assertEqual(self.play(steady, 10), [("left", 0)])
        entering = [.82, .92, .83, .65, .90, .97, .98, .94, .98] + [.99] * 12
        got = self.play(entering, 8)
        self.assertEqual([a for a, _ in got], ["left"])
        self.assertLessEqual(got[0][1], 5)      # frames, under .1 s

    def test_trusted_hand_stays_quick_when_it_turns_edge_on(self):
        self.assertEqual(self.play([.98] * 10 + [.6] * 20, 25), [("left", 0)])

    def test_trust_ends_when_the_hand_leaves_or_turns_out_to_be_the_other(self):
        check = SideCheck()
        for i in range(10):
            check.see(.99, i / 58)
        self.assertTrue(check.sure(.17))
        self.assertFalse(check.sure(2.))
        check.see(.7, 2.)
        self.assertFalse(check.sure(2.))
        for i in range(20):
            check.see(.99 if i < 8 else .1, 3 + i / 58)
        self.assertFalse(check.sure(3 + 19 / 58))

    def test_tracker_reports_confidence_for_the_assigned_side(self):
        tr = HandTracker()
        tr.assign(fake_found([("Right", 0.97, 0.72, 0.5)]), 0.0)
        self.assertAlmostEqual(tr.conf["Right"], .97)
        tr.assign(fake_found([("Left", 0.60, 0.74, 0.5)]), 0.04)   # kept as Right by continuity
        self.assertAlmostEqual(tr.conf["Right"], .40)


class SidewaysGestureTests(unittest.TestCase):
    def test_swipe_survives_edge_on_pose_flicker(self):
        g = Gestures()
        seq = [("open", 100), ("two", 116), ("one", 132), ("open", 148)]
        events = [g.step(p, x, 100, 80, t / 30, palm_xy=(x, 100)) for t, (p, x) in enumerate(seq)]
        self.assertEqual(events.count("right"), 1)

    def test_swipe_survives_single_missing_frame(self):
        g = Gestures()
        seq = [("open", 100), ("open", 115), ("missing", 0), ("open", 135), ("open", 150)]
        events = [
            g.step(p, x, 100, 80, t / 30, palm_xy=None if p == "missing" else (x, 100))
            for t, (p, x) in enumerate(seq)
        ]
        self.assertEqual(events.count("right"), 1)

    def test_tilted_hand_diagonal_swipe_triggers_and_vertical_lift_does_not(self):
        g = Gestures()
        # Hand tilted sideways (fingers pointing right-up), diagonal swipe along perpendicular axis
        events = [
            g.step("open", 100 + 7 * t, 100 + 13 * t, 80, t / 30,
                   palm_xy=(100 + 7 * t, 100 + 13 * t), hand_axis=(0.85, -0.52))
            for t in range(5)
        ]
        self.assertEqual(events.count("right"), 1)

        # Pure vertical hand lift/drop (dx=0) must never trigger a swipe
        g2 = Gestures()
        events2 = [
            g2.step("open", 100, 200 - 20 * t, 80, t / 30,
                    palm_xy=(100, 200 - 20 * t), hand_axis=(1.0, 0.0))
            for t in range(6)
        ]
        self.assertFalse(any(events2))

    def test_moving_two_finger_resets_field_timer_still_fires(self):
        g = Gestures()
        # Slowly drifting back and forth prevents accidental field focus
        events = [
            g.step("two", 100 + (22 if (t // 4) % 2 else 0), 100, 80, t / 30,
                   palm_xy=(100 + (22 if (t // 4) % 2 else 0), 100))
            for t in range(25)
        ]
        self.assertNotIn("field", events)
        # Holding still fires field focus once
        g2 = Gestures()
        events2 = [g2.step("two", 100, 100, 80, t / 30, palm_xy=(100, 100)) for t in range(20)]
        self.assertEqual(events2.count("field"), 1)

    def test_pinch_brake_smooth_curve(self):
        self.assertEqual(pinch_brake(None), 1.)
        self.assertEqual(pinch_brake(0.60), 1.)
        self.assertGreater(pinch_brake(0.36), 0.)
        self.assertLess(pinch_brake(0.36), 1.)
        self.assertEqual(pinch_brake(Pinch.DOWN), 0.)
        self.assertEqual(pinch_brake(0.15), 0.)

    def test_distance_gate_rejects_far_hands_with_hysteresis(self):
        g = DistanceGate()
        # Far away across the room (28 px palm on 640px cam) -> rejected
        self.assertFalse(g.check(28., 640, 48.))
        # Seated at desk (70 px palm) -> accepted
        self.assertTrue(g.check(70., 640, 48.))
        # Leaning back slightly into hysteresis band (43 px > 48*0.85=40.8) -> stays accepted
        self.assertTrue(g.check(43., 640, 48.))
        # Standing up / walking away (35 px < 40.8) -> rejected
        self.assertFalse(g.check(35., 640, 48.))
        # Resolution independent (1280px cam needs 2x pixels)
        self.assertFalse(g.check(60., 1280, 48.))
        self.assertTrue(g.check(110., 1280, 48.))
        # Off (min_px=0) allows any distance
        self.assertTrue(g.check(18., 640, 0.))

    def test_face_guard_blocks_scratching_and_holds_exit_grace(self):
        fg = FaceGuard()
        fg.update((0.35, 0.15, 0.65, 0.50), now=1.0)
        # Hand near keyboard (below face) is allowed
        self.assertFalse(fg.near_face("Right", [(0.75, 0.80)], now=1.1))
        # Hand scratching cheek / chin inside padded box is blocked
        self.assertTrue(fg.near_face("Right", [(0.45, 0.35)], now=1.2))
        # Brief grace period while lowering hand back down prevents stray swipes
        self.assertTrue(fg.near_face("Right", [(0.75, 0.70)], now=1.4))
        # After grace period expires, gestures resume cleanly
        self.assertFalse(fg.near_face("Right", [(0.75, 0.80)], now=1.7))
        # Cached face box survives temporary occlusion while scratching (< TTL)
        self.assertTrue(fg.near_face("Left", [(0.50, 0.25)], now=3.0))
        # After TTL without seeing face, box expires
        self.assertIsNone(fg.active_box(now=4.0))

    def test_motion_wake_triggers_on_hand_entry_and_stays_quiet_on_noise(self):
        import numpy as np
        mw = MotionWake()
        base = np.full((48, 64), 120, dtype=np.uint8)
        self.assertTrue(mw.moved(base))            # first frame initializes
        # Tiny camera noise (+/- 4 gray levels) stays asleep
        noisy = np.clip(base.astype(int) + 4, 0, 255).astype(np.uint8)
        self.assertFalse(mw.moved(noisy))
        # Hand entering a corner (~4% of pixels changed by > 18) wakes immediately!
        hand_in = base.copy()
        hand_in[36:48, 50:64] = 200
        self.assertTrue(mw.moved(hand_in))

    def test_left_windup_before_right_swipe_fires_right_not_left(self):
        g = Gestures()
        # Slow left wind-up (300 -> 266 over 0.30 s), then crisp right swipe (266 -> 320)
        xs = [300, 296, 292, 288, 284, 280, 276, 272, 269, 266, 282, 300, 320]
        events = [g.step("open", x, 200, 80, i / 30, palm_xy=(x, 200)) for i, x in enumerate(xs)]
        self.assertNotIn("left", events)
        self.assertEqual(events.count("right"), 1)

    def test_reversing_stroke_never_fires_old_direction(self):
        g = Gestures()
        # Starts at 300, dips left to 250 slowly, then begins moving right (250 -> 265)
        xs = [300, 290, 280, 270, 260, 250, 258, 265]
        events = [g.step("open", x, 200, 80, i / 15, palm_xy=(x, 200)) for i, x in enumerate(xs)]
        self.assertNotIn("left", events)

    def test_raising_hand_arc_from_desk_does_not_misfire_before_right_swipe(self):
        g = Gestures()
        # Hand absent off-camera for 0.15 s, then raised up-and-left into view (0.00..0.16 s),
        # then swipes crisply to the right.
        events = []
        t = 0.0
        for _ in range(5):
            events.append(g.step("missing", 0, 0, 80, t))
            t += 1 / 30
        # Raising arc moving up-left: dx=-60, dy=-100 over 5 frames (0.16 s)
        for i in range(6):
            x, y = 480 - 12 * i, 420 - 20 * i
            events.append(g.step("open", x, y, 80, t, palm_xy=(x, y)))
            t += 1 / 30
        # Now crisp rightward swipe
        for i in range(1, 5):
            x, y = 420 + 18 * i, 320
            events.append(g.step("open", x, y, 80, t, palm_xy=(x, y)))
            t += 1 / 30
        self.assertNotIn("left", events)
        self.assertEqual(events.count("right"), 1)

    def test_quick_raise_and_immediate_horizontal_swipe_fires_without_waiting(self):
        g = Gestures()
        events = []
        t = 0.0
        for _ in range(5):
            events.append(g.step("missing", 0, 0, 80, t))
            t += 1 / 30
        # Brief 2-frame lift, then immediate flat right swipe all within 0.14 s (< ENTRY_ARM_DELAY!)
        seq = [(400, 380), (402, 330), (428, 328), (456, 327), (484, 326)]
        for x, y in seq:
            events.append(g.step("open", x, y, 80, t, palm_xy=(x, y)))
            t += 1 / 30
        self.assertEqual(events.count("right"), 1)
        self.assertNotIn("left", events)

    def test_fast_left_wrist_flick_during_entry_and_from_rest_frame(self):
        # Pattern 1 (from real log Ep 37): close hand (palm~105) flicks left on entry (dx=-41, dy=+5)
        g = Gestures()
        t = 0.0
        for _ in range(5):
            g.step("missing", 0, 0, 80, t)
            t += 1 / 30
        ev1 = []
        for x, y, tx, ty, p in (
            (278.6, 428.9, 188.1, 337.6, 84.0),
            (260.4, 421.1, 166.3, 341.3, 94.5),
            (256.9, 421.2, 147.3, 342.5, 105.7),
        ):
            ev1.append(g.step("open", x, y, p, t, palm_xy=(x, y), tip_xy=(tx, ty)))
            t += 0.039
        self.assertEqual(ev1.count("left"), 1)

        # Pattern 2 (from real log Ep 38): swipe starts while fingers are still unfolding ("rest" -> "open")
        g2 = Gestures()
        t = 0.0
        for _ in range(5):
            g2.step("missing", 0, 0, 80, t)
            t += 1 / 30
        seq = [
            ("rest", 279.5, 410.0, 197.9, 366.7, 98.6),
            ("open", 263.3, 412.5, 165.6, 327.2, 106.6),
            ("open", 264.3, 416.1, 159.1, 335.2, 105.3),
            ("open", 267.1, 425.4, 154.8, 342.9, 101.8),
            ("open", 269.6, 433.1, 151.6, 350.8, 99.1),
            ("open", 275.2, 438.9, 152.3, 360.0, 97.2),
        ]
        ev2 = []
        for pose, x, y, tx, ty, p in seq:
            ev2.append(g2.step(pose, x, y, p, t, palm_xy=(x, y), tip_xy=(tx, ty)))
            t += 0.033
        self.assertEqual(ev2.count("left"), 1)

    def test_ultra_fast_one_frame_flick_confirms_on_arrival(self):
        g = Gestures()
        # Entire fast swipe completes between frame 1 and frame 2 (no midpoint!),
        # then stays at destination on frame 3 -> confirmed right swipe.
        xs = [200, 202, 295, 294]
        events = [g.step("open", x, 200, 80, i / 30, palm_xy=(x, 200)) for i, x in enumerate(xs)]
        self.assertEqual(events.count("right"), 1)

    def test_motion_blurred_fast_swipe_survives_missing_or_rest_frame(self):
        for blur_pose in ("missing", "rest"):
            g = Gestures()
            seq = [("open", 200), (blur_pose, 240), ("open", 295), ("open", 293)]
            events = [
                g.step(p, x, 200, 80, i / 30, palm_xy=None if p == "missing" else (x, 200))
                for i, (p, x) in enumerate(seq)
            ]
            self.assertEqual(events.count("right"), 1, blur_pose)

    def test_open_hand_wrist_rotation_triggers_when_palm_barely_moves(self):
        g = Gestures()
        # Wrist pivots in place: palm moves only 9 px (way below threshold),
        # while the extended index fingertip swings 60 px right.
        events = [
            g.step("open", 300 + 2 * i, 260, 80, i / 30,
                   palm_xy=(300 + 2 * i, 260), tip_xy=(300 + 15 * i, 150))
            for i in range(5)
        ]
        self.assertEqual(events.count("right"), 1)

    def test_ignore_zones_match_and_persist(self):
        import os, tempfile
        zones = [(0.0, 0.45, 0.28, 0.78)]  # e.g. side laptop keyboard on the left
        self.assertTrue(in_ignore_zones(0.14, 0.60, zones))
        self.assertFalse(in_ignore_zones(0.45, 0.80, zones))  # main desk swipe area stays active
        self.assertFalse(in_ignore_zones(0.14, 0.60, []))
        path = os.path.join(tempfile.mkdtemp(), "zones.json")
        save_ignore_zones(zones, path)
        self.assertEqual(load_ignore_zones(path), zones)

    def test_settings_save_load_and_sanitize_bad_values(self):
        import json, os, tempfile
        path = os.path.join(tempfile.mkdtemp(), "settings.json")
        # Missing file returns defaults safely (swipe defaults on, pointer hand defaults off, hotkey defaults Right Alt, lang auto)
        from i18n import resolve_lang, tr
        d = load_settings(path)
        self.assertEqual(d["side"], "Right")
        self.assertTrue(d["swipe_on"])
        self.assertFalse(d["pointer_hand_on"])
        self.assertTrue(d["click_hints_on"])
        self.assertEqual(d["hint_vk"], 0xA5)
        self.assertEqual(d["lang"], "auto")
        self.assertIn(resolve_lang("auto"), ("en", "ja"))
        self.assertEqual(resolve_lang("en"), "en")
        self.assertEqual(resolve_lang("ja"), "ja")
        self.assertEqual(tr("en", "st_gaze_ok"), "Ready")
        self.assertEqual(tr("ja", "st_gaze_ok"), "準備OK")
        self.assertEqual(vk_label(0xA5), "Right Alt")
        self.assertEqual(vk_label(0xA3), "Right Ctrl")
        self.assertEqual(vk_label(0x73), "F4")
        # Valid settings round-trip cleanly (including swipe_on=False, lang="ja", and custom hotkey)
        custom = dict(d, side="Left", swipe_on=False, pointer_hand_on=True, spatial_switch_on=True,
                      show_video_on=True, palm_only_on=True, hint_vk=0xA3, pointer_speed=1.4,
                      range_name="Near", lang="ja")
        save_settings(custom, path)
        self.assertEqual(load_settings(path), custom)
        # Out-of-range / reserved / IME-virtual hotkeys (like 0x19 VK_KANJI) & bogus values fall back safely
        from shortcuts import BINDABLE_VKS
        self.assertNotIn(0x19, BINDABLE_VKS)
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"side": "Foot", "pointer_speed": 9.9, "range_name": "Mars",
                       "show_video_on": "yes", "hint_vk": 0x19, "lang": "klingon"}, f)
        sanitized = load_settings(path)
        self.assertEqual(sanitized["side"], "Right")
        self.assertEqual(sanitized["pointer_speed"], 2.0)
        self.assertEqual(sanitized["range_name"], "Desk")
        self.assertEqual(sanitized["min_palm_px"], 48)
        self.assertEqual(sanitized["hint_vk"], 0xA5)
        # Custom slider min_palm_px round-trips and clamps cleanly
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"min_palm_px": 74}, f)
        self.assertEqual(load_settings(path)["min_palm_px"], 74)
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"min_palm_px": 250}, f)
        self.assertEqual(load_settings(path)["min_palm_px"], 100)
        # Legacy range_name-only file migrates min_palm_px automatically
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"range_name": "Near"}, f)
        self.assertEqual(load_settings(path)["min_palm_px"], 64)
        self.assertEqual(sanitized["lang"], "auto")
        self.assertFalse(sanitized["show_video_on"])

    def test_configure_camera_prefers_1080p60_and_falls_back_when_throttled(self):
        import numpy as np
        from shortcuts import configure_camera

        class FakeCV2:
            CAP_PROP_BUFFERSIZE = 38
            CAP_PROP_FOURCC = 6
            CAP_PROP_FPS = 5
            @staticmethod
            def VideoWriter_fourcc(*chars):
                return 0x47504A4D

        class FakeCap:
            def __init__(self, modes):
                self.modes = modes
                self.w, self.h, self.fps = 640, 480, 30
                self.now = 0.0
            def set(self, prop, val):
                if prop == 3:
                    self.w = int(val)
                elif prop == 4:
                    self.h = int(val)
                elif prop == FakeCV2.CAP_PROP_FPS:
                    self.fps = int(val)
            def read(self):
                aw, ah, dt = self.modes[(self.w, self.h)]
                self.now += dt
                return True, np.zeros((ah, aw, 3), np.uint8)

        # Case 1: camera supports 1080p @ 60fps
        cap60 = FakeCap({(1920, 1080): (1920, 1080, 1 / 60), (640, 480): (640, 480, 1 / 30)})
        w, h, fps = configure_camera(cap60, FakeCV2, clock=lambda: cap60.now)
        self.assertEqual((w, h), (1920, 1080))
        self.assertGreaterEqual(fps, 55)

        # Case 2: 1080p throttled to 10fps YUY2 -> gracefully falls back to 720p @ 60fps
        cap720 = FakeCap({(1920, 1080): (1920, 1080, 0.10), (1280, 720): (1280, 720, 1 / 60)})
        w, h, fps = configure_camera(cap720, FakeCV2, clock=lambda: cap720.now)
        self.assertEqual((w, h), (1280, 720))
        self.assertGreaterEqual(fps, 55)

        # Case 3: both HD modes too slow -> falls back to 640x480
        cap480 = FakeCap({(1920, 1080): (1920, 1080, 0.12), (1280, 720): (1280, 720, 0.10), (640, 480): (640, 480, 1 / 30)})
        w, h, fps = configure_camera(cap480, FakeCV2, clock=lambda: cap480.now)
        self.assertEqual((w, h), (640, 480))

        # Case 4: explicit 480p preference skips HD probes cleanly
        w, h, fps = configure_camera(cap60, FakeCV2, clock=lambda: cap60.now, pref="480p")
        self.assertEqual((w, h), (640, 480))

        # Case 5: LatestFrameGrabber returns freshest frame without stalling
        from shortcuts import LatestFrameGrabber
        class FastCap:
            def __init__(self): self.n = 0
            def read(self):
                self.n += 1
                return True, np.full((10, 10, 3), self.n % 255, np.uint8)
            def release(self): pass
        g = LatestFrameGrabber(FastCap())
        ok, f1 = g.read(timeout=1.0)
        ok2, f2 = g.read(timeout=1.0)
        g.release()
        self.assertTrue(ok and ok2 and f1 is not None and f2 is not None)

    def test_diag_logger_and_gesture_rejection_reasons(self):
        import json, os, tempfile
        from diag_log import DiagLogger
        path = os.path.join(tempfile.mkdtemp(), "gesture_log.jsonl")
        log = DiagLogger(path=path, enabled=True)
        log.log(ev="frame", pose="open", dx=42)
        with open(path, encoding="utf-8") as f:
            lines = [json.loads(ln) for ln in f if ln.strip()]
        self.assertEqual(lines[-1]["dx"], 42)
        log.clear()
        log.close()
        with open(path, encoding="utf-8") as f:
            after = [json.loads(ln) for ln in f if ln.strip()]
        self.assertEqual([r["ev"] for r in after], ["log_clear"])
        # Verify Gestures reports rejection reason on upward raising arc
        g = Gestures()
        t = 0.0
        for _ in range(5):
            g.step("missing", 0, 0, 80, t)
            t += 1 / 30
        last_diag = {}
        for i in range(5):
            last_diag = {}
            x, y = 480 - 12 * i, 420 - 20 * i
            g.step("open", x, y, 80, t, palm_xy=(x, y), diag=last_diag)
            t += 1 / 30
        self.assertEqual(last_diag.get("why"), "entry_up")

    def test_distance_gate_invariant_across_4_3_and_16_9_resolutions(self):
        from shortcuts import DistanceGate
        # Same physical hand spanning 15% of sensor height should pass Near (64px) identically
        # on 4:3 640x480 (72px), 16:9 640x360 (54px), 720p (108px), and 1080p (162px).
        for w, h in ((640, 480), (640, 360), (1280, 720), (1920, 1080)):
            dg = DistanceGate()
            self.assertTrue(dg.check(0.15 * h, w, 64.0, h), f"failed pass for {w}x{h}")
            dg2 = DistanceGate()
            self.assertFalse(dg2.check(0.10 * h, w, 64.0, h), f"failed reject for {w}x{h}")

    def test_hand_raise_palm_centroid_shift_does_not_fire_without_tip_travel(self):
        # Exact logged raise trajectory (#669 / #1258): palm shifts +23px right as
        # the hand unfolds from the bottom edge, while fingertip rises upward (+8px, -14px).
        g = Gestures()
        t = 0.0
        for _ in range(6):
            g.step("missing", 0, 0, 50, t)
            t += 1 / 60
        frames = [
            ((256.4, 308.7), (194.5, 274.9), 53.7, 0.000),
            ((260.7, 315.0), (194.7, 278.5), 52.6, 0.015),
            ((267.6, 313.0), (199.0, 267.7), 53.7, 0.031),
            ((279.7, 319.2), (202.8, 260.8), 50.1, 0.062),
        ]
        acts = []
        for pxy, txy, sz, dt in frames:
            acts.append(g.step("open", pxy[0], pxy[1], sz, t + dt, palm_xy=pxy, tip_xy=txy))
        self.assertEqual(acts, [None, None, None, None])

        # Meanwhile, a real fast swipe immediately on entry where fingertip also moves
        # horizontally still fires without waiting.
        g2 = Gestures()
        t = 0.0
        for _ in range(6):
            g2.step("missing", 0, 0, 60, t)
            t += 1 / 60
        real_frames = [
            ((310.0, 280.0), (260.0, 220.0), 60.0, 0.000),
            ((302.0, 280.0), (242.0, 221.0), 60.0, 0.020),
            ((292.0, 281.0), (218.0, 222.0), 60.0, 0.045),
            ((282.0, 282.0), (195.0, 224.0), 60.0, 0.068),
        ]
        real_acts = [g2.step("open", pxy[0], pxy[1], sz, t + dt, palm_xy=pxy, tip_xy=txy)
                     for pxy, txy, sz, dt in real_frames]
        self.assertIn("left", real_acts)

    def test_zone_mode_palm_only_and_steep_upward_lift_rejected(self):
        from shortcuts import effective_palm_only, zone_blocks_hand
        # Block mode ignores hands inside zone; Palm mode enforces palm-side only inside zone
        self.assertTrue(zone_blocks_hand(True, "block"))
        self.assertFalse(zone_blocks_hand(True, "palm"))
        self.assertFalse(effective_palm_only(False, False, "palm"))
        self.assertTrue(effective_palm_only(False, True, "palm"))
        self.assertTrue(effective_palm_only(True, False, "block"))

        # Steep 47-deg upward lift (dx=+22, dy=-23.5) after hand is already up must NOT fire
        g = Gestures()
        t = 0.0
        for _ in range(12):
            g.step("open", 260, 220, 56, t, palm_xy=(260, 220), tip_xy=(250, 180))
            t += 1 / 60
        acts = []
        for i in range(1, 6):
            px, py = 260 + 2.7 * i, 220 - 3.7 * i
            tx, ty = 250 + 4.4 * i, 180 - 4.7 * i
            acts.append(g.step("open", px, py, 56, t, palm_xy=(px, py), tip_xy=(tx, ty)))
            t += 1 / 60
        self.assertEqual(acts, [None] * 5)


if __name__ == "__main__":
    unittest.main()
