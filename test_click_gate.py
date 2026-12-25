import unittest
from shortcuts import ClickGate, PinchActions

FPS = 27


def feed(gate, positions, start=0.):
    """positions: palm centres in camera px, one per frame; hand size 80 px."""
    t = start
    for p in positions:
        gate.step(p, 80., t)
        t += 1 / FPS
    return t - 1 / FPS


class ClickGateTests(unittest.TestCase):
    def test_still_hand_clicks(self):
        g = ClickGate()
        t = feed(g, [(300 + .4 * (i % 2), 200) for i in range(10)])
        self.assertTrue(g.allow(t))

    def test_lowering_hand_does_not_click(self):
        g = ClickGate()
        t = feed(g, [(300, 200 + 12 * i) for i in range(10)])   # falling about 4 hand sizes/s
        self.assertFalse(g.allow(t))

    def test_cooldown_after_click(self):
        g = ClickGate()
        t = feed(g, [(300, 200)] * 10)
        self.assertTrue(g.allow(t))
        t = feed(g, [(300, 200)] * 5, t + 1 / FPS)
        self.assertFalse(g.allow(t))
        t = feed(g, [(300, 200)] * 20, t + 1 / FPS)
        self.assertTrue(g.allow(t))

    def test_hand_just_appeared_does_not_click(self):
        g = ClickGate()
        g.step(None, 80., 0.)
        g.step((300, 200), 80., .04)
        self.assertFalse(g.allow(.04))

    def test_slow_cursor_nudge_then_pinch_still_clicks(self):
        g = ClickGate()
        t = feed(g, [(300 + 1.5 * i, 200) for i in range(10)])   # about 0.5 hand sizes/s
        self.assertTrue(g.allow(t))



class PinchActionTests(unittest.TestCase):
    """Frames: (pinch event, palm y in camera px). Hand size 80 px, still in x."""

    def run_frames(self, frames, warmup=10):
        gate = ClickGate()
        actions = PinchActions(gate)
        t = feed(gate, [(300, frames[0][1])] * warmup)
        out = []
        for event, y in frames:
            t += 1 / FPS
            palm = None if y is None else (300, y)
            gate.step(palm, 80., t)
            out.append(actions.step(event, palm, 80., t))
        return [o for o in out if o is not None]

    def test_quick_still_pinch_clicks_on_release(self):
        self.assertEqual(self.run_frames([("pinch", 200)] + [(None, 200)] * 4 + [("release", 200)]), ["click"])

    def test_pinch_and_move_up_scrolls_up_without_click(self):
        frames = [("pinch", 200)] + [(None, 200 - 2 * i) for i in range(1, 40)] + [("release", 122)]
        out = self.run_frames(frames)
        self.assertNotIn("click", out)
        self.assertTrue(out and all(isinstance(d, int) and d > 0 for d in out))
        # about (78 px / 80 px - start threshold) / NOTCH notches
        self.assertGreater(sum(out), 120 * 8)

    def test_move_down_scrolls_down(self):
        out = self.run_frames([("pinch", 200)] + [(None, 200 + 2 * i) for i in range(1, 30)])
        self.assertTrue(out and all(d < 0 for d in out))

    def test_hand_dropping_out_mid_pinch_never_clicks(self):
        frames = [("pinch", 200), (None, 215), (None, 240), (None, None), ("release", 300)]
        self.assertNotIn("click", self.run_frames(frames))

    def test_hand_falling_while_pinched_neither_clicks_nor_scrolls(self):
        frames = [("pinch", 200)] + [(None, 200)] * 3 + [(None, 200 + 12 * i) for i in range(1, 8)] + [("release", 296)]
        self.assertEqual(self.run_frames(frames), [])

    def test_long_still_hold_does_nothing(self):
        frames = [("pinch", 200)] + [(None, 200)] * 40 + [("release", 200)]
        self.assertEqual(self.run_frames(frames), [])


if __name__ == "__main__":
    unittest.main()
