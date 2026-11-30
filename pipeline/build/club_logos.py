from __future__ import annotations

import json
from pathlib import Path

from ..core.paths import RAW, WEB_DATA
from ..core.store import load_interim, write_web
from ..sources.pl_club_logos import RULE_TEXTS
from . import logos as L

REQUIRES = ["pl_club_logos", "places.json"]
PRODUCES = ["club_logos.json"]

BOX = 108
PHOTO_COLOURS = 450
NAME = "club_logos.json"
FOLDER = "club_logos"
UNVERIFIED = ("website: neither the address of the site nor the file name holds a word of the club's name, and the title of the home "
              "page does not hold the whole name")
REASONS = {
    **L.REASONS,
    "site_unverified": ("the website does not name the club in its address, its logo file or its title",
                        "strona nie nazywa klubu w adresie, w pliku logo ani w tytule"),
    "generic_shared": ("the same file on the sites of unrelated clubs", "ten sam plik na stronach niezwiązanych klubów"),
    "not_club": ("the image found is not the club's own mark (a sponsor, a league, another club, an icon)",
                 "znaleziony obraz nie jest znakiem klubu (sponsor, liga, inny klub, ikona)"),
    "doubtful_licence": ("the licence stated for the Commons file is doubtful", "licencja podana dla pliku w Commons jest wątpliwa"),
    "unreadable": ("a wide strip that cannot be read in the square frame of a club row",
                   "szeroki pasek, którego nie da się odczytać w kwadratowej ramce wiersza klubu"),
}


def listed_clubs(places: dict) -> list[str]:
    return sorted({r["club"] for rows in (places.get("clubs") or {}).values() for r in rows}, key=lambda q: int(q[1:]))


def processing_rule() -> dict:
    return {"id": "processing",
            "text": "A logo is made safe and small before it is stored. An SVG is rewritten without scripts, outside references, "
                    "animation and editor metadata (a file with entities or a DOCTYPE subset is refused) and drawn before and after: "
                    f"when the two drawings differ by more than {L.SVG_LOSS_INK * 100:g} % of the ink, the logo is dropped. Every file "
                    f"is a PNG with a transparent background that fits {BOX} x {BOX} px (three times the 36 x 36 px frame of a club row) "
                    f"and has at most {L.MAX_BYTES} bytes; a white background that touches the border is removed, a coloured one stays. "
                    "Dropped are: an image that renders blank, almost empty or as one flat colour, one that is near-white only, a "
                    f"photograph (a picture with {PHOTO_COLOURS} colours or more, or an opaque JPEG with {L.PHOTO_JPEG_COLOURS}), a bitmap under {L.MIN_PX} px, a favicon that is a single letter or a default icon of a CMS, an image of a "
                    "plugin or a consent banner, and an image whose file name, alt text or link names an institution or a funding programme.",
            "text_pl": "Logo jest zabezpieczane i zmniejszane przed zapisaniem. SVG jest przepisywany bez skryptów, odwołań na zewnątrz, "
                       "animacji i metadanych edytorów (plik z encjami lub częścią wewnętrzną DOCTYPE jest odrzucany) i rysowany przed "
                       f"zmianą i po niej: gdy rysunki różnią się o więcej niż {L.SVG_LOSS_INK * 100:g} % tuszu, logo jest odrzucane. Każdy "
                       f"plik jest PNG z przezroczystym tłem, mieści się w {BOX} x {BOX} px (trzykrotność ramki 36 x 36 px w wierszu klubu) "
                       f"i ma najwyżej {L.MAX_BYTES} bajtów; białe tło dotykające brzegu jest usuwane, kolorowe zostaje. Odrzucane są: "
                       "obraz, który rysuje się jako pusty, prawie pusty lub jednokolorowy, obraz tylko prawie biały, zdjęcie (obraz "
                       f"o {PHOTO_COLOURS} kolorach lub więcej albo nieprzezroczysty JPEG o {L.PHOTO_JPEG_COLOURS}), raster "
                       f"poniżej {L.MIN_PX} px, ikona strony będąca pojedynczą literą lub domyślną ikoną systemu CMS, obraz wtyczki lub "
                       "banera zgód oraz obraz, którego nazwa pliku, tekst alternatywny lub odnośnik nazywa instytucję albo program "
                       "dofinansowania."}


