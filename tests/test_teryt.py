import unittest

from pipeline.core import teryt


class TerytTest(unittest.TestCase):
    def test_woj_and_powiat(self):
        self.assertEqual(teryt.woj_of("0264011"), "02")
        self.assertEqual(teryt.powiat_of("0264011"), "0264")
        self.assertEqual(teryt.woj_of("1465011"), "14")
        self.assertEqual(teryt.powiat_of("1217011"), "1217")

    def test_gmina_type(self):
        self.assertEqual(teryt.gmina_type("0264011"), "urban")
        self.assertEqual(teryt.gmina_type("1217022"), "rural")
        self.assertEqual(teryt.gmina_type("1217033"), "urban_rural")
        for last in "4589":
            self.assertEqual(teryt.gmina_type("121703" + last), "part")

    def test_is_city_powiat(self):
        self.assertIs(teryt.is_city_powiat("0264"), True)
        self.assertIs(teryt.is_city_powiat("1465"), True)
        self.assertIs(teryt.is_city_powiat("1217"), False)
        self.assertIs(teryt.is_city_powiat("0201"), False)

    def test_valid_gmina(self):
        self.assertEqual(teryt.valid_gmina("0264011"), "0264011")
        for bad in ("026401", "02640111", "02640a1", "", "0264016", None):
            with self.assertRaises(ValueError):
                teryt.valid_gmina(bad)

    def test_bad_codes_raise(self):
        with self.assertRaises(ValueError):
            teryt.woj_of("026401")
        with self.assertRaises(ValueError):
            teryt.gmina_type("0264016")


if __name__ == "__main__":
    unittest.main()
