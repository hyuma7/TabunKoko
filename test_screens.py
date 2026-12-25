import copy
import math
import os
import tempfile
import unittest
import numpy as np
import gaze
import screens
from screens import Screen
from shortcuts import CALIBRATION, park_cursor_pos, screens_in_use


def screen(ident, rect, primary=False, scale=1.):
    return Screen(ident, rect, rect, primary, scale)


MAIN = screen("main", (0, 0, 1920, 1080), True)
LEFT = screen("left", (-1920, 0, 0, 1080))
SMALL = screen("small", (1920, 200, 3200, 920))


class Desk:
    """A user in front of real monitors: where they look -> what the camera measures."""

    def __init__(self, seed=1):
        self.rng = np.random.default_rng(seed)
        # Lower-left origin of the panel (m, camera at 0,0,0; x right, y down, z towards the user), and its x axis.
        s = math.radians(25)
        self.panels = {"main": ((-.27, .02, 0.), (.54, 0., 0.), .30),
                       "left": ((-.28 - .54 * math.cos(s), .02, .54 * math.sin(s)), (.54 * math.cos(s), 0., -.54 * math.sin(s)), .30)}

    def look(self, scr, x, y, n=9, noise=.012, eye=(0., .05, .60)):
        corner, axis, height = self.panels[scr.id]
        u, v = (x - scr.rect[0]) / (scr.rect[2] - scr.rect[0]), (y - scr.rect[1]) / (scr.rect[3] - scr.rect[1])
        point = np.array(corner) + u * np.array(axis) + np.array([0., v * height, 0.])
        rows = np.zeros((n, 12))
        for row in rows:
            e = np.array(eye) + self.rng.normal(0, .003, 3)
            tan = (point - e)[:2] / (e[2] - point[2]) + self.rng.normal(0, noise / .6, 2)
            row[:2] = e[:2] + e[2] * tan
            row[2:4], row[6:9] = tan, e
        return rows

    def calibrate(self, scr):
        left, top, right, bottom = scr.rect
        dots = [(left + x * (right - left), top + y * (bottom - top)) for x, y in CALIBRATION]
        rows = [self.look(scr, *d) for d in dots]
        return scr.id, scr.rect, np.vstack(rows), np.vstack([np.tile(d, (9, 1)) for d in dots])


class Geometry(unittest.TestCase):
    def test_this_computer_reports_its_monitors(self):
        found = screens.connected()
        self.assertTrue(found and found[0].primary)
        self.assertEqual(found[0].rect[:2], (0, 0))
        self.assertEqual(len({s.id for s in found}), len(found))
        self.assertTrue(all(s.scale >= 1. for s in found))

    def test_nearest_monitor_and_empty_corners(self):
        all_three = [MAIN, LEFT, SMALL]
        self.assertEqual(screens.nearest((-5, 500), all_three).id, "left")
        self.assertEqual(screens.nearest((0, 500), all_three).id, "main")
        # Right of the main monitor but above the small one: nothing is visible there.
        self.assertEqual(screens.on_screen((2500, 20), all_three), (2500., 200.))
        self.assertEqual(screens.on_screen((-9000, 5000), all_three), (-1920., 1079.))
        self.assertEqual(screens.on_screen((700, 300), all_three), (700., 300.))

    def test_middle_follows_the_majority_instead_of_mixing_monitors(self):
        points = [(-1500, 100), (-1510, 110), (-1490, 90), (1500, 900), (1500, 900)]
        self.assertEqual(screens.middle(points, [MAIN, LEFT]), (-1500., 100.))

    def test_cursor_parks_on_the_clicked_monitor(self):
        self.assertEqual(park_cursor_pos(1920, 1080), (1919, 540))
        self.assertEqual(park_cursor_pos(1920, 1080, -1920, 0), (-1, 540))

    def test_a_monitor_can_be_left_out_but_never_all(self):
        self.assertEqual(screens_in_use([MAIN, LEFT], {"left"}), [MAIN])
        self.assertEqual(screens_in_use([MAIN, LEFT], {"left", "main"}), [MAIN])


class GazeOnSeveralMonitors(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.desk = Desk()
        parts = [cls.desk.calibrate(MAIN), cls.desk.calibrate(LEFT)]
        cls.model = gaze.fit_screens(parts)
        cls.main_only = gaze.fit(*parts[0][2:])
        gaze.place(cls.model, [MAIN, LEFT])

    def errors(self, model, scr, spots=((.15, .2), (.5, .5), (.85, .8), (.2, .85), (.8, .15))):
        out = []
        for u, v in spots:
            x = scr.rect[0] + u * (scr.rect[2] - scr.rect[0])
            y = scr.rect[1] + v * (scr.rect[3] - scr.rect[1])
            got = screens.middle(gaze.predict(model, self.desk.look(scr, x, y, 7)), [MAIN, LEFT])
            out.append(math.dist(got, (x, y)))
        return out

    def test_both_monitors_are_accurate(self):
        for scr in (MAIN, LEFT):
            errors = self.errors(self.model, scr)
            self.assertLess(max(errors), 120, (scr.id, errors))

    def test_calibrating_only_the_main_monitor_is_much_worse_on_the_side(self):
        self.assertGreater(np.median(self.errors(self.main_only, LEFT)), 3 * np.median(self.errors(self.model, LEFT)))

    def test_moved_and_resized_monitor_keeps_its_calibration(self):
        model = copy.deepcopy(self.model)
        moved = LEFT._replace(rect=(1920, 0, 5760, 2160))  # now right of the main one, in 4K
        self.assertEqual(gaze.place(model, [MAIN, moved]), 2)
        x, y = np.median(gaze.predict(model, self.desk.look(LEFT, -960, 540, 15)), axis=0)
        self.assertLess(math.dist((x, y), (3840, 1080)), 240)

    def test_unplugged_monitor_is_never_predicted(self):
        model = dict(self.model)
        self.assertEqual(gaze.place(model, [MAIN]), 1)
        points = gaze.predict(model, self.desk.look(MAIN, 100, 500, 15))
        self.assertLess(math.dist(np.median(points, axis=0), (100, 500)), 120)

    def test_unknown_monitors_fall_back_to_the_calibrated_positions(self):
        model = dict(self.model)
        self.assertEqual(gaze.place(model, [screen("new", (0, 0, 1920, 1080), True)]), 0)
        self.assertEqual(len(gaze.predict(model, self.desk.look(MAIN, 900, 500, 4))), 4)

    def test_saved_file_predicts_the_same(self):
        rows = self.desk.look(LEFT, -500, 300, 5)
        before = gaze.predict(self.model, rows)
        path = os.path.join(tempfile.mkdtemp(), "gaze.json")
        gaze.save(self.model, path)
        with open(path, encoding="utf-8") as f:
            self.assertNotIn("_cache", f.read())
        loaded = gaze.load(path)
        self.assertEqual(gaze.place(loaded, [MAIN, LEFT]), 2)
        np.testing.assert_allclose(gaze.predict(loaded, rows), before, atol=.5)

    def test_clicks_count_only_on_calibrated_monitors(self):
        model = dict(self.model)
        gaze.place(model, [MAIN])
        for m in (model, self.main_only):
            self.assertTrue(gaze.covers(m, (100, 100), [MAIN, LEFT]))
            self.assertFalse(gaze.covers(m, (-100, 100), [MAIN, LEFT]))

    def test_older_single_monitor_file_still_works(self):
        self.assertEqual(gaze.place(self.main_only, [MAIN, LEFT]), 1)
        self.assertEqual(gaze.place(None, [MAIN]), 0)


if __name__ == "__main__":
    unittest.main()
