import contextlib
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline.core import fetch, source
from pipeline.core.paths import INTERIM
from pipeline.sources import pl_bilans
from pipeline.sources.pl_bilans import norm, parse_rows

COAL = """\
1   Bogdanka   E  707 817   203 958   377 945   125 914   -   449 516   61 355   4 492  
2   Chem II   P  1 034 514   -   -   1 034 514   -   916 254   -   -  
3  
Lubelskie Zag ę bie 
W ę glowe-obszar K-3  
E  141 029   1 649   67 809   71 571   -   -   17 934   1 381  
""".splitlines()

GAS = """\
Karpaty  
  złóż:   35  
1   Bednarka 
G
  E   4.67
P
  -   4.67
p
  3.91   0.28   gorlicki  
2   Biecz 
R
  Z   3.49
P
  3.49
p
  -   -   -   gorlicki  
3   Dąbrówka Tuchowska 
G
  E   14.03   14.03   -   13.44   2.2 3   tarnowski  
4   Gorlice - Glinik 
K
  E   7.09   -   7.09   7.0 9   1 234.51   gorlicki  
""".splitlines()

COPPER = """\
1   Gogw G ę boki-  E  239 754   57 557   182 197   -   -   -   213 172   6 643   gogowski,  
   Przemysowy      5 864   1 547   4 317   -   -   -   5 272   114    polkowicki 
         19 923   5 711   14 213   -   -   -   17 700   524     
2   Lubin-Maomice   E  364 574   237 278   127 297   -   -   607   317 739   8 123   lubi ń ski,  
         4 634   2 838   1 796   -   -   5   3 906   76   polkowicki 
""".splitlines()


class ParseRowsTest(unittest.TestCase):
    def test_coal_rows_with_wrapped_name_and_dashes(self):
        rows = parse_rows(COAL, 8)
        self.assertEqual([(r["name"], r["output"]) for r in rows[:2]], [("Bogdanka", 4492.0), ("Chem II", None)])
        self.assertEqual(rows[2]["output"], 1381.0)
        self.assertEqual(norm(rows[2]["name"]), norm("Lubelskie Zagłębie Węglowe-obszar K-3"))

    def test_gas_flag_lines_split_digits_and_thousands(self):
        rows = {r["name"]: r["output"] for r in parse_rows(GAS, 5)}
        self.assertEqual(rows, {"Bednarka": 0.28, "Biecz": None, "Dąbrówka Tuchowska": 2.23, "Gorlice - Glinik": 1234.51})

    def test_copper_takes_the_ore_line_only(self):
        rows = {r["name"]: r["output"] for r in parse_rows(COPPER, 8)}
        self.assertEqual(rows, {"Gogw G ę boki-": 6643.0, "Lubin-Maomice": 8123.0})

    def test_norm_ignores_what_the_text_layer_drops(self):
        self.assertEqual(norm("Pniówek"), norm("Pniwek"))
        self.assertEqual(norm("Bzie-Dębina 1 - Zachód"), norm("Bzie-D ę bina 1-Zachd"))
        self.assertNotEqual(norm("Marcel"), norm("Marcel 1"))


class ManualFileTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        for mod in (fetch, source):
            p = mock.patch.object(mod, "RAW", self.tmp)
            p.start()
            self.addCleanup(p.stop)
        net = mock.patch.object(fetch, "_urlopen", side_effect=AssertionError("network call"))
        net.start()
        self.addCleanup(net.stop)
        self.src = pl_bilans.PlBilans()

    def fetch_quietly(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.src.fetch()
        return out.getvalue()

    def test_file_present_makes_no_network_call(self):
        raw = self.tmp / "pl_bilans"
        raw.mkdir()
        data = b"%PDF-1.7 test"
        (raw / pl_bilans.FILE).write_bytes(data)
        (raw / "manifest.json").write_text(json.dumps({pl_bilans.FILE: {"sha256": hashlib.sha256(data).hexdigest()}}))
        self.fetch_quietly()

    def test_file_with_wrong_checksum_is_an_error(self):
        raw = self.tmp / "pl_bilans"
        raw.mkdir()
        (raw / pl_bilans.FILE).write_bytes(b"x")
        (raw / "manifest.json").write_text(json.dumps({pl_bilans.FILE: {"sha256": "0" * 64}}))
        with self.assertRaises(RuntimeError):
            self.fetch_quietly()

    def test_missing_file_prints_instructions_and_returns(self):
        said = self.fetch_quietly()
        self.assertIn(pl_bilans.URL, said)
        self.assertIn(pl_bilans.FILE, said)

    def test_missing_file_is_reported_as_not_available(self):
        out = self.src.process()
        self.assertEqual(out["minerals"], {})
        self.assertFalse(out["available"])
        self.assertEqual(out["_files"], [])


BIL = INTERIM / "pl_bilans.json"


@unittest.skipUnless(BIL.exists(), "run: pipeline process pl_bilans")
class DataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = json.loads(BIL.read_text())["data"]
        if not cls.d.get("minerals"):
            raise unittest.SkipTest("Bilans PDF not downloaded")

    def out(self, mineral, name):
        return {norm(x["name"]): x["output"] for x in self.d["minerals"][mineral]["deposits"]}.get(norm(name))

    def test_bogdanka(self):
        self.assertEqual(self.out("coal", "Bogdanka"), 4492000)
        self.assertEqual(self.d["minerals"]["coal"]["unit"], "t")

    def test_national_totals_agree_with_the_published_ones(self):
        for m, v in self.d["minerals"].items():
            if v.get("skipped"):
                continue
            self.assertAlmostEqual(v["parsed_total"], v["published_total"], delta=v["published_total"] * 0.005, msg=m)
            self.assertEqual(v["year"], 2025)

    def test_gas_total(self):
        g = self.d["minerals"]["gas"]
        if not g.get("skipped"):
            self.assertAlmostEqual(g["published_total"], 4628070, delta=1000)


if __name__ == "__main__":
    unittest.main()
