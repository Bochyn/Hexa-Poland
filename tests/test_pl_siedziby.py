import unittest

from pipeline.core.paths import RAW
from pipeline.sources import pl_siedziby as S

SAMPLE = """Wykaz powiatów i ich siedzib wg województw
stan w dniu 01.01.2022 r.

województwo dolnośląskie  Siedziba
1. powiat bolesławiecki    Bolesławiec
7. powiat karkonoski    Jelenia Góra
Miasta na prawach powiatu:
1. Legnica
województwo łódzkie Siedziba
7. powiat łódzki wschodni Łódź
1. powiat bytowski Bytów (Bëtowò)
6. powiat strzelecko-drezdenecki Strzelce Krajeńskie
"""


class ParseTest(unittest.TestCase):
    def test_name_is_the_lowercase_run_and_seat_the_capitalised_rest(self):
        got = S.parse_seats(SAMPLE)
        self.assertEqual(got["02"], {"powiat bolesławiecki": "Bolesławiec", "powiat karkonoski": "Jelenia Góra"})
        self.assertEqual(got["10"]["powiat łódzki wschodni"], "Łódź")
        self.assertEqual(got["10"]["powiat strzelecko-drezdenecki"], "Strzelce Krajeńskie")

    def test_kashubian_name_in_brackets_is_dropped(self):
        self.assertEqual(S.parse_seats(SAMPLE)["10"]["powiat bytowski"], "Bytów")

    def test_city_powiat_rows_are_ignored(self):
        self.assertNotIn("Legnica", [s for d in S.parse_seats(SAMPLE).values() for s in d.values()])


@unittest.skipUnless((RAW / "pl_siedziby" / S.FILE).exists(), "needs the cached GUS list")
class DataTest(unittest.TestCase):
    def test_314_powiats_and_known_seats(self):
        out = S.PlSiedziby().process()
        seats = {(f, n): s for f, d in out["seats"].items() for n, s in d.items()}
        self.assertEqual(len(seats), 314)
        self.assertEqual(seats[("02", "powiat karkonoski")], "Jelenia Góra")
        self.assertEqual(seats[("30", "powiat poznański")], "Poznań")
        self.assertEqual(seats[("12", "powiat tatrzański")], "Zakopane")
        self.assertIn("Wykaz powiatów i ich siedzib", out["document"])


if __name__ == "__main__":
    unittest.main()
