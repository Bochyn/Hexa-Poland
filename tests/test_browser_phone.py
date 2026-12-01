import functools
import http.server
import json
import os
import shutil
import subprocess
import threading
import unittest
from pathlib import Path

from pipeline.__main__ import PreviewServer
from pipeline.core.paths import WEB

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "tests" / "browser"
MAC_CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"


def chrome_path():
    named = os.environ.get("CHROME_PATH")
    if named:
        return named if Path(named).exists() else None
    if Path(MAC_CHROME).exists():
        return MAC_CHROME
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"):
        found = shutil.which(name)
        if found:
            return found
    return None


def node_major():
    node = shutil.which("node")
    if not node:
        return 0
    try:
        version = subprocess.run([node, "--version"], capture_output=True, text=True, check=True).stdout
        return int(version.strip().lstrip("v").split(".")[0])
    except (subprocess.CalledProcessError, ValueError):
        return 0


WANTED = os.environ.get("HEXA_BROWSER_TESTS") == "1"
NODE_OK = WANTED and node_major() >= 22
CHROME = chrome_path() if NODE_OK else None
PLAYWRIGHT = os.environ.get("HEXA_PLAYWRIGHT") if NODE_OK else None
SAFARI_ENGINE = bool(PLAYWRIGHT) and Path(PLAYWRIGHT, "index.mjs").exists()


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


class Site:
    def __enter__(self):
        self.server = PreviewServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(WEB)))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return f"http://127.0.0.1:{self.server.server_address[1]}/"

    def __exit__(self, *exc):
        self.server.shutdown()
        self.server.server_close()


def drive(script, *args):
    with Site() as url:
        out = subprocess.run(["node", str(SCRIPTS / script), "--url", url, *args], cwd=ROOT, capture_output=True, text=True, timeout=420)
    if out.returncode:
        raise AssertionError(out.stderr[-2000:])
    return json.loads(out.stdout.strip().splitlines()[-1])


@unittest.skipUnless(CHROME, "set HEXA_BROWSER_TESTS=1, with Chrome and Node 22 installed, to drive a real browser")
class SlowPhoneTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = drive("phone.mjs", "--chrome", CHROME, "--cpu", "4", "--gpu", "off")

    def test_the_map_starts_on_a_touch_screen_without_errors(self):
        self.assertEqual(self.r["errors"], [])
        self.assertTrue(self.r["touch"])

    def test_a_throttled_phone_without_a_graphics_card_counts_as_slow(self):
        self.assertTrue(self.r["slow"], self.r["pace"])

    def test_a_dragging_finger_never_waits_for_a_redraw_and_the_map_sharpens_after(self):
        drag = self.r["drag"]
        self.assertEqual(drag["redrawsMoving"], 0, drag)
        self.assertLess(drag["worstFrameMoving"], 150, drag)
        self.assertGreaterEqual(drag["redrawsAfter"], 1, drag)

    def test_a_pinch_never_waits_for_a_redraw_and_the_map_sharpens_after(self):
        pinch = self.r["pinch"]
        self.assertEqual(pinch["redrawsMoving"], 0, pinch)
        self.assertLess(pinch["worstFrameMoving"], 150, pinch)
        self.assertGreaterEqual(pinch["redrawsAfter"], 1, pinch)

    def test_a_tap_selects_the_powiat_and_the_flight_to_it_does_not_redraw(self):
        tap = self.r["tap"]
        self.assertIsNotNone(tap["wanted"], tap)
        self.assertEqual(tap["selected"], tap["wanted"], tap)
        self.assertEqual(tap["redrawsFlying"], 0, tap)
        self.assertGreaterEqual(tap["redrawsAfter"], 1, tap)

    def test_the_powiat_view_opens_and_closes(self):
        view = self.r["view"]
        self.assertEqual(view["mode"], "city", view)
        self.assertTrue(view["dock"], view)
        self.assertIsNone(view["closedTo"], view)

    def test_a_finger_resting_on_a_held_map_sharpens_it(self):
        rest = self.r["rest"]
        self.assertTrue(rest["stopped"], rest)
        self.assertGreaterEqual(rest["redrawsResting"], 1, rest)

    def test_a_resting_finger_that_trembles_still_sharpens_a_held_map(self):
        tremble = self.r["tremble"]
        self.assertTrue(tremble["stopped"], tremble)
        self.assertGreaterEqual(tremble["redrawsResting"], 1, tremble)

    def test_a_slow_device_taken_for_a_quick_one_is_caught_by_its_first_long_redraw(self):
        mistaken = self.r["mistaken"]
        self.assertTrue(mistaken["quickBefore"], mistaken)
        self.assertGreaterEqual(mistaken["redrawsMoving"], 1, mistaken)
        self.assertLessEqual(mistaken["redrawsMoving"], 2, mistaken)
        self.assertTrue(mistaken["slowAfter"], mistaken)

    def test_a_lens_chosen_during_a_flight_is_drawn_before_the_flight_lands(self):
        lens = self.r["lens"]
        self.assertIsNotNone(lens["on"], lens)
        self.assertIsNotNone(lens["redrawAfterMs"], lens)
        self.assertGreater(lens["landedAfterMs"], 400, lens)
        self.assertLess(lens["redrawAfterMs"], lens["landedAfterMs"], lens)


@unittest.skipUnless(CHROME, "set HEXA_BROWSER_TESTS=1, with Chrome and Node 22 installed, to drive a real browser")
class FastPhoneTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = drive("phone.mjs", "--chrome", CHROME, "--cpu", "1", "--gpu", "on")

    def test_the_map_starts_without_errors_and_a_tap_selects_the_powiat(self):
        self.assertEqual(self.r["errors"], [])
        self.assertIsNotNone(self.r["tap"]["wanted"], self.r["tap"])
        self.assertEqual(self.r["tap"]["selected"], self.r["tap"]["wanted"], self.r["tap"])

    def test_a_fast_device_keeps_redrawing_during_a_gesture(self):
        if self.r["staticMs"] > 25:
            self.skipTest("this machine draws the map too slowly to count as a fast device")
        self.assertFalse(self.r["slow"], self.r["pace"])
        self.assertGreaterEqual(self.r["drag"]["redrawsMoving"], 1, self.r["drag"])
        self.assertGreaterEqual(self.r["pinch"]["redrawsMoving"], 1, self.r["pinch"])
        self.assertLess(self.r["drag"]["worstFrameMoving"], 150, self.r["drag"])


@unittest.skipUnless(SAFARI_ENGINE, "set HEXA_BROWSER_TESTS=1 and HEXA_PLAYWRIGHT to a playwright-core folder to test the Safari engine")
class SafariEngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = drive("webkit.mjs", "--playwright", PLAYWRIGHT)

    def test_the_map_starts_on_a_touch_screen_without_errors(self):
        self.assertEqual(self.r["errors"], [])
        self.assertTrue(self.r["touch"])

    def test_a_full_redraw_of_the_whole_country_stays_cheap(self):
        self.assertLess(self.r["homeRedrawMs"], 150, self.r)

    def test_a_drag_moves_the_map_and_has_no_long_frame(self):
        self.assertTrue(self.r["dragMoved"], self.r)
        self.assertLess(self.r["dragWorstFrame"], 200, self.r)

    def test_a_tap_selects_the_powiat(self):
        tap = self.r["tap"]
        self.assertIsNotNone(tap["wanted"], tap)
        self.assertEqual(tap["selected"], tap["wanted"], tap)


if __name__ == "__main__":
    unittest.main()
