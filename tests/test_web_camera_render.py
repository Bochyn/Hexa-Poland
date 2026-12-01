import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SCRIPT = """
import { Camera, mapPixelRatio } from "./web/js/camera.js";
const inside = (a, b, eps = 1e-6) => a.x0 >= b.x0 - eps && a.y0 >= b.y0 - eps && a.x1 <= b.x1 + eps && a.y1 <= b.y1 + eps;
const zoomOut = (sx, sy, factor) => {
  const cam = new Camera(800, 800);
  cam.resize(1200, 800);
  cam.scale = 6;
  cam.x = 400; cam.y = 380;
  cam.zoomBy(sx, sy, factor);
  const target = cam.zoomView(cam.zoomTarget.scale);
  let nested = true, steps = 0;
  while (cam.moving && steps < 400) { cam.step(1 / 60); steps++; if (!inside(cam.view(), target)) nested = false; }
  const end = cam.view();
  return { nested, steps, scale: cam.scale, targetScale: target.s, end: [end.x0, end.y0, end.x1, end.y1], target: [target.x0, target.y0, target.x1, target.y1] };
};
const still = new Camera(800, 800);
still.resize(1200, 800);
still.scale = 3; still.x = 300; still.y = 200;
const v = still.view(), z = still.zoomView(3);
console.log(JSON.stringify({
  centre: zoomOut(600, 400, 0.4),
  corner: zoomOut(150, 650, 0.5),
  stillView: [v.x0, v.y0, v.x1, v.y1],
  stillZoomView: [z.x0, z.y0, z.x1, z.y1],
  ratios: [mapPixelRatio(2, 1728, 1117), mapPixelRatio(2, 3008, 1600), mapPixelRatio(2, 2560, 1440), mapPixelRatio(1, 3840, 2160), mapPixelRatio(3, 390, 844), mapPixelRatio(1, 7680, 4320), mapPixelRatio(0, 800, 600)],
}));
"""


@unittest.skipUnless(shutil.which("node"), "node is needed")
class CameraRenderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        out = subprocess.run(["node", "--input-type=module", "-e", SCRIPT], cwd=ROOT, capture_output=True, text=True, check=True)
        cls.r = json.loads(out.stdout)

    def test_every_frame_of_a_zoom_out_fits_inside_its_target_view(self):
        for case in ("centre", "corner"):
            r = self.r[case]
            self.assertTrue(r["nested"], case)
            self.assertGreater(r["steps"], 3, case)
            self.assertAlmostEqual(r["scale"], r["targetScale"], places=9)
            for a, b in zip(r["end"], r["target"]):
                self.assertAlmostEqual(a, b, places=6)

    def test_zoom_view_at_the_current_scale_is_the_current_view(self):
        for a, b in zip(self.r["stillView"], self.r["stillZoomView"]):
            self.assertAlmostEqual(a, b, places=9)

    def test_map_pixel_ratio_keeps_laptops_sharp_and_caps_huge_windows(self):
        laptop, six_k, five_k, four_k_1x, phone, eight_k_1x, unknown = self.r["ratios"]
        self.assertEqual(laptop, 2)
        self.assertAlmostEqual(six_k, 1.51, places=2)
        self.assertGreater(five_k, 1.7)
        self.assertLess(five_k, 2)
        self.assertEqual(four_k_1x, 1)
        self.assertEqual(phone, 2)
        self.assertEqual(eight_k_1x, 1)
        self.assertEqual(unknown, 1)


class MainUsesThemTest(unittest.TestCase):
    def test_main_caps_the_static_layer_and_renders_zoom_outs_with_headroom(self):
        src = (ROOT / "web/js/main.js").read_text(encoding="utf-8")
        self.assertIn("cacheDpr = mapPixelRatio(window.devicePixelRatio, cw, ch);", src)
        self.assertIn("s, dpr: cacheDpr,", src)
        self.assertIn("const W = Math.ceil(vp.cssW * cacheDpr), H = Math.ceil(vp.cssH * cacheDpr);", src)
        self.assertIn("renderStatic(pan, pan ? null : zoomOutView());", src)


if __name__ == "__main__":
    unittest.main()
