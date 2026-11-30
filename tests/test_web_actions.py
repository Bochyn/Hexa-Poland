import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
read = lambda p: (WEB / p).read_text(encoding="utf-8")

SCRIPT = """
import { ACTIONS, VALUES, checkAction, timeSpan, installActions, emitAction, noteSource } from "./web/js/app/actions.js";
const out = { ACTIONS, VALUES };
out.refused = [
  checkAction("nope", { id: "1" }), checkAction("lens", { id: "forest", extra: "x" }),
  checkAction("powiat-open", { id: "1", name: "A", from: "typed text" }), checkAction("search", { picked: "yes", q: "wołomin" }),
  checkAction("powiat-open", { id: "x".repeat(81), name: "A", from: "map" }), checkAction("toString", {}),
].filter(Boolean).length;
out.ok = checkAction("powiat-open", { id: 1434, name: " Wołomin ", from: "map" });
out.span = [0, 9999, 10000, 29999, 30000, 119999, 120000].map(timeSpan);

const handlers = {}, docHandlers = {}, emitted = [];
const app = { on: (n, f) => { handlers[n] = f; }, emit: (n, p) => emitted.push([n, p]) };
const langBtn = { addEventListener: (n, f) => { docHandlers.lang = f; } };
const doc = { documentElement: { lang: "pl" }, visibilityState: "visible", getElementById: (id) => (id === "btn-lang" ? langBtn : null),
  addEventListener: (n, f) => { docHandlers[n] = f; } };
const win = { addEventListener: (n, f) => { docHandlers[n] = f; }, dispatchEvent: (e) => emitted.push([e.type, e.detail === app]) };
emitAction("borders", { level: "powiat" });
installActions(app, doc, win);
noteSource("search");
handlers.select({ kind: "city", city: { id: "1434", name: "Wołomin" } });
handlers.select({ kind: "city", city: { id: "1434", name: "Wołomin" } });
handlers.lens(null);
handlers.lens({ id: "income" });
handlers.mode({ name: "city", params: { id: "1434" } });
handlers.mode({ name: "advisor", params: {} });
docHandlers.lang();
docHandlers.click({ target: { closest: (s) => (s === "a.src-link[data-src]" ? { dataset: { src: "pl_gus_bdl" } } : null) } });
docHandlers.pagehide();
handlers.select(null);
out.emitted = emitted;
console.log(JSON.stringify(out));
"""

def card_dialog():
    src = read("js/app/share.js")
    return src[src.index("export async function openCountyCard"):]


CALLS = {
    "js/app/share.js": ['emitAction("share", { channel: "copy" })', 'emitAction("share", { channel: "image" })', 'emitAction("powiat-card", { id })',
                        'emitAction("share", { channel: "card-copy" })', 'emitAction("share", { channel: "x" })',
                        'emitAction("share", { channel: "linkedin" })', 'emitAction("share", { channel: "native" })',
                        'emitAction("share", { channel: "download" })'],
    "js/app/search.js": ['emitAction("search", { picked })'],
    "js/app/finder.js": ['emitAction("finder", { used: typed ? "yes" : "no", picked: picked ? "yes" : "no" })', 'noteSource("finder")'],
    "js/ui/pedia.js": ['emitAction("almanac", { page: current })'],
    "js/main.js": ['emitAction("borders", { level })', 'noteSource("map")', 'noteSource("search")',
                   'noteSource(initial ? "link" : "nav", { weak: true })'],
}


@unittest.skipUnless(shutil.which("node"), "node not installed")
class WebActionsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = subprocess.run(["node", "--input-type=module", "-e", SCRIPT], cwd=ROOT, capture_output=True, text=True, check=True)
        cls.o = json.loads(r.stdout)

    def test_closed_lists_drop_the_whole_action(self):
        self.assertEqual(self.o["refused"], 0)
        self.assertEqual(self.o["ok"], {"name": "powiat-open", "data": {"id": "1434", "name": "Wołomin", "from": "map"}})

    def test_time_buckets(self):
        self.assertEqual(self.o["span"], ["<10s", "<10s", "10-30s", "10-30s", "30s-2m", "30s-2m", ">2m"])

    def test_app_events_become_actions(self):
        self.assertEqual(self.o["emitted"][0], ["app:ready", True])
        self.assertEqual(self.o["emitted"][1:], [["action", a] for a in [
            {"name": "borders", "data": {"level": "powiat"}},
            {"name": "powiat-open", "data": {"id": "1434", "name": "Wołomin", "from": "search"}},
            {"name": "lens", "data": {"id": "terrain"}},
            {"name": "lens", "data": {"id": "income"}},
            {"name": "city-view", "data": {"id": "1434"}},
            {"name": "language", "data": {"to": "en"}},
            {"name": "source", "data": {"id": "pl_gus_bdl"}},
            {"name": "powiat-time", "data": {"id": "1434", "span": "<10s"}},
        ]])

    def test_every_place_announces_its_action(self):
        for f, calls in CALLS.items():
            src = read(f)
            for c in calls:
                self.assertIn(c, src, f)

    def test_no_local_name_hides_the_imported_function(self):
        for f in CALLS:
            src = read(f)
            self.assertRegex(src, r'import \{[^}]*\bemitAction\b[^}]*\} from "[./]+(app/)?actions\.js"', f)
            self.assertNotRegex(src, r"\b(const|let|var|function)\s+emitAction\b|[(,]\s*emitAction\s*[,)=]", f)

    def test_literal_values_are_on_the_closed_lists(self):
        values = self.o["VALUES"]
        n = 0
        for f in CALLS:
            for name, body in re.findall(r'\bemitAction\("([^"]+)", \{([^}]*)\}\)', read(f)):
                self.assertIn(name, self.o["ACTIONS"], f)
                for key, lit in re.findall(r'(\w+): "([^"]*)"', body):
                    n += 1
                    self.assertIn(lit, values.get(key, []), f"{f}: {name} {key}={lit}")
        self.assertGreaterEqual(n, 7)

    def test_installed_and_announced_before_first_hash_apply(self):
        main = read("js/main.js")
        self.assertLess(main.index("installActions(app)"), main.index("url.applyCurrent(true)"))

    def test_privacy_link(self):
        self.assertRegex(read("index.html"), r'<a id="legal-privacy"[^>]*data-i18n="legal\.privacy"')
        self.assertIn('pedia.open("privacy")', read("js/main.js"))

    def test_a_card_link_with_an_unknown_id_announces_nothing(self):
        body = card_dialog()
        self.assertEqual(body.count('emitAction("powiat-card"'), 1)
        self.assertLess(body.index('status.textContent = t("card.noData")'), body.index('emitAction("powiat-card", { id })'))
        self.assertLess(body.index("info = countyCardInfo(id, await cardData(app))"), body.index('emitAction("powiat-card", { id })'))

    def test_search_and_finder_send_no_text(self):
        for f in ("js/app/search.js", "js/app/finder.js"):
            calls = re.findall(r"\bemitAction\((.*?)\)\s*[;}]", read(f))
            self.assertTrue(calls, f)
            for c in calls:
                self.assertNotRegex(c, r"value|\bq\b|\bhits\b|\bh\.", f"{f}: emitAction({c})")

    def test_no_network_code(self):
        self.assertNotRegex((WEB / "js/app/actions.js").read_text(), r"fetch|sendBeacon|XMLHttpRequest|WebSocket")


if __name__ == "__main__":
    unittest.main()
