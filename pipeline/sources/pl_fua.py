from __future__ import annotations

from ..core.source import Source, SourceInfo
from ..core.xlsx import Book, num

LAU_URL = (
    "https://ec.europa.eu/eurostat/documents/345175/501971/EU-27-LAU-2025-NUTS-2024.xlsx/"
    "574c9e4a-2dae-99fe-5510-3fd18d8e90c2?t=1771601900130"
)
LAU_FILE = "EU-27-LAU-2025-NUTS-2024.xlsx"
SHEET = "PL"
POPULATION_YEAR = 2024


def teryt6_of_lau(lau: str) -> str:
    return lau[4:6] + lau[9:11] + lau[11:13]


class PlFua(Source):
    info = SourceInfo(
        id="pl_fua",
        title="Functional urban areas (FUA) by gmina",
        publisher="Eurostat (LAU 2025, NUTS 2024)",
        homepage="https://ec.europa.eu/eurostat/web/nuts/local-administrative-units",
        license="Eurostat reuse; CC BY 4.0",
        description="The 55 Polish functional urban areas (city plus gminas where 15% or more of "
        "residents commute to it) with each member gmina's population (2024).",
        used_for=["Functional urban area of each gmina", "Metro population"],
    )

    def fetch(self, force: bool = False) -> None:
        self.download(LAU_URL, LAU_FILE, force=force, expect_binary=True)

    def process(self) -> dict:
        book = Book(self.raw_dir / LAU_FILE)
        gminas = []
        for row in book.rows(SHEET):
            code = row.get("C", "")
            if not (code.isdigit() and len(code) == 13 and "N" in row):
                continue
            gminas.append(
                {
                    "teryt6": teryt6_of_lau(code),
                    "lau": code,
                    "name": row["E"],
                    "fua_id": row["N"],
                    "fua_name": row["O"],
                    "population": int(num(row["H"])),
                }
            )
        gminas.sort(key=lambda g: g["teryt6"])
        fuas = len({g["fua_id"] for g in gminas})
        return {
            "vintage": f"Eurostat EU-27 LAU 2025 (NUTS 2024), reference {POPULATION_YEAR}",
            "fuas": fuas,
            "gminas": gminas,
            "rules": [
                "FUA = Eurostat functional urban area: a city and the gminas where 15% or more of employed "
                "residents commute to it. Only gminas with an FUA ID (column N) are listed.",
                "teryt6 = TERYT voivodeship + powiat + gmina (6 digits), from the LAU code: characters 5-6 "
                "(KTS voivodeship), 10-11 (powiat) and 12-13 (gmina). The TERYT type digit is not in the LAU "
                "code; join on teryt6 to the 7-digit gmina codes of pl_gus_place.",
                f"population is the LAU POPULATION column, reference year {POPULATION_YEAR}.",
                "lau is the Eurostat LAU code as printed. Gminas created in 2025 are absent from the 2024 "
                "LAU reference.",
            ],
            "_files": [LAU_FILE],
        }