def choice_rule() -> dict:
    return {"id": "choice",
            "text": "On a club's home page the logo shown in its header comes first (an image in the header that says logo or links to the "
                    "home page, the logo the page declares about itself); among several, one whose file name or alt text holds a word of the "
                    "club's name. The icon of the site is used only when the page shows no logo of its own. Logos of sponsors, partners, "
                    "leagues and other clubs (the opponents of a fixture list) are not the club's logo; every accepted file was looked at by "
                    "a person once, and one that shows something else than the club's own mark is refused by a list kept in the repository.",
            "text_pl": "Na stronie głównej klubu pierwsze jest logo pokazane w jej nagłówku (obraz w nagłówku, który mówi logo albo prowadzi "
                       "na stronę główną, logo, które strona deklaruje o sobie); spośród kilku to, którego nazwa pliku lub tekst alternatywny "
                       "zawiera słowo z nazwy klubu. Ikona strony jest używana tylko wtedy, gdy strona nie pokazuje własnego logo. Logotypy "
                       "sponsorów, partnerów, lig i innych klubów (rywali z terminarza) nie są logo klubu; każdy przyjęty plik został raz "
                       "obejrzany przez człowieka, a taki, który pokazuje coś innego niż znak klubu, jest odrzucany listą trzymaną w repozytorium."}


def counts_rule(logos: dict, missing: dict) -> dict:
    com = sum(1 for v in logos.values() if v["origin"] == "commons")
    by: dict[str, int] = {}
    for r in missing.values():
        by[r["code"]] = by.get(r["code"], 0) + 1
    order = sorted(by, key=lambda c: (-by[c], list(REASONS).index(c)))
    en = "; ".join(f"{REASONS[c][0]} {by[c]}" for c in order)
    pl = "; ".join(f"{REASONS[c][1]} {by[c]}" for c in order)
    n = len(logos) + len(missing)
    return {"id": "counts",
            "text": f"{n} clubs: {com} logos from Wikimedia Commons, {len(logos) - com} from club websites, {len(missing)} without a logo"
                    + (f" ({en})." if en else "."),
            "text_pl": f"{n} klubów: {com} logotypów z Wikimedia Commons, {len(logos) - com} ze stron klubów, {len(missing)} bez logo"
                       + (f" ({pl})." if pl else ".")}


def build() -> None:
    places = json.loads((WEB_DATA / "places.json").read_text())
    interim = load_interim("pl_club_logos")
    entries = interim["entries"]
    raw = RAW / "pl_club_logos"
    done, chosen, missing, render_failed = L.render_logos(listed_clubs(places), entries, interim["names"], raw, unverified=UNVERIFIED, box=(BOX, BOX), photo=PHOTO_COLOURS)
    L.stop_on_broken_chrome(render_failed, NAME)
    L.drop_shared(done, chosen, entries, missing, raw, "website: the same file on the sites of unrelated clubs")
    logos = L.write_logos(FOLDER, done, chosen)
    rules = [{"id": k, "text": en, "text_pl": pl} for k, (en, pl) in RULE_TEXTS.items()]
    rules[2:2] = [choice_rule()]
    rules += [processing_rule(), counts_rule(logos, missing)]
    write_web(NAME, {
        "version": 1, "max_bytes": L.MAX_BYTES, "max_px": BOX, "max_h": BOX, "rules": rules,
        "reasons": {c: {"text": en, "text_pl": pl} for c, (en, pl) in REASONS.items()},
        "notice": {"text": L.NOTICE[0], "text_pl": L.NOTICE[1]},
        "logos": dict(sorted(logos.items())), "missing": dict(sorted(missing.items())),
    })


def check(web_dir: Path) -> list[tuple[str, str]]:
    web_dir = Path(web_dir)
    path = web_dir / NAME
    if not path.exists():
        return [("NOTE", f"{NAME} not built (run: build club_logos --deps)")]
    doc = json.loads(path.read_text())
    out = L.shape_problems(doc, NAME)
    if any("lacks '" in msg for _, msg in out):
        return out
    problems = L.file_problems(doc, web_dir, FOLDER)
    ppath = web_dir / "places.json"
    if ppath.exists():
        want = set(listed_clubs(json.loads(ppath.read_text())))
        have = set(doc["logos"]) | set(doc["missing"])
        if want - have:
            problems.append(f"{len(want - have)} clubs of places.json are in neither logos nor missing")
        if have - want:
            problems.append(f"{len(have - want)} entries are not clubs of places.json")
    if problems:
        out.append(("FAIL", f"{NAME}: {len(problems)} problems, e.g. {problems[:3]}"))
    else:
        total = sum((web_dir / e["file"]).stat().st_size for e in doc["logos"].values())
        out.append(("PASS", f"{NAME}: {len(doc['logos'])} logos ({total / 1e3:.0f} kB), {len(doc['missing'])} clubs without one"))
    return out
