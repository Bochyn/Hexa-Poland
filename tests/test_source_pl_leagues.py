import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline.sources import pl_leagues as S

FIX = Path(__file__).parent / "fixtures" / "pl_leagues"


def page(name: str) -> str:
    return (FIX / name).read_text(encoding="utf-8")


class ParserTest(unittest.TestCase):
    def test_ekstraklasa_reads_the_flight_data_and_the_town_of_the_plus_code(self):
        self.assertEqual(
            S.parse_ekstraklasa(page("ekstraklasa.html")),
            [{"name": "Lech Poznań", "town": "Poznań"}, {"name": "Cracovia", "town": "Katowice"},
             {"name": "Korona Kielce", "town": "Kielce"}])

    def test_plusliga_takes_name_and_town_without_contact_details(self):
        self.assertEqual(
            S.parse_plusliga(page("plusliga.html")),
            [{"name": "Aluron CMC Warta Zawiercie", "town": "Zawiercie"}, {"name": "Asseco Resovia Rzeszów", "town": "Rzeszów"}])

    def test_town_of_an_address(self):
        self.assertEqual(S._town("ul. Długa 1, 00-950 Warszawa"), "Warszawa")
        self.assertIsNone(S._town("Warszawa"))

    def test_plk_takes_the_logo_links_only_and_no_town(self):
        clubs = S.parse_plk(page("plk.html"))
        self.assertEqual(len(clubs), 2)
        self.assertTrue(all(c["town"] is None for c in clubs))

    def test_superliga_skips_the_template_placeholder(self):
        self.assertEqual([c["name"] for c in S.parse_superliga(page("superliga.html"))], ["Industria Kielce", "Stal Mielec"])

    def test_hockey_reads_the_names_only(self):
        self.assertEqual([c["name"] for c in S.parse_hokej(page("hokej.html"))], ["GKS TYCHY", "KH ENERGA TORUŃ"])

    def test_speedway_uses_only_the_newest_season_links(self):
        self.assertEqual(S.speedway_teams(page("speedway.html")), [("1", "2027"), ("13", "2027")])
        self.assertEqual(S.parse_speedway_team(page("speedway_team_13.html")), "ABRAMCZYK POLONIA Bydgoszcz")


class ProcessTest(unittest.TestCase):
    def test_a_challenge_page_leaves_the_league_out_with_a_reason(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp)
            for lid, _n, _s, _u, rel in S.LEAGUES:
                (raw / rel).write_text("<html>nothing here</html>", encoding="utf-8")
            (raw / S.LEAGUES[0][4]).write_text(page("ekstraklasa.html"), encoding="utf-8")
            (raw / S.LEAGUES[1][4]).write_text("<title>Just a moment...</title>", encoding="utf-8")
            (raw / S.LEAGUES[4][4]).write_text(page("speedway.html"), encoding="utf-8")
            for tid in ("1", "13"):
                (raw / f"speedway_team_{tid}.html").write_text(page(f"speedway_team_{tid}.html"), encoding="utf-8")
            manifest = {rel: {"retrieved": "2026-11-29T00:00:00+00:00"} for *_, rel in S.LEAGUES}
            src = S.PlLeagues()
            with mock.patch.object(S.PlLeagues, "raw_dir", raw), mock.patch.object(S.fetch_core, "read_manifest", return_value=manifest):
                out = src.process()
        self.assertEqual([l["id"] for l in out["leagues"]], ["ekstraklasa", "ekstraliga"])
        self.assertEqual(out["leagues"][0]["season"], "2026/27")
        self.assertEqual(len(out["leagues"][1]["clubs"]), 2)
        reasons = {m["id"]: m["reason"] for m in out["missing"]}
        self.assertEqual(set(reasons), {"plusliga", "plk", "superliga", "hokej"})
        self.assertIn("challenge", reasons["plusliga"])
        self.assertIn("no club names", reasons["plk"])
        json.dumps(out)


if __name__ == "__main__":
    unittest.main()
