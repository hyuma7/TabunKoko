import unittest
from math import cos, radians, sin
from engine import palm_dorsal
from shortcuts import Gestures, PalmHold, main_gesture_pose, pointer_hold_pose


def run(hold, poses, start=0., active=True, can_start=True, fps=30):
    return [hold.step(p, start + i/fps, active, can_start) for i, p in enumerate(poses)]


def make_hand_facing(side, palm_to_camera=True, roll_deg=0.):
    """Synthetic 21-landmark hand in mirrored camera coordinates."""
    # Left palm facing camera: index MCP (5) to the right (+x) of pinky MCP (17) (-x).
    # Flip x for Right hand or for back-of-hand facing camera.
    flip = 1. if (side == "Left") == palm_to_camera else -1.
    base = {0: (0., 0.), 5: (25. * flip, -45.), 9: (0., -48.), 17: (-25. * flip, -45.)}
    a = radians(roll_deg)
    ca, sa = cos(a), sin(a)
    xy = [(320., 240.)] * 21
    xyz = [(0., 0., 0.)] * 21
    for i, (x, y) in base.items():
        rx, ry = x * ca - y * sa, x * sa + y * ca
        xy[i] = (320. + rx, 240. + ry)
        xyz[i] = (rx / 1000., ry / 1000., 0.)
    return xy, xyz


class PalmHoldTests(unittest.TestCase):
    def test_press_after_held_open_palm_and_release_when_closed(self):
        hold = PalmHold()
        events = run(hold, ["open"]*20 + ["rest"]*20)
        self.assertEqual(events.index("press"), 9)      # 0.30 s at 30 fps
        self.assertEqual(events.count("release"), 1)
        self.assertEqual(events.index("release"), 31)   # 0.35 s after closing

    def test_brief_flicker_does_not_release(self):
        hold = PalmHold()
        events = run(hold, ["open"]*15 + ["missing"]*3 + ["open"]*15)
        self.assertEqual(events.count("press"), 1)
        self.assertNotIn("release", events)

    def test_short_open_palm_does_nothing(self):
        self.assertFalse(any(run(PalmHold(), ["open"]*8 + ["rest"]*10)))

    def test_not_while_paused_or_typing(self):
        self.assertFalse(any(run(PalmHold(), ["open"]*30, active=False)))
        self.assertFalse(any(run(PalmHold(), ["open"]*30, can_start=False)))

    def test_pausing_releases_at_once(self):
        hold = PalmHold()
        run(hold, ["open"]*12)
        self.assertTrue(hold.held)
        self.assertEqual(hold.step("open", 1., False), "release")

    def test_must_close_palm_before_next_press(self):
        hold = PalmHold()
        run(hold, ["open"]*12)
        self.assertEqual(hold.step("open", .5, False), "release")
        # Still open after resuming: no new press until the palm closes.
        self.assertFalse(any(run(hold, ["open"]*30, start=.6)))
        events = run(hold, ["rest"] + ["open"]*12, start=2.)
        self.assertEqual(events.count("press"), 1)

    def test_release_only_once(self):
        hold = PalmHold()
        run(hold, ["open"]*12)
        self.assertEqual(hold.release(), "release")
        self.assertIsNone(hold.release())

    def test_time_limit(self):
        hold = PalmHold()
        run(hold, ["open"]*12)
        self.assertEqual(hold.step("open", PalmHold.LIMIT + 1, True), "release")


class PalmFacingTests(unittest.TestCase):
    def test_palm_vs_back_sign_at_any_roll_for_both_hands(self):
        for side in ("Left", "Right"):
            for roll in (0, 45, -45, 90, -90, 180):
                xy, xyz = make_hand_facing(side, palm_to_camera=True, roll_deg=roll)
                self.assertLess(palm_dorsal(xy, xyz, side), -.8, msg=f"{side} palm roll={roll}")
                xy_b, xyz_b = make_hand_facing(side, palm_to_camera=False, roll_deg=roll)
                self.assertGreater(palm_dorsal(xy_b, xyz_b, side), .8, msg=f"{side} back roll={roll}")

    def test_back_of_hand_never_activates_pointer(self):
        hold = PalmHold()
        xy_back, xyz_back = make_hand_facing("Left", palm_to_camera=False, roll_deg=30)
        d_back = palm_dorsal(xy_back, xyz_back, "Left")
        poses_back = [pointer_hold_pose("open", d_back, hold.held, False) for _ in range(30)]
        self.assertFalse(any(run(hold, poses_back)))
        self.assertFalse(hold.held)
        # Edge-on also does not start pointer mode.
        self.assertEqual(pointer_hold_pose("open", 0.0, False, False), "rest")
        # Showing the palm activates normally.
        xy_palm, xyz_palm = make_hand_facing("Left", palm_to_camera=True)
        d_palm = palm_dorsal(xy_palm, xyz_palm, "Left")
        events = []
        for i in range(15):
            hp = pointer_hold_pose("open", d_palm, hold.held, False)
            events.append(hold.step(hp, 2. + i / 30, True, True))
        self.assertEqual(events.count("press"), 1)
        self.assertTrue(hold.held)

    def test_active_pointer_tolerates_edge_tilt_but_drops_on_back_flip(self):
        self.assertEqual(pointer_hold_pose("open", .15, True, False), "open")
        self.assertEqual(pointer_hold_pose("one", .10, True, False), "open")
        self.assertEqual(pointer_hold_pose("rest", .60, True, True), "open")   # pinching stays alive
        self.assertEqual(pointer_hold_pose("open", .60, True, False), "rest")  # flipped to back drops

    def test_main_hand_blocks_back_of_hand_swipes_and_two_fingers(self):
        xy_back, xyz_back = make_hand_facing("Right", palm_to_camera=False)
        d_back = palm_dorsal(xy_back, xyz_back, "Right")
        xy_palm, xyz_palm = make_hand_facing("Right", palm_to_camera=True)
        d_palm = palm_dorsal(xy_palm, xyz_palm, "Right")

        # Back of hand suppresses open/one/two gestures (and never triggers swipe or two-finger focus).
        for p in ("open", "one", "two"):
            self.assertEqual(main_gesture_pose(p, d_back), "rest")
            self.assertEqual(main_gesture_pose(p, 0.0), "rest")
            self.assertEqual(main_gesture_pose(p, d_palm), p)

        recog = Gestures()
        # Swiping right with back of hand facing camera produces no gesture.
        acts = [recog.step(main_gesture_pose("open", d_back), 200. + 25. * i, 240., 80., i / 30., False)
                for i in range(15)]
        self.assertFalse(any(acts))
        # Holding two fingers with back of hand produces no field focus.
        acts = [recog.step(main_gesture_pose("two", d_back), 320., 240., 80., 2. + i / 30., False)
                for i in range(20)]
        self.assertFalse(any(acts))
        # Holding two fingers with palm side facing camera triggers normally.
        acts = [recog.step(main_gesture_pose("two", d_palm), 320., 240., 80., 4. + i / 30., False)
                for i in range(20)]
        self.assertIn("field", acts)

    def test_palm_only_disabled_allows_back_of_hand(self):
        self.assertEqual(pointer_hold_pose("open", .90, False, False, palm_only=False), "open")
        self.assertEqual(pointer_hold_pose("open", .90, True, False, palm_only=False), "open")
        self.assertEqual(main_gesture_pose("open", .90, palm_only=False), "open")
        self.assertEqual(main_gesture_pose("two", .90, palm_only=False), "two")


if __name__ == "__main__":
    unittest.main()
