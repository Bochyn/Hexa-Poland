import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CSS = re.sub(r"/\*.*?\*/", "", (ROOT / "web/css/style.css").read_text(encoding="utf-8"), flags=re.S)
CITYVIEW = re.sub(r"/\*.*?\*/", "", (ROOT / "web/css/cityview.css").read_text(encoding="utf-8"), flags=re.S)
LENSES = (ROOT / "web/js/ui/lenses.js").read_text(encoding="utf-8")


def media(query):
    start = CSS.index("@media " + query + " {")
    i = CSS.index("{", start) + 1
    depth, j = 1, i
    while depth:
        depth += {"{": 1, "}": -1}.get(CSS[j], 0)
        j += 1
    return CSS[i:j - 1]


class TouchTests(unittest.TestCase):
    def test_touch_targets_are_44px(self):
        coarse = media("(pointer: coarse)")
        self.assertRegex(coarse, r"\.lens-btn \{[^}]*min-height: 44px")
        self.assertRegex(coarse, r"\.finder-x \{[^}]*width: 44px; height: 44px")
        self.assertRegex(coarse, r"\.minimap-toggle \{[^}]*width: 44px; height: 44px")
        self.assertRegex(coarse, r"\.btn::after, button\.chip::after \{[^}]*height: 44px")
        self.assertRegex(coarse, r"\.legal a::after \{[^}]*top: -16px; bottom: -16px")
        self.assertRegex(coarse, r"\.icon-btn::after \{ inset: -10px; \}")
        self.assertRegex(coarse, r"\.lg-row \{ min-height: 28px; \}")

    def test_powiat_view_controls_are_finger_sized(self):
        coarse = CITYVIEW[CITYVIEW.rindex("@media (pointer: coarse) {"):]
        self.assertRegex(coarse, r"\.cv-close::after, \.cv-ml-i::after, \.cv-expand-btn::after \{[^}]*width: max\(100%, 44px\); height: max\(100%, 44px\)")
        self.assertRegex(coarse, r"\.cv-tabs button \{ min-height: 44px; \}")
        self.assertRegex(CITYVIEW, r"@media \(max-width: 700px\) \{ body\.cv-on :is\(\.lens-strip, \.lens-readout, #legend\) \{ display: none; \} \}")

    def test_legend_is_compact_on_a_phone_and_opens_on_a_tap(self):
        phone = media("(max-width: 700px), (max-height: 500px)")
        hidden = re.search(r"#legend:not\(\.expanded\) :is\(([^)]*)\) \{ display: none; \}", phone).group(1)
        self.assertIn(".lg-scale", hidden)
        for kept in (".lg-unit", ".lg-note", ".lg-meta"):
            self.assertNotIn(kept, hidden)
        self.assertRegex(phone, r"\.lg-more \{ display: inline-grid")
        self.assertIn("legend.onclick", LENSES)
        self.assertIn('COMPACT_LEGEND = "(max-width: 700px), (max-height: 500px)";', LENSES)

    def test_short_screens_keep_the_picker_under_the_bar_and_drop_the_minimap(self):
        short = media("(max-height: 500px)")
        self.assertRegex(short, r"\.lens-picker[^{]*\{[^}]*calc\(100dvh - var\(--topbar-h\) - var\(--legal-h\)")
        self.assertNotIn("#minimap-wrap", short)
        self.assertRegex(media("(max-height: 500px) and (pointer: coarse)"), r"#minimap-wrap, \.minimap-toggle \{ display: none !important; \}")

    def test_every_edge_clears_the_safe_area(self):
        for side in "tlrb":
            self.assertRegex(CSS, rf"--sa-{side}: env\(safe-area-inset-")
        self.assertRegex(CSS, r"#topbar \{\s*position: fixed; top: var\(--edge-t\); left: var\(--edge-l\); right: var\(--edge-r\)")
        self.assertRegex(CSS, r"--topbar-h: calc\(var\(--edge-t\) \+ var\(--bar-h\)\)")
        self.assertNotIn("left: var(--edge)", CSS)
        self.assertNotIn("right: var(--edge)", CSS)

    def test_windows_are_dense_on_a_phone(self):
        self.assertRegex(CSS, r"@media \(max-width: 700px\) \{\s*\.share-pop, \.help-card, #city-panel, \.app-dock \{ background: var\(--glass-fill-strong\); \}")


