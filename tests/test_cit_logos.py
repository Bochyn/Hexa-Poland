import json
import re
import unittest

AT = "@"

from pipeline.build import logos as B
from pipeline.sources import pl_cit_logos as S

SVG = 'xmlns="http://www.w3.org/2000/svg"'


def clean(body: str, attrs: str = 'viewBox="0 0 10 10"') -> str:
    out, why = B.sanitize_svg(f'<svg {SVG} {attrs}>{body}</svg>'.encode())
    assert out is not None, why
    return out


class SanitizerTest(unittest.TestCase):
    def test_chrome_gets_no_route_to_the_network(self):
        from unittest import mock
        seen = []

        class Stop(Exception):
            pass

        def popen(cmd, *a, **k):
            seen.append(cmd)
            raise Stop
        import tempfile
        from pathlib import Path
        png = Path(tempfile.mkdtemp()) / "a.png"
        png.write_bytes(b"\x89PNG\r\n\x1a\n" + bytes(20))
        with mock.patch.object(B.subprocess, "Popen", popen), mock.patch.object(B, "CHROME", Path(__file__)):
            self.assertRaises(Stop, B.chrome_png, png, 8, 8)
        self.assertIn("--proxy-server=127.0.0.1:9", seen[0])

    def test_a_non_finite_viewbox_number_is_refused(self):
        out, why = B.sanitize_svg(f'<svg {SVG} viewBox="0 0 1e400 10"><rect width="1" height="1"/></svg>'.encode())
        self.assertIsNone(out)

    def test_script_and_foreign_object_are_dropped_with_their_content(self):
        out = clean('<script>alert(1)</script><foreignObject><div>x</div></foreignObject><rect width="3" height="3"/>')
        self.assertNotIn("script", out.lower())
        self.assertNotIn("foreignObject", out)
        self.assertIn("<rect", out)

    def test_event_attributes_are_dropped(self):
        out = clean('<rect onclick="x()" ONMOUSEOVER="y()" width="3"/>', 'viewBox="0 0 10 10" onload="z()"')
        self.assertIsNone(re.search(r"\bon\w+\s*=", out, re.I))
        self.assertIn('width="3"', out)

    def test_only_local_fragments_and_data_images_survive_as_links(self):
        out = clean('<use href="#a"/><use xlink:href="https://evil.example/x.svg#a" xmlns:xlink="http://www.w3.org/1999/xlink"/>'
                    '<a href="javascript:alert(1)"><rect width="1" height="1"/></a>'
                    '<image href="data:image/png;base64,iVBORw0KGgo="/><image href="data:text/html;base64,PHNjcmlwdD4="/>'
                    '<image href="//evil.example/p.png"/>')
        self.assertIn('href="#a"', out)
        self.assertIn("data:image/png;base64", out)
        self.assertNotIn("evil.example", out)
        self.assertNotIn("javascript", out)
        self.assertNotIn("text/html", out)
        self.assertEqual(B.svg_problems(out), [])

    def test_doctype_and_entities_are_refused(self):
        evil = ('<?xml version="1.0"?><!DOCTYPE svg [<!ENTITY a "AAAA">]>'
                f'<svg {SVG} viewBox="0 0 1 1"><text>&a;</text></svg>').encode()
        out, why = B.sanitize_svg(evil)
        self.assertIsNone(out)
        self.assertIn("DOCTYPE", why)
        self.assertIsNone(B.sanitize_svg(b'<!ENTITY x "y"><svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1"/>')[0])

    def test_the_stock_editor_doctype_is_dropped_but_an_internal_subset_is_not_accepted(self):
        stock = ('<?xml version="1.0"?><!DOCTYPE svg PUBLIC "-//W3C//DTD SVG 1.1//EN" "http://www.w3.org/Graphics/SVG/1.1/DTD/svg11.dtd">'
                 f'<svg {SVG} viewBox="0 0 1 1"><rect width="1" height="1"/></svg>').encode()
        out, why = B.sanitize_svg(stock)
        self.assertIsNotNone(out, why)
        self.assertNotIn("DOCTYPE", out)
        self.assertEqual(B.svg_problems(out), [])
        sub = stock.replace(b'.dtd">', b'.dtd" [<!ENTITY a "b">]>')
        self.assertIsNone(B.sanitize_svg(sub)[0])

    def test_external_urls_in_styles_are_removed_but_fragments_stay(self):
        out = clean('<style>@import url(https://evil.example/a.css); @font-face{font-family:x;src:url(https://evil.example/f.woff)} '
                    '.a{fill:url(#g);background:url(http://evil.example/p.png)}</style>'
                    '<rect style="fill:url(https://evil.example/x);stroke:red" width="1" height="1"/>'
                    '<rect filter="url(https://evil.example/f)" fill="url(#g)" width="1" height="1"/>')
        self.assertNotIn("evil.example", out)
        self.assertNotIn("@import", out)
        self.assertNotIn("@font-face", out)
        self.assertIn("url(#g)", out)
        self.assertEqual(B.svg_problems(out), [])

    def test_css_escapes_image_set_namespace_and_protocol_relative_urls_are_refused_in_styles(self):
        for css in (r".a{background:\75rl(https://evil.example/p.png)}", r"@\69mport 'x.css';.a{fill:red}", "@import 'x.css';.a{fill:red}",
                    ".a{background:image-set('//evil.example/p.png' 1x)}", ".a{background:-webkit-image-set(url(#a) 1x)}",
                    "@namespace x 'urn:x';.a{fill:red}", ".a{background:url(//evil.example/p.png)}", ".a{fill:url( 'https://e.example/p' )}",
                    ".a{fill:url(#g}", ".a{cursor:u\\rl(x)}"):
            out = clean(f'<style>{css}</style><rect style="{css.replace(chr(34), chr(39))}" width="1" height="1"/>')
            self.assertNotIn("evil.example", out, css)
            self.assertNotIn("image-set", out, css)
            self.assertNotIn("@", out, css)
            self.assertNotIn("\\", out, css)
            self.assertNotIn("style=", out, css)
            self.assertEqual(B.svg_problems(out), [], css)
        out = clean('<rect fill="\\75rl(https://evil.example/x)" filter="url(//evil.example/f)" width="1" height="1"/>')
        self.assertNotIn("evil.example", out)
        self.assertEqual(B.clean_css(".a{fill:url('#g');stroke:url(#h)}"), ".a{fill:url('#g');stroke:url(#h)}")

    def test_the_check_finds_css_that_reaches_outside(self):
        for bad in (r'<svg><style>.a{background:\75rl(x)}</style></svg>', "<svg><style>@import 'a.css';</style></svg>",
                    "<svg><style>.a{background:image-set(x 1x)}</style></svg>", "<svg><style>@namespace x 'y';</style></svg>",
                    '<svg><rect style="fill:url(//e.example/x)"/></svg>', '<svg><rect fill="url(x.svg#a)"/></svg>',
                    '<svg><use href="//e.example/x.svg#a"/></svg>', '<svg><style>.a{x:url(#a)} .b{y:1}\n//e.example</style></svg>'):
            self.assertTrue(B.svg_problems(bad), bad)

    def test_a_deeply_nested_svg_is_refused_not_a_crash(self):
        deep = f'<svg {SVG} viewBox="0 0 1 1">' + "<g>" * 5000 + "</g>" * 5000 + "</svg>"
        out, why = B.sanitize_svg(deep.encode())
        self.assertIsNone(out)
        self.assertIn("nested", why)
        ok = f'<svg {SVG} viewBox="0 0 1 1">' + "<g>" * 30 + "<rect/>" + "</g>" * 30 + "</svg>"
        self.assertIsNotNone(B.sanitize_svg(ok.encode())[0])

    def test_editor_metadata_and_foreign_namespaces_are_dropped(self):
        out, _ = B.sanitize_svg(
            f'<svg {SVG} xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape" '
            'xmlns:sodipodi="http://sodipodi.sourceforge.net/DTD/sodipodi-0.dtd" viewBox="0 0 4 4" inkscape:version="1">'
            '<sodipodi:namedview/><metadata><rdf>x</rdf></metadata><animate attributeName="href" to="http://e.example/"/>'
            '<path inkscape:label="a" d="M0 0\n   L1 1"/></svg>'.encode())
        self.assertNotIn("inkscape", out)
        self.assertNotIn("sodipodi", out)
        self.assertNotIn("metadata", out)
        self.assertNotIn("animate", out)
        self.assertIn('d="M0 0 L1 1"', out)

    def test_viewbox_is_kept_or_made_from_width_and_height_or_the_file_is_refused(self):
        self.assertIn('viewBox="0 0 24 12"', clean("<rect/>", 'width="24px" height="12"'))
        self.assertIn('viewBox="1 2 30 40"', clean("<rect/>", 'viewBox="1 2 30 40" width="100%"'))
        self.assertNotIn("width=", clean("<rect/>", 'viewBox="0 0 5 5" width="100%"'))
        out, why = B.sanitize_svg(f'<svg {SVG}><rect/></svg>'.encode())
        self.assertIsNone(out)
        self.assertIn("viewBox", why)
        self.assertIsNone(B.sanitize_svg(b'<html><body/></html>')[0])
        self.assertIsNone(B.sanitize_svg(b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1"><g></svg>')[0])

    def test_a_viewbox_with_a_negative_origin_is_kept_not_replaced_by_the_size(self):
        out = clean("<rect/>", 'viewBox="-3.47613 -3.47613 283.21626 122.82326" width="1024" height="444"')
        self.assertIn('viewBox="-3.47613 -3.47613 283.21626 122.82326"', out)
        self.assertIn('viewBox="0 0 10 20"', clean("<rect/>", 'viewBox="0,0,10,20"'))
        self.assertEqual(B.svg_box(out), (168, round(168 * 122.82326 / 283.21626)))
        self.assertIn('viewBox="0 0 24 12"', clean("<rect/>", 'viewBox="0 0 -5 0" width="24" height="12"'))

    def test_the_check_finds_what_a_bad_file_still_has(self):
        for bad, what in (("<svg><script>x</script></svg>", "<script"), ('<svg><rect onclick="x"/></svg>', "event"),
                          ('<svg><image href="https://e.example/p.png"/></svg>', "http")):
            self.assertTrue(any(what in p for p in B.svg_problems(bad)), bad)
        self.assertEqual(B.svg_problems(clean('<rect width="1" height="1"/>')), [])


PAGE = """<!doctype html><html><head><base href="https://cdn.example.pl/site/">
<link rel="icon" href="/favicon-16.png" sizes="16x16">
<link rel="icon" href="icon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" sizes="57x57" href="/t57.png">
<link rel="apple-touch-icon" sizes="180x180" href="/t180.png">
<meta property="og:image" content="/img/hero-banner.jpg">
</head><body>
<div class="partners"><img src="/img/partner-logo.png" alt="logo partnera"></div>
<header class="site-header"><a href="/"><img class="brand-logo" src="/img/logo.svg" alt="Firma"></a>
<img src="/img/menu-logo-facebook.png" alt="logo facebook"></header>
<footer><img src="/img/footer-logo.png" alt="logo"></footer>
</body></html>"""


class PickerTest(unittest.TestCase):
    def test_header_logo_comes_first_and_the_icons_of_the_site_only_when_the_page_shows_no_logo(self):
        got = S.pick_logos(PAGE, "https://firma.pl/")
        self.assertEqual([(c["kind"], c["url"]) for c in got], [("header-img", "https://cdn.example.pl/img/logo.svg")])
        bare = PAGE.replace('<img class="brand-logo" src="/img/logo.svg" alt="Firma">', "")
        self.assertEqual([(c["kind"], c["url"]) for c in S.pick_logos(bare, "https://firma.pl/")], [
            ("apple-touch-icon", "https://cdn.example.pl/t180.png"),
            ("apple-touch-icon", "https://cdn.example.pl/t57.png"),
            ("icon", "https://cdn.example.pl/site/icon.svg"),
        ])

    def test_a_logo_of_a_plugin_or_a_consent_banner_is_never_a_candidate_and_the_header_logo_is_taken(self):
        html = ('<header><div class="cookies-baner-header-right"><a href="https://www.deva.pl/"><img src="/assets/addons/cookies-deva/logo-deva.svg"></a></div>'
                '<img src="/wp-content/plugins/x/logo-flag.png" class="logo"><img src="/img/consent/logo.png"><img src="/theme/logo-onetrust.png">'
                '<img class="logo" src="/img/brand.svg"></header>'
                '<link rel="apple-touch-icon" href="/touch.png">')
        self.assertEqual([c["url"] for c in S.pick_logos(html, "https://x.pl/")], ["https://x.pl/img/brand.svg"])
        for word in ("addons", "plugins", "cookies", "consent", "gdpr", "rodo", "cmp", "onetrust", "cookiebot"):
            self.assertEqual(S.plugin_hit(f"/a/{word}/logo.svg"), word)
        self.assertIsNone(S.plugin_hit("/img/srodowisko-logo.svg"))

    def test_client_inside_a_class_name_does_not_exclude_a_logo_but_a_client_logo_does(self):
        ok = '<header><a href="/pl"><img class="NavbarClient__LogoImg-sc fczRiF" src="/images/logo.svg"></a></header>'
        self.assertEqual([c["url"] for c in S.pick_logos(ok, "https://x.pl/")], ["https://x.pl/images/logo.svg"])
        self.assertEqual(S.pick_logos('<header><img class="client-logo" src="/images/logo.svg"></header>', "https://x.pl/"), [])

    def test_a_header_image_in_the_link_to_the_home_page_is_the_logo_even_when_nothing_says_logo(self):
        html = ('<header><a href="https://www.solbet.pl"><img src="/up/sbt-lg-domek.svg" alt=""></a><a href="/oferta"><img src="/up/menu.png"></a></header>'
                '<link rel="icon" href="/up/fav.svg" type="image/svg+xml">')
        self.assertEqual([(c["kind"], c["url"]) for c in S.pick_logos(html, "https://www.solbet.pl/")],
                         [("header-img", "https://www.solbet.pl/up/sbt-lg-domek.svg")])
        self.assertTrue(S.is_home_link("https://x.pl/", "https://x.pl"))
        self.assertFalse(S.is_home_link("https://x.pl/", "/pl/"))
        flags = '<header><a href="/"><img src="/flags/pl.svg"></a><a href="/"><img src="/img/ico-dom.png"></a></header>'
        self.assertEqual(S.pick_logos(flags, "https://x.pl/"), [])
        both = '<header><a href="/"><img src="/img/menu-home.png"></a><a href="/"><img class="logo" src="/img/l.png"></a></header>'
        self.assertEqual([c["url"] for c in S.pick_logos(both, "https://x.pl/")], ["https://x.pl/img/l.png"])
        self.assertFalse(S.is_home_link("https://x.pl/", "https://other.pl/"))
        self.assertFalse(S.is_home_link("https://x.pl/", "/oferta"))

    def test_the_background_image_of_the_header_logo_and_the_logo_the_page_declares_are_candidates(self):
        css = ('<style>body #header .site-title a { text-indent: -9999px; background-image: url(\'https://x.pl/up/logo-kolor.png\'); }'
               '.footer .logo { background: url(/up/foot.png) }</style>')
        got = S.pick_logos(css + '<link rel="icon" href="/cropped-220x220.png" sizes="220x220">', "https://x.pl/")
        self.assertEqual([(c["kind"], c["url"]) for c in got], [("header-css", "https://x.pl/up/logo-kolor.png")])
        ld = ('<script type="application/ld+json">{"@graph":[{"@type":"Organization","logo":{"@id":"https://x.pl/#logo"}},'
              '{"@id":"https://x.pl/#logo","@type":"ImageObject","url":"https://x.pl/up/Firma-logotyp.jpg"}]}</script>')
        self.assertEqual([(c["kind"], c["url"]) for c in S.pick_logos(ld, "https://x.pl/")], [("jsonld-logo", "https://x.pl/up/Firma-logotyp.jpg")])
        for ref in ("https://x.pl/up/surowe-1.jpg", "https://x.pl/up/cropped-favicon.png"):
            self.assertEqual(S.pick_logos('<script type="application/ld+json">{"logo":"%s"}</script>' % ref, "https://x.pl/"), [])
        body = '<div><img src="/media/brand-logo.png" alt="Tymbark logo"></div>'
        self.assertEqual(S.pick_logos(body, "https://x.pl/", "MASPEX SP Z O O"), [])
        self.assertEqual([c["kind"] for c in S.pick_logos(body.replace("brand", "maspex"), "https://x.pl/", "MASPEX SP Z O O")], ["logo-img"])

    def test_a_logo_of_the_brand_the_site_is_named_after_gives_way_to_one_that_names_the_company_else_it_is_doubtful(self):
        page = ('<header><a href="/"><img class="header__logo" src="/dam/lighting-philips-logo.png"></a></header>'
                '<div><img src="/img/signify-logo.svg" alt="Signify logo"></div>')
        name = "SIGNIFY POLAND SPÓŁKA Z OGRANICZONĄ ODPOWIEDZIALNOŚCIĄ"
        got = S.pick_logos(page, "https://www.lighting.philips.pl/", name)
        self.assertEqual([c["url"] for c in got][0], "https://www.lighting.philips.pl/img/signify-logo.svg")
        self.assertNotIn("doubt", got[0])
        alone = S.pick_logos(page.split("<div>")[0], "https://www.lighting.philips.pl/", name)
        self.assertEqual((alone[0]["url"], alone[0]["doubt"]), ("https://www.lighting.philips.pl/dam/lighting-philips-logo.png", "name"))
        self.assertNotIn("doubt", S.pick_logos(page.split("<div>")[0], "https://www.lighting.philips.pl/", "PHILIPS LIGHTING POLAND SP Z O O")[0])

    def test_og_image_only_when_the_file_name_says_logo(self):
        html = '<meta property="og:image" content="https://x.pl/media/Firma-logo.png">'
        self.assertEqual(S.pick_logos(html, "https://x.pl/"), [{"url": "https://x.pl/media/Firma-logo.png", "kind": "og-image", "name_match": False}])
        self.assertEqual(S.pick_logos('<meta property="og:image" content="https://x.pl/media/hero.png">', "https://x.pl/"), [])

    def test_large_or_svg_icons_only(self):
        html = '<link rel="shortcut icon" href="/f.ico"><link rel="icon" href="/big.png" sizes="96x96"><link rel="icon" href="/s.png" sizes="32x32">'
        self.assertEqual([c["url"] for c in S.pick_logos(html, "https://x.pl/")], ["https://x.pl/big.png"])

    def test_lazy_loaded_header_logo_and_data_uris(self):
        html = '<nav><img src="data:image/gif;base64,R0lGOD" data-src="/img/logo.png" alt="logo"></nav><header><img src="data:image/png;base64,AA" alt="logo"></header>'
        self.assertEqual([c["url"] for c in S.pick_logos(html, "https://x.pl/")], ["https://x.pl/img/logo.png"])

    def test_a_page_that_names_nothing_gives_nothing(self):
        self.assertEqual(S.pick_logos("<html><body><script>app()</script><div id=root></div></body></html>", "https://x.pl/"), [])
        self.assertEqual(S.pick_logos("", "https://x.pl/"), [])
        self.assertEqual(S.pick_logos('<header><img src="/a.png" alt="photo"></header>', "https://x.pl/"), [])

    def test_references_are_made_https_and_absolute(self):
        got = S.pick_logos('<header><img src="//static.x.pl/l/logo.svg"></header>', "https://x.pl/")
        self.assertEqual(got[0]["url"], "https://static.x.pl/l/logo.svg")
        got = S.pick_logos('<header><img src="http://x.pl/logo.png"></header>', "https://x.pl/")
        self.assertEqual(got[0]["url"], "https://x.pl/logo.png")


class SiteAndRobotsTest(unittest.TestCase):
    def test_website_as_written_in_a_register(self):
        n = S.normalize_site
        self.assertEqual(n("WWW.ORLEN.PL"), "https://www.orlen.pl/")
        self.assertEqual(n("http://Firma.PL/pl/kontakt?a=1"), "https://firma.pl/")
        self.assertEqual(n("www.a.pl, www.b.pl"), "https://www.a.pl/")
        for bad in (None, "", "brak", "info" + AT + "firma.pl", "javascript:alert(1)", "ftp://x.pl/"):
            self.assertIsNone(n(bad), bad)

    def test_only_public_https_dns_hosts_on_port_443_are_fetched(self):
        n = S.normalize_site
        for bad in ("http://10.0.0.1:8080/", "https://10.0.0.1/", "localhost", "https://localhost/", "https://x.pl:8443/",
                    "https://user" + AT + "x.pl/", "https://[::1]/", "10.0.0.1", "https://x.pl:99999/"):
            self.assertIsNone(n(bad), bad)
        self.assertEqual(n("https://x.pl:443/a"), "https://x.pl/")
        html = ('<header><img class="logo" src="//10.0.0.1:8080/a.png"><img class="logo" src="https://localhost/b.png">'
                '<img class="logo" src="https://shop.pl:8443/c.png"><img class="logo" src="http://10.1.2.3/d.png">'
                '<img class="logo" src="https://user:pw' + AT + 'shop.pl/e.png"><img class="logo" src="/ok/logo.png"></header>')
        urls = [c["url"] for c in S.pick_logos(html, "https://shop.pl/", "Shop")]
        self.assertEqual(urls, ["https://shop.pl/ok/logo.png"])

    def test_robots_disallow_and_allow(self):
        agent = S.fetch_core.USER_AGENT
        deny_all = S.parse_robots("User-agent: *\nDisallow: /\n")
        self.assertFalse(deny_all.can_fetch(agent, "https://x.pl/"))
        self.assertTrue(S.parse_robots("").can_fetch(agent, "https://x.pl/"))
        some = S.parse_robots("User-agent: *\nDisallow: /hidden/\n")
        self.assertTrue(some.can_fetch(agent, "https://x.pl/"))
        self.assertFalse(some.can_fetch(agent, "https://x.pl/hidden/logo.png"))
        ours = S.parse_robots("User-agent: hexa-poland\nDisallow: /\n\nUser-agent: *\nAllow: /\n")
        self.assertFalse(ours.can_fetch(agent, "https://x.pl/"))


class InTemp(S.PlCitLogos):
    @property
    def raw_dir(self):
        return self._tmp


class FakeSource(InTemp):
    def __init__(self, tmp, robots_ok):
        self._tmp = tmp
        self.calls: list[str] = []
        self.robots_ok = robots_ok
        self._online = True
        self._files = set()

    def _allowed(self, url):
        self.calls.append("robots " + url)
        return (True, "") if self.robots_ok else (False, "robots.txt disallows")

    def _get(self, url, rel, *, binary=False):
        self.calls.append("get " + url)
        return None, {"reason": "HTTP 404", "code": 404}


class RobotsConsultedTest(unittest.TestCase):
    def test_robots_is_asked_before_any_website_download(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            src = FakeSource(Path(tmp), robots_ok=False)
            entry, why = src._website("https://shop.pl/", "Shop")
            self.assertIsNone(entry)
            self.assertIn("robots", why)
            self.assertEqual(src.calls, ["robots https://shop.pl/"])
            src = FakeSource(Path(tmp), robots_ok=True)
            src._website("https://shop.pl/", "Shop")
            self.assertEqual(src.calls[:2], ["robots https://shop.pl/", "get https://shop.pl/"])


class RefusalMemoryTest(unittest.TestCase):
    def setUp(self):
        import tempfile
        from pathlib import Path

        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.src = InTemp.__new__(InTemp)
        self.src._tmp = Path(self.tmp.name)
        self.src._online, self.src._force, self.src._status_cache, self.src._status_dirty = True, False, None, False

    def refuse(self, rel, code):
        import urllib.error
        from unittest import mock

        def boom(*a, **k):
            raise urllib.error.HTTPError("https://x.pl/", code, "x", {}, None)
        self.src._dead_hosts = None
        self.src._status().pop(S.BLOCKED_KEY, None)
        with mock.patch.object(S.fetch_core, "download", boom):
            return self.src._get("https://x.pl/", rel)

    def refuse_host(self, host, rel, code):
        import urllib.error
        from unittest import mock

        def boom(*a, **k):
            raise urllib.error.HTTPError(f"https://{host}/", code, "x", {}, None)
        with mock.patch.object(S.fetch_core, "download", boom):
            return self.src._get(f"https://{host}/", rel)

    def test_a_website_refusal_with_503_is_permanent_but_other_5xx_and_open_sources_are_retried(self):
        for rel, code, transient in (("websites/x.pl/index.html", 503, False), ("websites/x.pl/index.html", 403, False),
                                     ("websites/x.pl/a.html", 429, False), ("websites/x.pl/b.html", 500, True),
                                     ("krs/1.json", 503, True), ("wikidata/b.json", 502, True)):
            self.refuse(rel, code)
            self.assertEqual(self.src._status()[rel]["transient"], transient, (rel, code))
        self.assertIn("5xx", S.RULE_TEXTS["skips"][0])
        self.assertIn("503", S.RULE_TEXTS["skips"][0])

    def test_status_is_written_once_at_the_end_not_after_every_refusal(self):
        for i in range(3):
            self.refuse_host(f"h{i}.pl", f"websites/h{i}.pl/{i}.html", 403)
        self.assertFalse(self.src._status_path.exists())
        self.src._save_status()
        import json
        self.assertEqual(len(json.loads(self.src._status_path.read_text())), 3)

    def test_a_503_remembered_by_an_earlier_run_becomes_permanent(self):
        import json
        self.src._status_path.write_text(json.dumps({"websites/x.pl/index.html": {"url": "u", "reason": "HTTP 503", "code": 503, "transient": True, "date": "2026-01-01"}}))
        path, why = self.src._get("https://x.pl/", "websites/x.pl/index.html")
        self.assertIsNone(path)
        self.assertEqual(why["code"], 503)
        self.assertFalse(self.src._status()["websites/x.pl/index.html"]["transient"])

    def hit(self, url, rel, code, headers=None):
        import urllib.error
        from unittest import mock

        calls = []

        def boom(sid, u, *a, **k):
            calls.append(u)
            raise urllib.error.HTTPError(u, code, "x", headers or {}, None)
        with mock.patch.object(S.fetch_core, "download", boom):
            return self.src._get(url, rel), calls

    def test_a_429_from_an_open_host_stops_every_further_request_to_it_and_is_remembered(self):
        import time
        (_, why), calls = self.hit("https://upload.wikimedia.org/a.svg", "commons/a.svg", 429, {"Retry-After": "120"})
        self.assertEqual(len(calls), 1)
        (_, why), calls = self.hit("https://upload.wikimedia.org/b.svg", "commons/b.svg", 200)
        self.assertEqual(calls, [])
        self.assertTrue(why["reason"].startswith("rate limited until"))
        self.assertAlmostEqual(self.src._blocked_until("upload.wikimedia.org"), time.time() + 120, delta=5)
        self.src._save_status()
        self.src._status_cache = None
        (_, why), calls = self.hit("https://upload.wikimedia.org/c.svg", "commons/c.svg", 200)
        self.assertEqual(calls, [])
        (_, why), calls = self.hit("https://commons.wikimedia.org/w", "commons_info/x.json", 200)
        self.assertEqual(len(calls), 1)

    def test_retry_after_as_a_date_and_the_default(self):
        import time
        from email.utils import formatdate

        self.hit("https://a.org/1", "wikidata/1.json", 503, {"Retry-After": formatdate(time.time() + 300, usegmt=True)})
        self.assertAlmostEqual(self.src._blocked_until("a.org"), time.time() + 300, delta=5)
        self.hit("https://b.org/1", "wikidata/1.json", 429)
        self.assertAlmostEqual(self.src._blocked_until("b.org"), time.time() + S.DEFAULT_RETRY_AFTER, delta=5)

    def test_a_refusal_from_a_company_site_ends_the_run_for_that_host_only(self):
        _, calls = self.hit("https://x.pl/", "websites/x.pl/index.html", 403)
        (_, why), calls = self.hit("https://x.pl/logo.png", "websites/x.pl/l.png", 200)
        self.assertEqual(calls, [])
        _, calls = self.hit("https://y.pl/", "websites/y.pl/index.html", 403)
        self.assertEqual(len(calls), 1)


class FilesTest(unittest.TestCase):
    def test_sniff_and_sizes(self):
        png = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + (300).to_bytes(4, "big") + (100).to_bytes(4, "big")
        self.assertEqual(S.sniff(png), "png")
        self.assertEqual(S.image_size(png, "png"), (300, 100))
        self.assertEqual(S.sniff(b"GIF89a" + (20).to_bytes(2, "little") + (10).to_bytes(2, "little")), "gif")
        self.assertEqual(S.image_size(b"GIF89a" + (20).to_bytes(2, "little") + (10).to_bytes(2, "little"), "gif"), (20, 10))
        self.assertEqual(S.sniff(b'\xef\xbb\xbf<?xml version="1.0"?><svg xmlns="x"/>'), "svg")
        self.assertIsNone(S.sniff(b"<!doctype html><html><svg></svg></html>"))
        self.assertIsNone(S.sniff(b"<html><body>captcha</body></html>"))
        jpeg = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00" + b"\x00" * 9 + b"\xff\xc0\x00\x11\x08" + (64).to_bytes(2, "big") + (128).to_bytes(2, "big") + b"\x03"
        self.assertEqual((S.sniff(jpeg), S.image_size(jpeg, "jpeg")), ("jpeg", (128, 64)))
        ico = b"\x00\x00\x01\x00\x02\x00" + bytes([16, 16]) + b"\x00" * 14 + bytes([0, 0]) + b"\x00" * 14
        self.assertEqual(S.image_size(ico, "ico"), (256, 256))
        self.assertIsNone(S.image_size(b"\x00\x00\x01\x00\x00\x00", "ico"))


WD = {"results": {"bindings": [
    {"kind": {"value": "nip"}, "key": {"value": "7740001454"}, "i": {"value": "http://www.wikidata.org/entity/Q1"},
     "logo": {"value": "http://commons.wikimedia.org/wiki/Special:FilePath/Orlen%20logo_2.png"},
     "rank": {"value": "http://wikiba.se/ontology#NormalRank"}, "site": {"value": "https://www.orlen.pl/"}},
    {"kind": {"value": "nip"}, "key": {"value": "7740001454"}, "i": {"value": "http://www.wikidata.org/entity/Q1"},
     "logo": {"value": "http://commons.wikimedia.org/wiki/Special:FilePath/Orlen_logo.svg"},
     "rank": {"value": "http://wikiba.se/ontology#NormalRank"}},
    {"kind": {"value": "nip"}, "key": {"value": "7740001454"}, "i": {"value": "http://www.wikidata.org/entity/Q1"},
     "logo": {"value": "http://commons.wikimedia.org/wiki/Special:FilePath/Old.svg"}, "end": {"value": "2016-01-01T00:00:00Z"},
     "rank": {"value": "http://wikiba.se/ontology#NormalRank"}},
    {"kind": {"value": "krs"}, "key": {"value": "0000008723"}, "i": {"value": "http://www.wikidata.org/entity/Q2"},
     "logo": {"value": "http://commons.wikimedia.org/wiki/Special:FilePath/Erste%20Bank.svg"},
     "rank": {"value": "http://wikiba.se/ontology#DeprecatedRank"}},
    {"kind": {"value": "krs"}, "key": {"value": "0000008723"}, "i": {"value": "http://www.wikidata.org/entity/Q2"},
     "site": {"value": "https://erste.pl/"}},
    {"kind": {"value": "krs"}, "key": {"value": "0000999999"}, "i": {"value": "http://www.wikidata.org/entity/Q3"},
     "logo": {"value": "http://commons.wikimedia.org/wiki/Special:FilePath/Stranger.svg"}},
]}}
GROUP = {"7740001454": {"name": "ORLEN", "krs": "0000028860"}, "8960005673": {"name": "ERSTE", "krs": "0000008723"},
         "1111111111": {"name": "NO ITEM", "krs": None}}


class WikidataTest(unittest.TestCase):
    def test_reply_maps_to_nips_by_identifier_with_the_best_logo_first(self):
        got = S.parse_wikidata(WD, GROUP)
        self.assertEqual(set(got), {"7740001454", "8960005673"})
        self.assertEqual(got["7740001454"]["item"], "Q1")
        self.assertEqual(got["7740001454"]["logos"], ["Orlen logo.svg", "Orlen logo 2.png"])
        self.assertEqual(got["7740001454"]["sites"], ["https://www.orlen.pl/"])
        self.assertEqual(got["8960005673"]["logos"], [])
        self.assertEqual(got["8960005673"]["sites"], ["https://erste.pl/"])

    def test_query_holds_every_nip_and_krs_of_the_group_and_names_the_properties(self):
        q = S.sparql(GROUP)
        for token in ("7740001454", "8960005673", "1111111111", "0000028860", "0000008723", "wdt:P13728", "wdt:P12228", "P154", "P856"):
            self.assertIn(token, q)
        self.assertNotIn('"None"', q)
        url = S.sparql_url(GROUP)
        self.assertTrue(url.startswith("https://query.wikidata.org/sparql?format=json&query="))
        self.assertEqual(S.sparql({"1": {"name": "x", "krs": None}}).count("P12228"), 0)

    def test_commons_reply_gives_licence_author_and_follows_redirects(self):
        reply = {"query": {
            "normalized": [{"from": "File:Orlen logo.svg", "to": "File:Orlen logo.svg"}],
            "redirects": [{"from": "File:Old name.svg", "to": "File:Orlen logo.svg"}],
            "pages": [{"title": "File:Orlen logo.svg", "imageinfo": [{
                "url": "https://upload.wikimedia.org/a/Orlen_logo.svg", "thumburl": "https://upload.wikimedia.org/t/512px-Orlen_logo.svg.png",
                "width": 800, "mime": "image/svg+xml", "descriptionurl": "https://commons.wikimedia.org/wiki/File:Orlen_logo.svg",
                "extmetadata": {"LicenseShortName": {"value": "Public domain"},
                                "Artist": {"value": '<a href="//commons.wikimedia.org/wiki/User:X" title="User:X">Jan &amp; Co</a>'}}}]},
                {"title": "File:Gone.svg", "missing": True}]}}
        got = S.parse_commons(reply)
        self.assertEqual(got["Orlen logo.svg"]["license"], "Public domain")
        self.assertEqual(got["Orlen logo.svg"]["author"], "Jan & Co")
        self.assertEqual(got["Old name.svg"]["url"], got["Orlen logo.svg"]["url"])
        self.assertNotIn("Gone.svg", got)
        self.assertEqual(S.commons_url(["A b.svg", "C.png"]).count("titles=File%3AA+b.svg%7CFile%3AC.png"), 1)


class CountsTest(unittest.TestCase):
    def test_counts_rule_adds_up_and_every_reason_has_a_code_with_both_languages(self):
        logos = {"1": {"origin": "commons"}, "2": {"origin": "website"}, "3": {"origin": "website"}}
        reasons = {"4": "website: robots.txt disallows", "5": "website: bot protection or access refused (HTTP 403)",
                   "6": "no Wikidata logo and no website known", "7": "not fetched yet", "8": "website: the home page names no logo",
                   "9": "Commons: Commons file is application/pdf; website: home page: unreachable (TimeoutError)",
                   "10": 'institution logo or funding banner only (the home page names 2, e.g. "nfosigw")',
                   "11": "website: generic icon of a CMS or hosting service"}
        missing = {n: {"code": B.source_code(r), "reason": r} for n, r in reasons.items()}
        r = B.counts_rule(logos, missing)
        self.assertIn("11 companies: 1 logos from Wikimedia Commons, 2 from company websites, 8 without a logo", r["text"])
        self.assertIn("11 firm", r["text_pl"])
        self.assertEqual([m["code"] for m in missing.values()],
                         ["robots", "bot_protection", "no_source", "not_fetched", "no_logo_named", "unreachable", "institution", "generic_cms"])
        for code in B.REASONS:
            self.assertTrue(all(B.REASONS[code]), code)
        self.assertEqual(B.source_code("website: robots.txt disallows"), B.source_code("robots.txt unavailable (HTTP 500)"))


class TextsTest(unittest.TestCase):
    def test_rule_texts_say_what_a_reader_needs_and_hold_no_code_words(self):
        texts = [t for r in B.rules_texts() for t in (r["text"], r["text_pl"])] + [t for pair in S.RULE_TEXTS.values() for t in pair]
        texts += [t for pair in B.REASONS.values() for t in pair]
        for t in texts:
            self.assertIsNone(re.search(r"`|\bnull\b|\b[\w-]+\.json\b", t), t)
        self.assertEqual({r["id"] for r in B.rules_texts()}, {"institution", "empty", "generic", "limits", "background", "choice", "site"})
        for r in B.rules_texts():
            self.assertTrue(r["text"] and r["text_pl"])
        self.assertIn(str(B.EMPTY_SHARE * 100).rstrip("0").rstrip("."), B.rules_texts()[1]["text"])


def png(rows, rgba=True):
    import struct
    import zlib

    def chunk(k, b):
        return struct.pack(">I", len(b)) + k + b + struct.pack(">I", zlib.crc32(k + b))
    raw = b"".join(b"\x00" + b"".join(bytes(px) for px in row) for row in rows)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", len(rows[0]), len(rows), 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def canvas(w, h, px=(0, 0, 0, 0)):
    return [[px] * w for _ in range(h)]


def paint(rows, x0, y0, x1, y1, px):
    for y in range(y0, y1):
        for x in range(x0, x1):
            rows[y][x] = px
    return rows


class RenderRulesTest(unittest.TestCase):
    def test_blank_image_is_empty(self):
        self.assertEqual(B.render_problem(png(canvas(40, 40)), False)[0], "empty")

    def test_almost_empty_image_is_empty_but_a_real_mark_is_not(self):
        speck = paint(canvas(40, 40), 5, 5, 8, 8, (200, 0, 0, 255))
        self.assertEqual(B.render_problem(png(speck), False)[0], "empty")
        self.assertEqual(B.render_problem(png(paint(canvas(40, 40), 5, 5, 25, 25, (200, 0, 0, 255))), False), ("", ""))

    def test_white_page_with_a_speck_is_empty(self):
        rows = paint(canvas(40, 40, (255, 255, 255, 255)), 5, 5, 7, 7, (0, 0, 0, 255))
        self.assertEqual(B.render_problem(png(rows), False)[0], "empty")

    def test_a_single_flat_colour_over_the_whole_image_is_empty_but_a_black_logo_on_transparency_is_not(self):
        flat = canvas(40, 40, (30, 60, 200, 255))
        self.assertEqual(B.render_problem(png(flat), False), ("empty", "one flat colour"))
        black = paint(canvas(40, 40), 4, 4, 36, 36, (0, 0, 0, 255))
        self.assertEqual(B.render_problem(png(black), False), ("", ""))

    def test_a_letter_favicon_is_generic_but_the_same_shape_in_the_header_and_a_solid_symbol_are_not(self):
        letter = paint(paint(canvas(40, 40), 4, 4, 36, 36, (150, 150, 150, 255)), 8, 8, 32, 32, (0, 0, 0, 0))
        self.assertEqual(B.render_problem(png(letter), False, favicon=True)[0], "generic_letter")
        self.assertEqual(B.render_problem(png(letter), False, favicon=False), ("", ""))
        solid = paint(canvas(40, 40), 4, 4, 36, 36, (150, 0, 0, 255))
        self.assertEqual(B.render_problem(png(solid), False, favicon=True), ("", ""))
        two = paint(paint(canvas(40, 40), 2, 2, 16, 38, (150, 0, 0, 255)), 22, 2, 38, 38, (150, 0, 0, 255))
        self.assertEqual(B.render_problem(png(two), False, favicon=True), ("", ""))

    def test_white_only_ink_on_transparency_is_near_white(self):
        self.assertEqual(B.render_problem(png(paint(canvas(40, 40), 4, 4, 30, 30, (255, 255, 255, 255))), False)[0], "near_white")


class NearWhiteTest(unittest.TestCase):
    def test_faint_edges_and_a_small_colour_do_not_make_a_white_logo_visible(self):
        rows = paint(canvas(60, 40), 4, 4, 56, 36, (150, 150, 150, 26))
        rows = paint(rows, 8, 8, 52, 32, (255, 255, 255, 255))
        rows = paint(rows, 8, 8, 12, 12, (236, 0, 139, 255))
        self.assertGreaterEqual(B.png_stats(png(rows))["light"], B.LIGHT_ONLY)
        self.assertEqual(B.render_problem(png(rows), False)[0], "near_white")
        dark = paint(paint(canvas(60, 40), 8, 8, 52, 32, (255, 255, 255, 255)), 8, 8, 30, 32, (20, 20, 20, 255))
        self.assertEqual(B.render_problem(png(dark), False), ("", ""))


class SvgLossTest(unittest.TestCase):
    def test_a_rewrite_that_draws_less_or_moves_the_drawing_is_a_loss(self):
        full = png(paint(canvas(40, 40), 2, 2, 38, 38, (0, 0, 0, 255)))
        same = png(paint(canvas(40, 40), 2, 2, 38, 38, (0, 0, 0, 255)))
        corner = png(paint(canvas(40, 40), 2, 2, 12, 12, (0, 0, 0, 255)))
        self.assertEqual(B.ink_lost(full, same), "")
        self.assertIn("draws", B.ink_lost(full, corner))
        self.assertIn("draws", B.ink_lost(full, png(canvas(40, 40))))
        self.assertEqual(B.ink_lost(png(canvas(40, 40)), corner), "")

    def test_process_file_drops_an_svg_whose_rewrite_lost_its_drawing(self):
        import tempfile
        from pathlib import Path
        from unittest import mock

        svg = f'<svg {SVG} viewBox="0 0 20 10"><rect x="3" y="2" width="14" height="6" fill="#c00"/></svg>'
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "a.svg"
            f.write_text(svg)
            self.assertEqual(B.process_file(f)[0], "png")
            broken = f'<svg {SVG} viewBox="0 0 20 10"><rect x="3" y="2" width="7" height="6" fill="#c00"/></svg>'
            with mock.patch.object(B, "sanitize_svg", return_value=(broken, "")):
                self.assertEqual(B.process_file(f)[2], "svg_loss")


def pixels(data):
    w, h, rgba = B.png_pixels(data)
    return w, h, lambda x, y: tuple(rgba[4 * (y * w + x):4 * (y * w + x) + 4])


class BackgroundTest(unittest.TestCase):
    WHITE = (255, 255, 255, 255)

    def on_white(self, **kw):
        rows = paint(canvas(40, 30, self.WHITE), 12, 8, 28, 22, (200, 20, 20, 255))
        return paint(rows, 18, 12, 22, 16, self.WHITE)

    def test_a_white_border_becomes_transparent_and_the_mark_and_the_white_inside_it_stay(self):
        out, lost = B.remove_light_background(png(self.on_white()))
        w, h, at = pixels(out)
        self.assertEqual(at(0, 0)[3], 0)
        self.assertEqual(at(39, 29)[3], 0)
        self.assertEqual(at(5, 15)[3], 0)
        self.assertEqual(at(13, 9), (200, 20, 20, 255))
        self.assertEqual(at(20, 14), self.WHITE)
        self.assertEqual(lost, 0)

    def test_a_coloured_or_dark_border_is_not_a_background(self):
        for colour in ((20, 60, 160, 255), (0, 0, 0, 255), (200, 20, 30, 255)):
            src = png(paint(canvas(40, 30, colour), 12, 8, 28, 22, self.WHITE))
            out, lost = B.remove_light_background(src)
            self.assertEqual(pixels(out)[2](0, 0), colour)
            self.assertEqual(pixels(out)[2](20, 15), self.WHITE)
            self.assertEqual(out[25], 6)
        rows = self.on_white()
        rows[0][0] = (20, 60, 160, 255)
        out = B.remove_light_background(png(rows))[0]
        self.assertEqual(pixels(out)[2](5, 15), self.WHITE)

    def test_the_soft_edge_leaves_no_white_fringe(self):
        rows = canvas(40, 30, self.WHITE)
        for y in range(30):
            for x, v in ((13, 245), (14, 200)):
                rows[y][x] = (v, v, v, 255)
            for x in range(15, 26):
                rows[y][x] = (0, 0, 0, 255)
            for x, v in ((26, 200), (27, 245)):
                rows[y][x] = (v, v, v, 255)
        w, h, at = pixels(B.remove_light_background(png(rows))[0])
        partial = [at(x, 10) for x in range(40) if 0 < at(x, 10)[3] < 255]
        self.assertTrue(partial)
        for r, g, b, a in partial:
            self.assertLess(min(r, g, b), B.BG_WHITE, (r, g, b, a))
        self.assertEqual(at(12, 10)[3], 0)
        self.assertEqual(at(20, 10), (0, 0, 0, 255))

    def test_a_drawing_as_light_as_its_background_is_lost_and_refused(self):
        rows = paint(paint(canvas(40, 30, self.WHITE), 2, 2, 22, 12, (240, 240, 240, 255)), 24, 16, 38, 24, (0, 0, 0, 255))
        out, lost = B.remove_light_background(png(rows))
        self.assertGreater(lost, B.BG_LOSS)
        self.assertEqual(B.finish_render(png(rows), False, False)[1], "bg_loss")
        self.assertIsNotNone(B.finish_render(png(self.on_white()), False, False)[0])

    def test_an_svg_gives_a_png_with_an_alpha_channel_that_fits_the_box_and_a_white_rect_is_not_kept(self):
        import tempfile
        from pathlib import Path

        svg = (f'<svg {SVG} viewBox="0 0 40 10"><rect width="40" height="10" fill="#fff"/>'
               '<rect x="4" y="2" width="20" height="6" fill="#c00"/></svg>')
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "a.svg"
            f.write_text(svg)
            ext, data, _, _ = B.process_file(f)
        self.assertEqual(ext, "png")
        self.assertEqual(data[25], 6)
        w, h, at = pixels(data)
        self.assertEqual((w, h), (168, 42))
        self.assertEqual(at(1, 1)[3], 0)
        self.assertEqual(at(40, 20), (204, 0, 0, 255))


class PngBytesTest(unittest.TestCase):
    def test_compressed_bytes_that_spell_an_email_address_are_avoided(self):
        import zlib
        from unittest import mock

        real = zlib.compress
        levels = []

        def compress(raw, level=-1):
            levels.append(level)
            return real(raw, level) + (b"x" + AT.encode() + b"UT.r" if level == 9 else b"")
        with mock.patch.object(B.zlib, "compress", compress):
            out = B.rgba_png(4, 4, bytes(64))
        self.assertNotIn(b"@", out)
        self.assertEqual(levels[:2], [9, 8])


class FileRulesTest(unittest.TestCase):
    def setUp(self):
        import tempfile
        from pathlib import Path

        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def test_a_website_bitmap_under_64_px_is_a_tiny_favicon_but_commons_keeps_down_to_48(self):
        f = self.dir / "a.png"
        f.write_bytes(png(paint(canvas(56, 56), 4, 4, 40, 40, (0, 0, 0, 255))))
        self.assertEqual(B.process_file(f, website=True)[2], "generic_tiny")
        f.write_bytes(png(canvas(30, 30)))
        self.assertEqual(B.process_file(f, website=False)[2], "too_small")

    def test_an_svg_over_the_size_limit_is_dropped(self):
        f = self.dir / "a.svg"
        f.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><path d="M0 0h10v10H0z' + " M1 1" * B.MAX_BYTES + '"/></svg>')
        self.assertEqual(B.process_file(f)[2], "too_big")

    def test_the_same_file_on_unrelated_sites_is_shared_but_one_group_site_keeps_it(self):
        files = {"1": ("aa", "https://www.alfa.pl/"), "2": ("aa", "https://beta.com.pl/"), "3": ("bb", "https://www.alfa.pl/"),
                 "4": ("cc", "https://shop.gamma.pl/"), "5": ("cc", "https://www.gamma.pl/")}
        self.assertEqual(B.shared_files(files), {"1", "2"})

    def test_registered_domain_keeps_one_more_label_under_a_second_level_suffix(self):
        d = B.registered_domain
        self.assertEqual(d("https://www.alfa.com.pl/a"), "alfa.com.pl")
        self.assertEqual(d("https://shop.alfa.com.pl/"), "alfa.com.pl")
        self.assertEqual(d("https://www.gerresheimer.opakowania.biz.pl/"), "opakowania.biz.pl")
        self.assertEqual(d("https://bumar.gliwice.pl/"), "bumar.gliwice.pl")
        self.assertEqual(d("https://www.x.co.uk/"), "x.co.uk")
        self.assertEqual(d("https://www.alfa.pl/"), "alfa.pl")
        self.assertEqual(d("https://x.com.pl/"), "x.com.pl")
        files = {"1": ("aa", "https://www.alfa.com.pl/"), "2": ("aa", "https://beta.com.pl/"), "3": ("aa", "https://shop.beta.com.pl/")}
        self.assertEqual(B.shared_files(files), {"1", "2", "3"})

    def test_one_bad_file_is_a_recorded_bad_image_and_a_broken_chrome_keeps_the_old_logos(self):
        import tempfile
        from pathlib import Path
        from unittest import mock

        finance = {"cities": {"c": {"cit": {"companies": [{"nip": "1111111111"}, {"nip": "2222222222"}]}}}}
        entry = {"origin": "website", "file": "x.png", "source_url": "https://a.pl/l.png", "page_url": "https://a.pl/", "license": None,
                 "author": None, "kind": "header-img", "name_match": True}
        interim = {"entries": {"1111111111": entry, "2222222222": dict(entry)}, "names": {"1111111111": "A", "2222222222": "B"}}
        with tempfile.TemporaryDirectory() as tmp:
            web = Path(tmp)
            (web / "finance.json").write_text(json.dumps(finance))
            (web / "logos").mkdir()
            (web / "pl_cit_logos").mkdir()
            (web / "pl_cit_logos" / "x.png").write_bytes(b"raw")
            (web / "logos.json").write_text(json.dumps({"logos": {"1111111111": {}, "2222222222": {}}}))
            (web / "logos" / "1111111111.png").write_bytes(b"old")

            def patched(process):
                return mock.patch.multiple(B, WEB_DATA=web, RAW=web, load_interim=lambda _id: interim, process_file=process,
                                           write_web=lambda name, doc: (web / name).write_text(json.dumps(doc)))
            def chrome_down(path, **kw):
                raise B.ChromeError("no PNG")
            with patched(chrome_down), self.assertRaises(RuntimeError):
                B.build()
            self.assertEqual((web / "logos" / "1111111111.png").read_bytes(), b"old")
            self.assertEqual(set(json.loads((web / "logos.json").read_text())["logos"]), {"1111111111", "2222222222"})
            n = {"i": 0}

            def one_bad(path, **kw):
                n["i"] += 1
                if n["i"] == 1:
                    raise ValueError("bad ico")
                return "png", b"\x89PNGnew", "", ""
            with patched(one_bad):
                B.build()
            doc = json.loads((web / "logos.json").read_text())
            self.assertEqual(doc["missing"]["1111111111"]["code"], "bad_image")
            self.assertEqual(list(doc["logos"]), ["2222222222"])

    def _build_with(self, entries, names, results):
        import tempfile
        from pathlib import Path
        from unittest import mock

        finance = {"cities": {"c": {"cit": {"companies": [{"nip": n} for n in entries]}}}}
        with tempfile.TemporaryDirectory() as tmp:
            web = Path(tmp)
            (web / "finance.json").write_text(json.dumps(finance))
            (web / "pl_cit_logos").mkdir()
            for name in results:
                (web / "pl_cit_logos" / name).write_bytes(name.encode())

            def process(path, **kw):
                return results[path.name]
            with mock.patch.multiple(B, WEB_DATA=web, RAW=web, load_interim=lambda _id: {"entries": entries, "names": names}, process_file=process,
                                     write_web=lambda name, doc: (web / name).write_text(json.dumps(doc))):
                B.build()
            return json.loads((web / "logos.json").read_text())

    def _entry(self, **kw):
        return {"origin": "website", "file": "a.png", "source_url": "https://a.pl/logo.png", "page_url": "https://a.pl/", "license": None,
                "author": None, "kind": "header-img", "name_match": True, "site_match": "name", **kw}

    def test_a_near_white_logo_gives_way_to_an_alternate_of_the_page_and_without_one_it_is_dropped(self):
        alt = {"file": "b.png", "source_url": "https://a.pl/logo-dark.png", "kind": "logo-img", "name_match": True}
        ok = ("png", b"\x89PNGx", "", "")
        white = (None, None, "near_white", "near-white only")
        doc = self._build_with({"1111111111": self._entry(alternates=[alt]), "2222222222": self._entry(file="c.png"),
                                "3333333333": self._entry(file="d.png", alternates=[alt])},
                               {"1111111111": "A", "2222222222": "B", "3333333333": "C"}, {"a.png": white, "b.png": ok, "c.png": white, "d.png": ok})
        self.assertEqual(doc["logos"]["1111111111"]["source_url"], "https://a.pl/logo-dark.png")
        self.assertEqual(doc["missing"]["2222222222"]["code"], "near_white")
        self.assertEqual(doc["logos"]["3333333333"]["source_url"], "https://a.pl/logo.png")

    def test_a_website_whose_company_is_not_shown_on_it_has_no_logo_and_a_doubt_is_published(self):
        ok = ("png", b"\x89PNGx", "", "")
        doc = self._build_with({"1111111111": self._entry(site_match=None), "2222222222": self._entry(file="c.png", doubt="name"),
                                "3333333333": self._entry(file="d.png", site_match="krs")},
                               {"1111111111": "A", "2222222222": "B", "3333333333": "C"}, {"a.png": ok, "c.png": ok, "d.png": ok})
        self.assertEqual(doc["missing"]["1111111111"]["code"], "site_unverified")
        self.assertEqual(doc["logos"]["2222222222"]["doubt"], "name")
        self.assertNotIn("doubt", doc["logos"]["3333333333"])
        for code in ("site_unverified", "svg_loss"):
            self.assertTrue(all(doc["reasons"][code].values()))

    def test_chrome_that_hangs_or_writes_nothing_is_an_error_not_a_blank_logo(self):
        import tempfile
        from pathlib import Path
        from unittest import mock

        with tempfile.TemporaryDirectory() as tmp:
            img = Path(tmp) / "a.png"
            img.write_bytes(png(canvas(8, 8, (0, 0, 0, 255))))
            fake = Path(tmp) / "chrome"
            for script, timeout in (("#!/bin/sh\nexit 1\n", 30), ("#!/bin/sh\nexit 0\n", 30), ("#!/bin/sh\nsleep 30 &\nsleep 30\n", 1)):
                fake.write_text(script)
                fake.chmod(0o755)
                with mock.patch.multiple(B, CHROME=fake, CHROME_TIMEOUT=timeout), self.assertRaises(B.ChromeError):
                    B.chrome_png(img, 8, 8)


class ServedSource(InTemp):
    def __init__(self, tmp, pages):
        self._tmp, self.pages, self.asked = tmp, pages, []
        self._online, self._files = True, set()

    def _allowed(self, url):
        return True, ""

    def _get(self, url, rel, *, binary=False):
        self.asked.append(url)
        if url not in self.pages:
            return None, {"reason": "HTTP 404", "code": 404}
        dest = self._tmp / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(self.pages[url] if isinstance(self.pages[url], bytes) else self.pages[url].encode())
        return dest, None


class SiteVerificationTest(unittest.TestCase):
    def test_the_nip_is_found_with_dashes_spaces_or_dots_and_the_krs_with_or_without_leading_zeros(self):
        f = S.identifier_found
        for text in ("NIP: 8250004049", "NIP 825-000-40-49", "NIP 825 000 40 49", "<b>NIP</b>: 825-00-04-049", "825.000.40.49"):
            self.assertEqual(f(text, "8250004049", None), "nip", text)
        for text in ("KRS 0000159776", "wpisana pod numerem 0000159776", "KRS: 159776", "KRS nr 000159776"):
            self.assertEqual(f(text, None, "0000159776"), "krs", text)
        for text in ("tel. 8250004049123", "18250004049", "numer 159776 zamówienia", "825000404"):
            self.assertIsNone(f(text, "8250004049", "0000159776"), text)

    def test_a_site_is_the_companys_when_the_domain_or_the_file_shares_a_word_with_the_name(self):
        r = S.related_to_name
        self.assertTrue(r('PRZEDSIĘBIORSTWO ZAOPATRZENIA APTEK "MULTI PHARME" SPÓŁKA AKCYJNA', "https://www.multipharme.pl/", "https://www.multipharme.pl/img/logo.png"))
        self.assertTrue(r("PRYMAT SPÓŁKA Z OGRANICZONĄ ODPOWIEDZIALNOŚCIĄ", "https://www.prymat.pl/", "https://cdn.x.pl/a.svg"))
        self.assertTrue(r("ERKADO SP Z O O", "https://cdn.other.pl/", "https://cdn.other.pl/erkado-logo.png"))
        self.assertTrue(r("POŁUDNIOWY KONCERN WĘGLOWY SPÓŁKA AKCYJNA", "https://www.pkw-sa.pl/", "https://www.pkw-sa.pl/l.svg"))
        self.assertFalse(r("'PODLASIE' SPÓŁKA AKCYJNA", "https://www.vancargo.com/", "https://www.vancargo.com/images/logo.svg"))

    def test_the_pages_to_read_are_contact_then_privacy_then_about_on_the_same_site_at_most_two(self):
        html = ('<a href="/o-nas">O nas</a><a href="/kto-nas">Kto nas poleca</a><a href="https://other.pl/kontakt">Kontakt</a>'
                '<a href="/polityka-prywatnosci">Polityka prywatności</a><a href="/pl/kontakt/">Kontakt</a><a href="/blog">Blog</a>')
        self.assertEqual(S.verify_links(html, "https://x.pl/"), ["https://x.pl/pl/kontakt/", "https://x.pl/polityka-prywatnosci"])

    def test_a_site_unrelated_to_the_name_is_checked_on_the_home_page_and_two_subpages_only(self):
        import tempfile
        from pathlib import Path

        home = ('<header><img class="logo" src="/images/vancargo-logo.svg"></header><a href="/kontakt">Kontakt</a><a href="/polityka-prywatnosci">Polityka</a>'
                '<a href="/o-nas">O nas</a>')
        with tempfile.TemporaryDirectory() as tmp:
            pages = {"https://www.vancargo.com/": home, "https://www.vancargo.com/images/vancargo-logo.svg": '<svg xmlns="http://www.w3.org/2000/svg"/>',
                     "https://www.vancargo.com/kontakt": "adres", "https://www.vancargo.com/polityka-prywatnosci": "NIP 825-000-40-49",
                     "https://www.vancargo.com/o-nas": "NIP 8250004049"}
            src = ServedSource(Path(tmp), dict(pages))
            entry, _ = src._website("https://www.vancargo.com/", "'PODLASIE' SPÓŁKA AKCYJNA", "8250004049", "0000159776")
            self.assertEqual(entry["site_match"], "nip")
            self.assertNotIn("doubt", entry)
            self.assertNotIn("https://www.vancargo.com/o-nas", src.asked)
            src = ServedSource(Path(tmp), {**pages, "https://www.vancargo.com/polityka-prywatnosci": "nic"})
            entry, _ = src._website("https://www.vancargo.com/", "'PODLASIE' SPÓŁKA AKCYJNA", "8250004049", "0000159776")
            self.assertIsNone(entry["site_match"])
            self.assertEqual(entry["doubt"], "name")
            src = ServedSource(Path(tmp), dict(pages))
            entry, _ = src._website("https://www.vancargo.com/", "VANCARGO SPÓŁKA AKCYJNA", "8250004049", "0000159776")
            self.assertEqual(entry["site_match"], "name")
            self.assertNotIn("https://www.vancargo.com/kontakt", src.asked)

    def test_other_logos_of_the_page_are_kept_as_alternates_but_never_an_icon(self):
        import tempfile
        from pathlib import Path

        home = ('<header><img src="/img/logo.png" alt="logo"></header><footer></footer><div><img src="/up/firma_logo_dark.png"></div>'
                '<link rel="icon" href="/f.svg" type="image/svg+xml">')
        png_bytes = png(canvas(60, 60, (0, 0, 0, 255)))
        with tempfile.TemporaryDirectory() as tmp:
            src = ServedSource(Path(tmp), {"https://firma.pl/": home, "https://firma.pl/img/logo.png": png_bytes,
                                           "https://firma.pl/up/firma_logo_dark.png": png_bytes, "https://firma.pl/f.svg": "<svg/>"})
            entry, _ = src._website("https://firma.pl/", "FIRMA SP Z O O", "1", None)
            self.assertEqual([a["source_url"] for a in entry["alternates"]], ["https://firma.pl/up/firma_logo_dark.png"])


class InstitutionTest(unittest.TestCase):
    def test_funding_and_institution_words_are_found_in_file_names_and_image_proxies(self):
        for text in ("logo-nfosigw.png", "Fundusze_Europejskie_logo.svg", "logo_ue_e5079d43bf.png", "UE-flag.png", "logo_NCBR_ca9b50a3b4.svg",
                     "dofinansowanie-KPO.jpg", "NFO_Si_GW_logo_full_color_horizontal_RGB.png", "logo_krajowe_8d80d69dfc.png", "Rzeczpospolita-Polska.png", "logo POIR EFRR.png"):
            self.assertIsNotNone(S.institution_hit(text), text)
        for text in ("logo.svg", "logo-queue.png", "firma-logo.png", "venue.png", "bgkk.png"):
            self.assertIsNone(S.institution_hit(text), text)
        self.assertEqual(S.file_text("https://maspex.com/_next/image?url=%2Fassets%2Ffiles%2Flogo_ue_e5.png&w=1920"), "image logo_ue_e5.png")
        self.assertEqual(S.institution_hit(S.file_text("https://maspex.com/_next/image?url=%2Fassets%2Ffiles%2Flogo_ue_e5.png&w=1920")), "ue")

    def test_a_word_of_the_companys_own_name_is_exempt(self):
        self.assertIsNone(S.institution_hit("logo-unia.png", "UNIA SPÓŁKA Z OGRANICZONĄ ODPOWIEDZIALNOŚCIĄ"))
        self.assertEqual(S.institution_hit("logo-unia.png", "MASPEX SPÓŁKA AKCYJNA"), "unia")

    def test_the_picker_drops_banners_by_file_name_alt_class_and_surrounding_link_and_reports_them(self):
        html = """<header>
          <a href="https://www.gov.pl/web/nfosigw"><img src="/a/partner1.png" class="logo"></a>
          <img src="/a/banner.png" alt="logo Unia Europejska">
          <div class="logo-fundusze"><img src="/a/b2.png" alt="logo"></div>
          <a href="/pl/fundusze-europejskie"><img src="/a/b3.png" alt="logo"></a>
          <img src="/a/logo-nfosigw.png" alt="logo">
        </header>"""
        rejected = []
        self.assertEqual(S.pick_logos(html, "https://x.pl/", "FIRMA", rejected), [])
        self.assertEqual(len(rejected), 4)
        self.assertEqual([r["word"] for r in rejected][-1], "nfosigw")

    def test_a_file_that_names_the_company_comes_first(self):
        html = '<header><img src="/img/logo-other.svg" alt="logo"><img src="/img/Maspex-logo.png" alt="logo"></header>'
        got = S.pick_logos(html, "https://x.pl/", "MASPEX FOOD SPÓŁKA Z OGRANICZONĄ ODPOWIEDZIALNOŚCIĄ")
        self.assertEqual([(c["url"], c["name_match"]) for c in got], [("https://x.pl/img/Maspex-logo.png", True), ("https://x.pl/img/logo-other.svg", False)])

    def test_cms_and_hosting_default_icons_are_recognised(self):
        self.assertIsNotNone(S.generic_url("https://x.pl/wp-includes/images/w-logo-blue.png"))
        self.assertIsNotNone(S.generic_url("https://x.pl/cdn/shopifycloud/shop-favicon.png"))
        self.assertIsNone(S.generic_url("https://x.pl/wp-content/uploads/logo.png"))


class CheckPngOnlyTest(unittest.TestCase):
    def check_with(self, name, data):
        import tempfile
        from pathlib import Path

        reasons = {"x": {"text": "a", "text_pl": "b"}}
        with tempfile.TemporaryDirectory() as tmp:
            web = Path(tmp)
            (web / "logos").mkdir()
            (web / "logos" / name).write_bytes(data)
            doc = {"version": 3, "max_bytes": 49152, "max_px": 168, "max_h": 84, "rules": [{"text": "a", "text_pl": "b"}], "reasons": reasons,
                   "notice": {"text": "a", "text_pl": "b"}, "missing": {},
                   "logos": {"1234567890": {"file": f"logos/{name}", "origin": "website", "license": None}}}
            (web / "logos.json").write_text(json.dumps(doc))
            return B.check(web)[0][0]

    def test_only_a_png_with_alpha_in_the_box_passes(self):
        good = png(paint(canvas(168, 84), 4, 4, 100, 60, (0, 0, 0, 255)))
        self.assertEqual(self.check_with("1234567890.png", good), "PASS")
        self.assertEqual(self.check_with("1234567890.svg", b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1"/>'), "FAIL")
        self.assertEqual(self.check_with("1234567890.png", png(canvas(168, 85))), "FAIL")
        self.assertEqual(self.check_with("1234567890.png", png(canvas(169, 10))), "FAIL")
        no_alpha = bytearray(good)
        no_alpha[25] = 2
        self.assertEqual(self.check_with("1234567890.png", bytes(no_alpha)), "FAIL")


class BuiltFileTest(unittest.TestCase):
    def test_built_logos_json_matches_the_contract_when_present(self):
        from pipeline.core.paths import WEB_DATA

        path = WEB_DATA / "logos.json"
        if not path.exists():
            self.skipTest("logos.json not built")
        self.assertEqual([x for x in B.check(WEB_DATA) if x[0] in ("FAIL", "WARN")], [])
        doc = json.loads(path.read_text())
        self.assertEqual(set(doc["notice"]), {"text", "text_pl"})


if __name__ == "__main__":
    unittest.main()


class ManualListTest(unittest.TestCase):
    CODES = {"no_source", "site_unverified"}

    def test_both_kinds_of_row_are_read_and_invalid_rows_refuse_the_list(self):
        ok = S.read_manual({
            "choices": [{"nip": "1234567890", "wikidata": "Q1", "relation": "group", "why": "group site x.pl"},
                        {"nip": "2234567890", "site": "https://y.pl/", "relation": "own", "why": "NIP in the footer"}],
            "rejections": [{"nip": "3234567890", "code": "no_source", "reason": "only a brand", "reason_pl": "tylko marka"}]}, self.CODES)
        self.assertEqual(set(ok["choices"]), {"1234567890", "2234567890"})
        self.assertEqual(set(ok["rejections"]), {"3234567890"})
        good = {"nip": "1234567890", "wikidata": "Q1", "relation": "own", "why": "x.pl"}
        for bad in ({**good, "nip": "123"}, {**good, "site": "https://y.pl/"}, {**good, "relation": "brand"}, {**good, "why": " "},
                    {**good, "wikidata": "item"}, {k: v for k, v in good.items() if k != "wikidata"}):
            with self.assertRaises(ValueError):
                S.read_manual({"choices": [bad]}, self.CODES)
        with self.assertRaises(ValueError):
            S.read_manual({"rejections": [{"nip": "3234567890", "code": "other", "reason": "a", "reason_pl": "b"}]}, self.CODES)
        with self.assertRaises(ValueError):
            S.read_manual({"rejections": [{"nip": "3234567890", "code": "no_source", "reason": "a"}]}, self.CODES)
        with self.assertRaises(ValueError):
            S.read_manual({"choices": [good], "rejections": [{"nip": "1234567890", "code": "no_source", "reason": "a", "reason_pl": "b"}]}, self.CODES)

    def item(self, country="Q36", site="https://www.pge.pl/", label="PGE", logo="PGE logo.svg"):
        claims = {S.P_LOGO: [{"rank": "normal", "mainsnak": {"datavalue": {"value": logo}}}]} if logo else {}
        if country:
            claims[S.P_COUNTRY] = [{"mainsnak": {"datavalue": {"value": {"id": country}}}}]
        if site:
            claims[S.P_SITE] = [{"mainsnak": {"datavalue": {"value": site}}}]
        return {"entities": {"Q1": {"labels": {"en": {"value": label}} if label else {}, "claims": claims}}}

    def test_a_wikidata_choice_fails_on_a_mismatched_country_or_website(self):
        judge = lambda reply, rel="own", why="group site pge.pl": S.judge_item(reply, "Q1", "PGE DYSTRYBUCJA SPÓŁKA AKCYJNA", rel, why)
        self.assertEqual(judge(self.item()), ("PGE logo.svg", ""))
        self.assertIn("country", judge(self.item(country="Q183"))[1])
        self.assertEqual(judge(self.item(country="Q183"), "group")[0], "PGE logo.svg")
        self.assertIn("website", judge(self.item(site="https://other.com/"))[1])
        self.assertIsNone(judge(self.item(label=None))[0])
        self.assertIsNone(judge(self.item(logo=None))[0])
        self.assertEqual(judge(self.item(site=None))[0], "PGE logo.svg")
        self.assertIsNone(judge(self.item(site=None, label="Acme"))[0])
        self.assertEqual(judge(self.item(site=None, label="Acme"), "group", "the Acme group")[0], "PGE logo.svg")
        self.assertIsNone(judge(self.item(site=None, label="Acme"), "group", "the Beta group")[0])

    def test_a_site_choice_fails_without_the_nip_or_krs_and_passes_with_it(self):
        import tempfile
        from pathlib import Path

        page = '<html><body><header><a href="/"><img src="/logo.svg" alt="logo"></a></header><p>{}</p></body></html>'

        class Site(InTemp):
            def __init__(self, tmp, text):
                self._tmp, self._online, self._force, self._files, self.text = Path(tmp), True, False, set(), text

            def _allowed(self, url):
                return True, ""

            def _get(self, url, rel, *, binary=False):
                dest = self._tmp / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(b"<svg xmlns='http://www.w3.org/2000/svg'/>" if binary else page.format(self.text).encode())
                return dest, None

        row = {"nip": "1234567890", "site": "https://acme.pl/", "relation": "own", "why": "x"}
        c = {"name": "ACME SPÓŁKA AKCYJNA", "krs": "0000012345"}
        with tempfile.TemporaryDirectory() as tmp:
            entry, code, why = Site(tmp, "Acme, ul. Długa 1")._manual_site(row, c)
            self.assertIsNone(entry)
            self.assertEqual(code, "site_unverified")
            entry, code, _ = Site(tmp, "NIP 123-456-78-90")._manual_site(row, c)
            self.assertEqual(entry["site_match"], "nip")
            entry, _, _ = Site(tmp, "KRS 12345")._manual_site(row, c)
            self.assertEqual(entry["site_match"], "krs")
