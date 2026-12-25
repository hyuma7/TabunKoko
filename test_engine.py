import unittest
from math import cos, radians, sin
from engine import Engine, Hand, Options, geometry
from assist import choose_target, correction


class GestureTests(unittest.TestCase):
    def setUp(self):
        self.engine=Engine()
        self.clock=0.0

    def feed(self, gap, n=4, x=100, face=.9):
        events = []
        for _ in range(n):
            self.clock += .033
            h = Hand((x,100), 80, face, 0., gap, (x,140), .9)
            events.extend(self.engine.step(h,self.clock,True))
        return events

    def test_pinch_drag_and_release(self):
        self.feed(.6, 12)
        self.feed(.16)
        self.assertTrue(self.engine.dragging)
        self.assertTrue(self.feed(.16, x=110))
        self.feed(.6)
        self.assertFalse(self.engine.dragging)

    def test_reacquire_requires_open_fingers(self):
        self.feed(.6, 12)
        self.feed(.12)
        self.engine.step(None, self.clock+.001, True)
        self.assertFalse(self.engine.dragging)
        self.feed(.12, 12)
        self.assertFalse(self.engine.dragging)

    def test_pinch_in_any_orientation(self):
        for score in (-.95, 0., .95):
            self.engine.reset()
            self.feed(.6, 12, face=score)
            self.feed(.12, face=score)
            self.assertTrue(self.engine.dragging)
            self.feed(.6, face=score)
            self.assertFalse(self.engine.dragging)

    def test_tracking_loss_releases_drag(self):
        self.feed(.6, 12)
        self.feed(.12)
        self.engine.step(None, self.clock+.033, True)
        self.assertFalse(self.engine.dragging)

    def test_geometry_dorsal_sign(self):
        xy=[(50,70)]*21
        xyz=[(0.,0.,0.)]*21
        for i,p in {0:(50,100),5:(75,55),17:(25,55),9:(50,55),6:(75,40),7:(75,30),8:(75,20)}.items():
            xy[i]=p
            xyz[i]=((p[0]-50)/1000,(p[1]-100)/1000,0.)
        self.assertGreater(geometry(xy,xyz,"Right").dorsal,.9)
        self.assertLess(geometry(xy,xyz,"Left").dorsal,-.9)
        mirrored_xy = [(100 - x, y) for x, y in xy]
        mirrored_xyz = [(-x, y, z) for x, y, z in xyz]
        self.assertGreater(geometry(mirrored_xy, mirrored_xyz, "Left").dorsal, .9)
        self.assertEqual(geometry([(50, y) for _, y in xy], xyz, "Right").dorsal, 0.)


def synthetic_hand(pinched, yaw=0, pitch=0, roll=0, depth_error=0.):
    """Right hand in metres (camera axes), rotated, then projected to pixels."""
    pts = {0:(0,0,0), 1:(-.025,-.015,0), 2:(-.045,-.035,0), 3:(-.055,-.055,0),
           4:(-.031,-.165,-.004) if pinched else (-.075,-.10,-.01),
           5:(-.03,-.09,0), 6:(-.032,-.13,0), 7:(-.033,-.155,0), 8:(-.034,-.175,0),
           9:(-.008,-.095,0), 10:(-.008,-.14,0), 11:(-.008,-.165,0), 12:(-.008,-.185,0),
           13:(.012,-.09,0), 14:(.013,-.13,0), 15:(.014,-.152,0), 16:(.015,-.17,0),
           17:(.03,-.08,0), 18:(.033,-.11,0), 19:(.035,-.128,0), 20:(.037,-.145,0)}
    a, b, c = (radians(v) for v in (yaw, pitch, roll))
    world = []
    for i in range(21):
        x, y, z = pts[i]
        x, z = x*cos(a) + z*sin(a), -x*sin(a) + z*cos(a)
        y, z = y*cos(b) - z*sin(b), y*sin(b) + z*cos(b)
        x, y = x*cos(c) - y*sin(c), x*sin(c) + y*cos(c)
        world.append((x, y, z))
    image = [(320 + 1400*x, 360 + 1400*y) for x, y, _ in world]
    x, y, z = world[4]
    world[4] = (x, y, z + depth_error)  # MediaPipe misjudges a hidden thumb's depth
    return image, world


class PinchAngleTests(unittest.TestCase):
    ANGLES = [(0,0,0),(40,0,0),(80,0,0),(0,45,0),(0,80,0),(45,45,0),(0,-50,0),(-60,20,30),(30,60,-20)]

    def test_open_hand_reads_open_at_any_angle(self):
        for angle in self.ANGLES:
            self.assertGreater(geometry(*synthetic_hand(False, *angle), "Right").pinch,
                               Options().pinch_up + .1, angle)

    def test_pinch_survives_depth_errors_at_any_angle(self):
        for angle in self.ANGLES:
            for error in (-.03, 0., .03):
                self.assertLess(geometry(*synthetic_hand(True, *angle, depth_error=error), "Right").pinch,
                                Options().pinch_down, (angle, error))


class ScreenTests(unittest.TestCase):
    def test_select_small_control(self):
        self.assertEqual(choose_target([(0,0,400,400,1),(90,90,20,20,.9)],(99,100)),(100,100))

    def test_bounded_snap(self):
        self.assertEqual(correction((90,100),(94,100),(100,100)),(100,100))
        self.assertEqual(correction((94,100),(90,100),(100,100)),(90,100))
        self.assertEqual(correction((90,100),(94,100),(100,100),(100,100)),(94,100))
        self.assertEqual(correction((50,100),(80,100),(90,100)),(80,100))

    def test_no_snap_when_moving_past_a_target(self):
        self.assertEqual(correction((90,100),(95,100),(95,109)),(95,100))
        self.assertEqual(correction((90,100),(96,100),(94,100)),(96,100))


if __name__=="__main__":
    unittest.main()
