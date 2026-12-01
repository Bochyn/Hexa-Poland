import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class WebCardsTests(unittest.TestCase):
    def test_card_styles_live_in_the_stylesheet(self):
        css = (ROOT / "web/css/style.css").read_text()
        for sel in (".cc-back", ".cc-box", ".cc-head", ".cc-img", ".cc-bar", ".cc-text"):
            self.assertIn(sel, css)
        src = (ROOT / "web/js/app/share.js").read_text()
        self.assertNotIn('createElement("style")', src)
        self.assertNotIn("CARD_CSS", src)

    def test_share_card_opens_the_powiat_view_unless_it_is_already_open(self):
        src = (ROOT / "web/js/app/share.js").read_text()
        card = src[src.index("export async function openCountyCard"):]
        self.assertIn('const canView = () => typeof app?.cityView?.open === "function" && !(app.mode === "city" && app.cityView.city?.id === id);', card)
        self.assertIn('data-act="view"${canView() ? "" : " hidden"}>${esc(t("card.openView"))}</button>', card)
        self.assertIn('app?.on?.("extensions", showView);', card)
        self.assertIn('app?.off?.("extensions", showView);', card)
        self.assertIn('else if (act === "view" && canView()) { close(); app.cityView.open(app.cityById?.get(id) || id); }', card)
        self.assertLess(card.index('act === "view"'), card.index("else if (!info) return;"))
        for lang, label in (("en", "Open Powiat View"), ("pl", "Otwórz widok powiatu")):
            self.assertIn(f'"card.openView": "{label}"', (ROOT / f"web/js/i18n/share-{lang}.js").read_text())
        self.assertIn(".cc-view {", (ROOT / "web/css/style.css").read_text())
        ext = (ROOT / "web/js/ext/index.js").read_text()
        self.assertIn('app.emit?.("extensions", installed);', ext)

    def test_entry_source_is_not_stored(self):
        for f in ("web/js/main.js", "web/js/app/urlstate.js", "web/js/app/share.js"):
            self.assertNotIn("entrySource", (ROOT / f).read_text(), f)


EXTRAS_SCRIPT = """
import { readFileSync } from "node:fs";
globalThis.document = {};
globalThis.Image = class { set src(v) { this.onerror?.(); } };
const asked = [];
globalThis.fetch = (u) => { asked.push(String(u)); return Promise.resolve({ ok: false }); };
const { prepareWorld } = await import("./web/js/world.js");
const world = JSON.parse(readFileSync("web/data/world.json"));
const real = prepareWorld(world, [], {});
await real.extrasLoad;
const n = asked.length;
const { projection, ...synthetic } = world;
const w = prepareWorld(synthetic, [], {});
console.log(JSON.stringify({ real: n, synth: asked.length - n, synthLoad: await w.extrasLoad }));
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class MapExtrasTests(unittest.TestCase):
    def test_only_the_real_map_loads_regions_and_counties(self):
        r = subprocess.run(["node", "--input-type=module", "-e", EXTRAS_SCRIPT], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr[-1500:])
        o = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(o["real"], 2)
        self.assertEqual((o["synth"], o["synthLoad"]), (0, False))


if __name__ == "__main__":
    unittest.main()
