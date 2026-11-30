from __future__ import annotations

import math


def _segment_distance(p, a, b):
    ax, ay = a
    px, py = p
    dx, dy = b[0] - ax, b[1] - ay
    if dx == 0.0 and dy == 0.0:
        return math.hypot(px - ax, py - ay)
    t = ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)
    if t <= 0.0:
        return math.hypot(px - ax, py - ay)
    if t >= 1.0:
        return math.hypot(px - b[0], py - b[1])
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def simplify(pts, tol):
    n = len(pts)
    if n < 3:
        return list(pts)

    keep = [False] * n
    keep[0] = keep[n - 1] = True
    stack = [(0, n - 1)]
    while stack:
        lo, hi = stack.pop()
        if hi - lo < 2:
            continue
        a, b = pts[lo], pts[hi]
        far, far_i = -1.0, -1
        for i in range(lo + 1, hi):
            d = _segment_distance(pts[i], a, b)
            if d > far:
                far, far_i = d, i
        if far_i >= 0 and far > tol:
            keep[far_i] = True
            stack.append((lo, far_i))
            stack.append((far_i, hi))

    return [p for p, kept in zip(pts, keep) if kept]