class MouseCursorTests(unittest.TestCase):
    def test_the_map_shows_a_hand_over_anything_it_can_open(self):
        main = (ROOT / "web/js/main.js").read_text(encoding="utf-8")
        self.assertIn('canvas.classList.toggle("clickable", !!(city || resource || (lh && typeof lh.layer.click === "function")));', main)
        self.assertNotIn("canvas.style.cursor", main)
        self.assertIn('if (hit && owner.handlers.onClick) canvas.classList.add("clickable");', (ROOT / "web/js/ext/advisors/index.js").read_text(encoding="utf-8"))
        self.assertLess(CSS.index("#map.clickable { cursor: pointer; }"), CSS.index("#map.dragging { cursor: grabbing; }"))

    def test_every_enabled_control_shows_a_hand_unless_a_class_says_otherwise(self):
        self.assertIn(':where(button, select, summary, label:has(> input), [role="button"], [role="tab"], [role="option"], [role="menuitem"]):where(:not(:disabled, [aria-disabled="true"])) { cursor: pointer; }', CSS)


def src(path):
    return (ROOT / path).read_text(encoding="utf-8")


class PhoneFlowTests(unittest.TestCase):
    def test_a_finger_reads_a_lens_from_a_tap_on_land(self):
        main = src("web/js/main.js")
        self.assertIn('if (state.lens && nothing && e.pointerType !== "mouse") lensReadout(cell);', main)
        self.assertIn("readout: showReadout,", LENSES)
        self.assertIn("if (lens !== active) showReadout(null);", LENSES)
        for lang in ("pl", "en"):
            self.assertIn('"lens.readout.close"', src(f"web/js/i18n/{lang}.js"))

    def test_under_a_lens_a_near_miss_reads_the_land(self):
        main = src("web/js/main.js")
        self.assertIn("lh = banner || state.lens ? null : hitLayer(mx, my, reach);", main)
        self.assertIn("resource = banner || lh || state.lens ? null : hitResource(mx, my, reach);", main)

    def test_the_powiat_card_is_one_tap_from_the_powiat_view_and_the_share_menu(self):
        self.assertIn('class="chip cv-cardbtn" data-card', src("web/js/ext/cityView/screen.js"))
        self.assertIn("onCard: () => openCountyCard(app, city),", src("web/js/ext/cityView/index.js"))
        share = src("web/js/app/share.js")
        self.assertIn('data-act="card" hidden', share)
        self.assertIn("hidden = !opts.cardCity?.();", share)

    def test_the_card_dialog_reads_as_text_on_a_phone(self):
        share = src("web/js/app/share.js")
        self.assertIn('back.querySelector(".cc-facts").innerHTML = cardFactsHtml(info);', share)
        self.assertRegex(CSS, r"\.cc-facts \{ display: none;")
        self.assertRegex(CSS, r"@media \(max-width: 700px\) \{ \.cc-facts \{ display: block; \}")

    def test_dialogs_keep_tab_inside_and_reach_their_links(self):
        help_js = src("web/js/app/help.js")
        self.assertIn('card.querySelectorAll("button, a[href]")', help_js)
        self.assertNotIn('card.querySelector("[data-close]").focus();\n  });', help_js)
        share = src("web/js/app/share.js")
        self.assertIn('role="dialog" aria-modal="true" aria-labelledby="cc-title"', share)
        self.assertIn('back.querySelectorAll("button, a[href], textarea")', share)
        finder = src("web/js/app/finder.js")
        self.assertIn('role="dialog" aria-modal="true" aria-labelledby="finder-title"', finder)
        self.assertIn('input.setAttribute("aria-activedescendant", `finder-opt-${sel}`)', finder)
        self.assertIn('<div class="finder-empty" role="status"></div>', finder)

    def test_screen_reader_names_and_landmarks(self):
        index = src("web/index.html")
        self.assertRegex(index, r'<h1 class="sr-only" data-i18n="app.pageTitle">')
        self.assertIn('<main><canvas id="map"', index)
        self.assertNotIn("listitem", src("web/js/ext/cityView/places.js"))
        self.assertIn('aria-label="${esc(lensName(l))}"', LENSES)
        self.assertIn('aria-label="${esc(t("adv.council.all"))}"', src("web/js/ext/advisors/index.js"))


if __name__ == "__main__":
    unittest.main()
