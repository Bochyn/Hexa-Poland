import math
import unittest

from pipeline.build import neighbours as nb

RECT = (0.0, 0.0, 100.0, 100.0)


class SmoothingTests(unittest.TestCase):
    def test_runs_keep_shared_vertices_and_move_coast(self):
        ring = [(0, 0), (2, 3), (5, 4), (8, 3), (10, 0), (5, -4)]
        xy = {k: (float(k[0]), float(k[1])) for k in ring}
        out = nb.process_ring(ring, xy, {(0, 0), (10, 0)}, RECT)
        self.assertIn((0.0, 0.0), out)
        self.assertIn((10.0, 0.0), out)
        coast = [p for p in out if p not in ((0.0, 0.0), (10.0, 0.0))]
        self.assertTrue(coast)
        self.assertFalse(set(coast) & {xy[k] for k in ring})
        top = max(y for _, y in out)
        self.assertLess(top, 4.0)

    def test_far_coast_is_not_smoothed(self):
        pts = [(1000.0, 0.0), (1010.0, 10.0), (1020.0, 0.0)]
        far = nb.chaikin(pts, lambda p: nb.rect_distance(p, RECT) < nb.SMOOTH_UNTIL, 2)
        self.assertEqual(far, pts)


class SimplifyTests(unittest.TestCase):
    def test_tolerance_grows_with_distance(self):
        def wiggle(x0):
            return [(x0 + i * 10.0, 1.5 if i % 2 else 0.0) for i in range(10)]

        def tol_at(p):
            return min(max(nb.rect_distance(p, RECT) / nb.TOL_DIV, nb.TOL_NEAR), nb.TOL_FAR)

        near = nb.simplify_var([(x, y + 105.0) for x, y in wiggle(0.0)], tol_at)
        far = nb.simplify_var([(x, y + 1800.0) for x, y in wiggle(0.0)], tol_at)
        self.assertGreater(len(near), len(far))
        self.assertEqual(len(far), 2)
        self.assertEqual(len(near), 10)


class BorderTests(unittest.TestCase):
    def test_chain_and_extension_at_polish_tripoint(self):
        T, M, E = (0, 0), (0, 10), (0, 20)
        a_only, b_only = (-10, 20), (10, 20)
        pol_far = (0, -10)
        rings = {
            "AAA": [[T, M, E, a_only, (-10, 0)]],
            "BBB": [[T, (10, 0), b_only, E, M]],
            "POL": [[T, (-10, 0), pol_far, (10, 0)]],
        }
        xy = {k: (float(k[0]), float(k[1])) for r in rings.values() for ring in r for k in ring}
        lines = nb.border_lines(rings, xy, {T, (-10, 0), pol_far, (10, 0)}, extend_km=6.0)
        self.assertEqual(len(lines), 1)
        line = lines[0]
        ends = {line[0], line[-1]}
        self.assertIn((0.0, 20.0), ends)
        self.assertIn((0.0, -6.0), ends)
        self.assertEqual(len(line), 4)

    def test_edges_shared_with_poland_are_not_borders(self):
        rings = {"AAA": [[(0, 0), (1, 0), (1, 1)]], "POL": [[(0, 0), (1, 0), (1, -1)]]}
        xy = {k: (float(k[0]), float(k[1])) for r in rings.values() for ring in r for k in ring}
        self.assertEqual(nb.border_lines(rings, xy, set()), [])


class LabelTests(unittest.TestCase):
    def test_square_country_gets_its_centre(self):
        n, step = 40, 5.0
        ids = [-1] * (n * n)
        nb.rasterize(ids, n, n, 0.0, 0.0, step, [[(50.0, 50.0), (150.0, 50.0), (150.0, 150.0), (50.0, 150.0)]], 0)
        dist = nb.distance_field(ids, n, n)
        labels = nb.pick_labels(dist, ids, n, n, 0.0, 0.0, step, 0)
        self.assertTrue(labels)
        x, y, r = labels[0]
        self.assertAlmostEqual(x, 100.0, delta=step)
        self.assertAlmostEqual(y, 100.0, delta=step)
        self.assertAlmostEqual(r, 50.0, delta=step)
        self.assertTrue(all(math.hypot(a[0] - b[0], a[1] - b[1]) >= nb.LABEL_SEP for a in labels for b in labels if a is not b))

    def test_lake_hole_is_not_land(self):
        n, step = 20, 5.0
        ids = [-1] * (n * n)
        nb.rasterize(ids, n, n, 0.0, 0.0, step, [[(0.0, 0.0), (100.0, 0.0), (100.0, 100.0), (0.0, 100.0)]], 0)
        nb.rasterize(ids, n, n, 0.0, 0.0, step, [[(40.0, 40.0), (60.0, 40.0), (60.0, 60.0), (40.0, 60.0)]], -1)
        self.assertEqual(ids[10 * n + 10], -1)
        self.assertEqual(ids[2 * n + 2], 0)


class MergeTests(unittest.TestCase):
    def test_near_window_candidates_keep_60_km_far_ones_120(self):
        cands = [(100.0, 0.0, 0.0, 120.0), (40.0, 80.0, 0.0, 60.0), (30.0, 140.0, 0.0, 60.0), (20.0, 200.0, 0.0, 120.0)]
        got = nb.merge_labels(cands)
        self.assertEqual([x for x, _, _ in got], [0.0, 140.0])


class ClipTests(unittest.TestCase):
    def test_ring_and_line_are_clipped(self):
        ring = nb.clip_ring([(-50.0, 50.0), (50.0, -50.0), (150.0, 50.0), (50.0, 150.0)], RECT)
        self.assertTrue(all(0 <= x <= 100 and 0 <= y <= 100 for x, y in ring))
        pieces = nb.clip_line([(-10.0, 50.0), (50.0, 50.0), (50.0, 200.0)], RECT)
        self.assertEqual(pieces, [[(0.0, 50.0), (50.0, 50.0), (50.0, 100.0)]])


if __name__ == "__main__":
    unittest.main()
