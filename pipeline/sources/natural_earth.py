from ..core.country import BBOX
from ..core.geo import bbox_intersects, geojson_lines, geojson_rings, load_geojson
from ..core.source import Source, SourceInfo

WIDE_BOX = (-40.0, 26.0, 80.0, 72.0)


def _bbox_overlaps(points, box):
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return min(xs) <= box[2] and max(xs) >= box[0] and min(ys) <= box[3] and max(ys) >= box[1]


TAG = "v5.1.2"
BASE = f"https://raw.githubusercontent.com/nvkelso/natural-earth-vector/{TAG}/geojson"


class NaturalEarth(Source):
    info = SourceInfo(
        id="natural_earth",
        title="Natural Earth 1:50m (countries, lakes, rivers)",
        publisher="Natural Earth",
        homepage="https://www.naturalearthdata.com/",
        license="Public domain",
        description="European countries touching the download window (Germany, Czechia, Slovakia, Austria, Hungary, Ukraine, "
        "Belarus, Lithuania, Russia, Denmark, Sweden; Poland excluded), shown fogged, plus large lakes and major rivers "
        "in the same window. "
        f"Files are pinned to the natural-earth-vector release {TAG}.",
        used_for=["Foreign land (European neighbours, shown fogged)", "Lakes in the window", "Major rivers in the window"],
    )

    FILES = ["ne_50m_admin_0_countries", "ne_50m_lakes", "ne_50m_rivers_lake_centerlines"]

    def _path(self, name):
        return f"{TAG}/{name}.geojson"

    def fetch(self, force=False):
        for name in self.FILES:
            self.download(f"{BASE}/{name}.geojson", self._path(name), force=force)

    def _features(self, name):
        return load_geojson(self.raw_dir / self._path(name))

    def process(self):
        countries = []
        for f in self._features("ne_50m_admin_0_countries"):
            if f["properties"].get("ADM0_A3") == "POL":
                continue
            rings = [r for r in geojson_rings(f["geometry"]) if bbox_intersects(r, BBOX)]
            if rings:
                countries.append({"name": f["properties"]["ADMIN"], "rings": rings})
        lakes = []
        for f in self._features("ne_50m_lakes"):
            rings = geojson_rings(f["geometry"])
            if rings and bbox_intersects(rings[0], BBOX):
                lakes.append({"name": f["properties"].get("name"), "rings": rings})
        wide_countries = []
        for f in self._features("ne_50m_admin_0_countries"):
            p = f["properties"]
            rings = [r for r in geojson_rings(f["geometry"]) if _bbox_overlaps(r, WIDE_BOX)]
            if rings:
                wide_countries.append({"id": p["ADM0_A3"], "name": p["NAME"], "name_pl": p.get("NAME_PL"), "rings": rings})
        wide_lakes = []
        for f in self._features("ne_50m_lakes"):
            rings = geojson_rings(f["geometry"])
            if rings and _bbox_overlaps(rings[0], WIDE_BOX):
                wide_lakes.append({"name": f["properties"].get("name"), "rings": rings})
        rivers = []
        for f in self._features("ne_50m_rivers_lake_centerlines"):
            p = f["properties"]
            for line in geojson_lines(f["geometry"]):
                if bbox_intersects(line, BBOX):
                    rivers.append(
                        {"name": p.get("name"), "rank": p.get("scalerank", 10), "featurecla": p.get("featurecla"), "line": line}
                    )
        return {
            "vintage": f"Natural Earth {TAG} (1:50m)",
            "_files": [self._path(n) for n in self.FILES],
            "countries": countries,
            "lakes": lakes,
            "rivers": rivers,
            "wide_countries": wide_countries,
            "wide_lakes": wide_lakes,
        }
