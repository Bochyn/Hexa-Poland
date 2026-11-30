import unittest

from pipeline.core.simplify import simplify


class SimplifyTests(unittest.TestCase):
    def test_straight_line_keeps_ends(self):
        pts = [(0.0, 0.0), (1.0, 0.001), (2.0, -0.001), (3.0, 0.0)]
        self.assertEqual(simplify(pts, 0.01), [(0.0, 0.0), (3.0, 0.0)])

    def test_corner_kept_when_above_tolerance(self):
        pts = [(0.0, 0.0), (1.0, 0.0), (2.0, 0.0), (2.0, 1.0), (2.0, 2.0)]
        self.assertEqual(simplify(pts, 0.1), [(0.0, 0.0), (2.0, 0.0), (2.0, 2.0)])

    def test_bump_below_tolerance_dropped(self):
        pts = [(0.0, 0.0), (5.0, 0.4), (10.0, 0.0)]
        self.assertEqual(simplify(pts, 0.5), [(0.0, 0.0), (10.0, 0.0)])
        self.assertEqual(simplify(pts, 0.3), pts)

    def test_short_inputs_unchanged(self):
        self.assertEqual(simplify([(1.0, 1.0)], 1.0), [(1.0, 1.0)])
        self.assertEqual(simplify([(0.0, 0.0), (1.0, 1.0)], 5.0), [(0.0, 0.0), (1.0, 1.0)])

    def test_closed_ring_keeps_far_point(self):
        pts = [(0.0, 0.0), (1.0, 1.0), (2.0, 0.0), (0.0, 0.0)]
        out = simplify(pts, 0.1)
        self.assertEqual(out[0], out[-1])
        self.assertIn((2.0, 0.0), out)

    def test_long_line_no_recursion_limit(self):
        pts = [(float(i), (i % 2) * 1.0) for i in range(3000)]
        self.assertEqual(len(simplify(pts, 0.1)), 3000)
        self.assertEqual(simplify(pts, 2.0), [pts[0], pts[-1]])


if __name__ == "__main__":
    unittest.main()
