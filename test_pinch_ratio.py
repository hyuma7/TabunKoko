import math
import unittest
from types import SimpleNamespace as Point
from shortcuts import ClickGate, Pinch, is_fist, pinch_ratio
from test_engine import synthetic_hand

ANGLES = [(0,0,0),(40,0,0),(80,0,0),(0,45,0),(0,80,0),(45,45,0),(0,-50,0),(-60,20,30),(30,60,-20)]


def landmarks(pinched, angle, depth_error=0.):
    """MediaPipe-shaped landmarks: image in 0..1 of a 640x480 frame, world in metres."""
    image, world = synthetic_hand(pinched, *angle, depth_error=depth_error)
    return ([Point(x=x / 640, y=y / 480, z=0.) for x, y in image],
            [Point(x=x, y=y, z=z) for x, y, z in world])


class PinchRatioTests(unittest.TestCase):
    def test_open_hand_never_clicks(self):
        for angle in ANGLES:
            self.assertGreater(pinch_ratio(*landmarks(False, angle), 640, 480), Pinch.UP + .1, angle)

    def test_pinch_clicks_and_holds_despite_thumb_depth_errors(self):
        for angle in ANGLES:
            for error in (-.03, 0., .03):
                self.assertLess(pinch_ratio(*landmarks(True, angle, error), 640, 480), Pinch.DOWN, (angle, error))

    def test_click_reported_once_per_pinch(self):
        pinch = Pinch()
        open_, closed = (pinch_ratio(*landmarks(p, (30, 40, 0)), 640, 480) for p in (False, True))
        events = [pinch.step(r) for r in [open_]*3 + [closed]*4 + [open_]*3 + [closed]*3]
        self.assertEqual(events.count("pinch"), 2)

    def test_single_frame_jitter_spike_does_not_drop_pinch(self):
        p = Pinch()
        # Brief 1-frame spike to 0.31 mid-pinch should not cancel the pinch
        events = [p.step(r) for r in (.65, .60, .24, .31, .23)]
        self.assertEqual(events.count("pinch"), 1)

    def test_adaptive_soft_pinch_for_angled_hand(self):
        p = Pinch()
        # Open baseline ~0.62, then sideways pinch bottoms out at 0.30 for 3 steady frames
        events = [p.step(r) for r in (.62, .62, .62, .30, .30, .30)]
        self.assertEqual(events.count("pinch"), 1)

    def test_closed_fist_does_not_fire_phantom_pinch(self):
        p = Pinch()
        events = [p.step(r, fist=True) for r in (.60, .20, .18, .18)]
        self.assertEqual(events.count("pinch"), 0)

    def test_jittery_still_hand_passes_click_gate(self):
        g = ClickGate()
        # 4 px back-and-forth landmark jitter on 60 px palm should cancel out
        for i in range(8):
            g.step((300 + (4 if i % 2 else -4), 200), 60., i / 30)
        self.assertTrue(g.still())

    def test_is_fist_distinguishes_open_and_curled_fingers(self):
        _, world_open = synthetic_hand(False)
        self.assertFalse(is_fist(world_open))
        # Curling middle/ring/little while index stays out to pinch is NOT a fist
        curled_pinch = list(world_open)
        for base in (9, 13, 17):
            curled_pinch[base + 3] = (0., -.06, 0.)
        self.assertFalse(is_fist(curled_pinch))
        # Tightly tucking ALL four fingers (including index) IS a fist
        fist = list(curled_pinch)
        fist[8] = (0., -.06, 0.)
        self.assertTrue(is_fist(fist))

    def test_click_gate_still_works_during_low_fps_dip(self):
        g = ClickGate()
        # Even at 8 FPS (0.125 s per frame), a still hand stays allowed!
        for i in range(5):
            g.step((300., 200.), 80., i * .125)
        self.assertTrue(g.still())
        self.assertTrue(g.allow(0.5))


if __name__ == "__main__":
    unittest.main()
