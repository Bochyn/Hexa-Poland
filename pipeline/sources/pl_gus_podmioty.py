from __future__ import annotations

import urllib.error

from ..core import gus_api
from ..core.source import Source, SourceInfo
from .pl_nsp_obywatele import unit_to_powiat

UNIT_LEVEL = 5
YEAR = 2025
BANDS: tuple[tuple[str, int], ...] = (
    ("0_9", 58901),
    ("10_49", 58902),
    ("50_249", 58900),
    ("250_999", 58899),
    ("1000_plus", 58898),
)


def parse_band_rows(rows: list[dict]) -> dict[str, int | None]:
    out: dict[str, int | None] = {}
    for r in rows:
        code = unit_to_powiat(r.get("id", ""))
        if code is None:
            continue
        vals = r.get("values") or []
        v = vals[0].get("val") if vals else None
        if isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0:
            out[code] = round(v)
        else:
            out[code] = None
    return out


class PlGusPodmioty(Source):
    info = SourceInfo(
        id="pl_gus_podmioty",
        title="REGON entities by size class per powiat (GUS BDL P2315)",
        publisher="GUS (Główny Urząd Statystyczny), BDL",
        homepage="https://bdl.stat.gov.pl/",
        license="GUS, CC BY 4.0",
        description="Number of entities entered in the REGON register by declared employment size class "
        "(0-9, 10-49, 50-249, 250-999, 1000 and more; BDL P2315) per powiat, 2025.",
        used_for=["Powiat panel: REGON entities by size class in the Work section"],
    )

    def fetch(self, force: bool = False) -> None:
        for band_id, var_id in BANDS:
            try:
                gus_api.bdl_rows(self, var_id, UNIT_LEVEL, YEAR)
            except (gus_api.BdlRateLimited, gus_api.BdlBudgetExceeded, urllib.error.URLError) as exc:
                print(f"pl_gus_podmioty ({band_id}): BDL stopped: {exc}")
                raise

    def process(self) -> dict:
        by_band: dict[str, dict[str, int | None]] = {}
        files: list[str] = []
        for band_id, var_id in BANDS:
            rows = gus_api.bdl_rows(self, var_id, UNIT_LEVEL, YEAR)
            by_band[band_id] = parse_band_rows(rows)
            pages = sorted(
                f"bdl/{p.name}"
                for p in (self.raw_dir / "bdl").glob(f"{var_id}_L{UNIT_LEVEL}_{YEAR}_p*.json")
            )
            files.extend(pages)

        powiat_ids = sorted({pid for m in by_band.values() for pid in m})
        powiats = {
            pid: {band_id: by_band[band_id].get(pid) for band_id, _ in BANDS}
            for pid in powiat_ids
        }
        return {
            "vintage": f"GUS BDL P2315, {YEAR}",
            "year": YEAR,
            "bands": [b for b, _ in BANDS],
            "powiats": powiats,
            "rules": [
                f"BDL P2315 'Podmioty wg klas wielkości' (variables 58901, 58902, 58900, 58899, 58898), unit level "
                f"{UNIT_LEVEL}, year {YEAR}. Counts are entities in the REGON register by declared size class at "
                "their registered seat, not active workplaces or head counts; 0 is a published zero, missing is null.",
            ],
            "_files": sorted(set(files)),
        }
