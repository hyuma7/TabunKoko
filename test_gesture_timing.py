import unittest
from shortcuts import Gestures

class GestureTimingTests(unittest.TestCase):
    def test_fast_swipe(self):
        g=Gestures()
        events=[g.step("open", x, 0, 80, t/30) for t,x in enumerate((0,14,30,45))]
        self.assertEqual(events,[None,None,"right",None])

    def test_one_bad_frame(self):
        g=Gestures()
        self.assertFalse(any(g.step("one",x,0,80,t/30) for t,x in enumerate((0,0,30,0,0,0))))

    def test_pose_transition(self):
        g=Gestures()
        self.assertFalse(any(g.step(p,x,0,80,t/30) for t,(p,x) in enumerate(
            [("one",10),("one",14),("open",50),("open",51),("open",51)])))

    def test_hold_survives_one_missing_frame(self):
        g=Gestures()
        events=[g.step("missing" if t==7 else "two",0,0,80,t/30) for t in range(30)]
        self.assertEqual(events.count("field"),1)
        self.assertEqual(events.index("field"),11)
