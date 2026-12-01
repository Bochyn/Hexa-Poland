# Data contracts (v2)

The pipeline (Python) and the browser (web/js) agree on these files in `web/data/`. Change a contract here first, then on
both sides. All coordinates are **map km**: Albers equal-area, origin top-left, y **down** (see `pipeline/core/geo.py`).
Per-cell arrays have length `grid.cols * grid.rows`, with index `row * cols + col` (pointy-top, odd-r layout, see
`pipeline/core/hexgrid.py` ⇄ `web/js/hex.js`). `null` always means "no data". Never write `0` as a stand-in for "unknown".

## Pipeline conventions

* **Sources** (`pipeline/sources/*.py`) are discovered automatically: any `Source` subclass with `info = SourceInfo(...)`.
  `process()` returns a dict. It may include `"vintage"` (str) and `"_files"` (list of raw-file paths relative to
  `data/raw/<id>/` that this processing actually used; the Almanac cites only those).
* **Builders** (`pipeline/build/*.py`) are discovered automatically: a module with `REQUIRES`, `PRODUCES` and `build()`.
  They run in dependency order. Interims made by builders start with `_`. Helpers without `build()` (e.g. `yields.py`) are fine.
* The **`_world` interim** (made by `world`) holds: `grid`, `projection` (`MapProjection` kwargs), `owner`, `county`,
  `county_samples` (7 gmina indices per Polish cell, `[]` for other cells; sample 0 = centre), `states` (voivodeship fips
  list, same order as world.json states), `counties` (gmina geoid list), `powiaty` (sorted 4-digit powiat TERYT codes),
  `county_powiat` (per gmina, same order as `counties`: index into `powiaty`), `water`, `cover`, `pct` (same as
  world.json). Builders that need to know whether a cell is land must use `owner[cell] >= 0` (Polish land).
* Python is **standard library only**. Downloads go through `Source.download()` (or `Source.download_prefix()` for the
  leading block of a big sorted file), which cache them and record provenance in `data/raw/<id>/manifest.json`;
  `Source.discard(rel_path)` forgets a cached file that turned out to be bad. All three wrap `core.fetch`.
* Under `--offline` (`core.fetch.OFFLINE`, `Source.offline`) sources skip discovery requests and use the newest complete
  cached data; a download of a file that is not cached raises `OfflineError`.
* **Builder checks.** Any module in `pipeline/build/` may define `check(web_dir: Path) -> list[(level, message)]`, level one
  of `PASS`, `NOTE`, `WARN`, `FAIL`. `pipeline check` discovers and runs them after its own checks (section "builder
  checks", each line prefixed with the module name), so a new builder never edits `pipeline/check.py`. Rules: read only
  `web_dir` (tests point it at a tiny synthetic dataset); report a **missing output as a NOTE** (never WARN/FAIL: the unit
  tests run every discovered check against a dataset without your files); a check that raises is reported as a FAIL.
  Validate your file's shape against this document (keys, types, null rules, cell ranges against world.json) and add a
  short data-quality summary (counts, coverage) as PASS/NOTE lines.

## Identifiers, levels, money (Poland)

* **Identifiers** are TERYT codes, always strings: gmina 7 digits (`geoid`), powiat 4 digits, voivodeship 2 digits
  (`fips`). A city's `id` has 4 digits when `tier == "city"` (its powiat) and 7 when `tier == "town"` (its gmina), so
  ids never collide. `pipeline check` validates the length by `tier` (and 7 / 4 / 2 for gmina / powiat / voivodeship
  ids elsewhere). World `state` = voivodeship, `county` = gmina, `city` = a city id (4 digits). Items of infrastructure.json, military.json and resources.json carry it as `city`. Only resources.json items keep the legacy key `cbsa` (same value), because the City View still reads it.
* **Data level.** Every county field (`counties.json fields[]`) and every lens carries `level`, one of `gmina`,
  `powiat`, `podregion`, `hex`, `wojewodztwo`: the unit at which the source publishes the number. A value published for
  a powiat or podregion is assigned unchanged to every gmina inside it (and to every hex through that gmina), so the
  UI says "powiat data" (or podregion) in the legend and tooltip instead of implying gmina precision. `hex` = measured
  per hex (CORINE); `wojewodztwo` is reserved for state-level fields.
* **Money** is Polish zloty. Every amount in every file is in whole **PLN** (`zł`, not thousands or millions: GDP is
  `538008000000`, not `538008`), and `nation.json` carries `"currency": "PLN"`. Formatting (`zł`, "mln", "mld") is the
  browser's job (`format.js`). The lens money format is `pln`; shares stay 0..1 fractions.
* **Estimates** carry a flag (`*_estimated: true` or a list of fields) and the rule that produced them is text in the
  data (`rules`, `note`, `description`). No data is `null`, never 0.

## Texts (Polish and English)

Every human-readable text in `web/data` exists twice. The **base field is English**; the Polish text sits in a sibling field
with the suffix `_pl` (`name` / `name_pl`, `description` / `description_pl`, `rules` / `rules_pl`). The builder writes both
(the same module owns the method and both wordings); the browser shows `_pl` when the interface language is Polish and the
base field otherwise, and keeps only interface strings in its own dictionary (`web/js/i18n`).

* **No suffix for proper names**: cities, towns, rivers, lakes, voivodeships, powiats, gminas, ports, airports, power plants,
  parks, monuments, universities, installations, official document titles (`seat_source.document`), site names. The same
  holds for ids, enums (`tier`, `category`, `format`), colours, icons, unit symbols that are part of a number format, dates,
  `vintage` strings and source/publisher names.
* **Shapes.** A string field `x` gets `x_pl` (string). A list of strings `x[]` gets `x_pl[]` of the same length and order.
  A map `x.<key>` (value a string) gets a sibling map `x_pl.<key>` with the same keys (`industries` → `industries_pl`,
  `rules` → `rules_pl`, `notes` → `notes_pl`, `hubs` → `hubs_pl`). A field inside an object of a list gets its `_pl` in
  the same object (`lenses[].name_pl`). `null` base means `null` or absent `_pl`.
* **Check.** `pipeline check` FAILs when a field listed below has a non-empty base and its `_pl` is missing or empty
  (whitespace only counts as empty, and a list or map `_pl` must match the base's length or keys). It also FAILs on a `_pl`
  whose base is empty. A `_pl` equal to its base is allowed for symbols (`km²`, `MW`, `PLN`-like units) and NOTEd for any
  text longer than 12 characters (probably untranslated). Each builder's `check(web_dir)` runs it for its own file.
* **Language of the base field.** The base field is English everywhere, including `nation.json` `yields[].label`,
  `description`, `industries` and `infrastructure.json` `road_classes[].name`; the Polish wording of each is in its `_pl`.

Fields that need `_pl`, by file (JSON paths; `[]` = every element):

| File | Fields with a `_pl` sibling |
|---|---|
| `lenses.json` | `groups[].name`; `lenses[].name, unit, description, note`; `lenses[].categories[].name, description`; `deferred[].reason` |
| `nation.json` | `yields[].label, description, unit`; `indicators[].label, unit, note`; `industries.<key>` → `industries_pl.<key>` (19 keys A to S); `rules.<key>` → `rules_pl.<key>` (`cell, taken, peers, ranks, unit, footprint, gdp, growth, metro`, plus `seat`, `production` and `powiat_name` when present) |
| `world.json` | `tables.water[].name, rule`; `tables.relief[].name, rule`; `tables.cover[].name, rule`; `tables.notes.<key>` → `tables.notes_pl.<key>` (`water, relief, cover, rivers, lakes, spits`). Not translated: `states[].name`, `counties[].name`, `rivers[].name`, `lakes[].name`, `relief_image.source` |
| `cities.json` | per city: `full` → `full_pl` (English `"Warszawa, Mazowieckie voivodeship"`, Polish `"Warszawa, woj. mazowieckie"`). No other free text (`name`, `seat_name`, `seat_source.document` are proper names) |
| `metros.json` | `rule` (top level). Names are proper |
| `states.json` | per voivodeship: `energy.note` (null when `energy` is null) |
| `counties.json` | `fields[].label, unit, description`; `fields[].note` when present |
| `resources.json` | `class_rule` (top level); `types[].name, unit, description`; `items[].detail`; `summary.note`; `items[].name` → `name_pl` only on wind and solar items (generated names) |
| `infrastructure.json` | `rules.<key>` → `rules_pl.<key>` (`roads, rail, ports, airports`); `road_classes[].name`; `rail_tiers[].name`; `hubs.<key>` → `hubs_pl.<key>` (`L, M, S`); `ports[].type` is an enum, no `_pl` |
| `sources.json` | per source: `title, publisher, description, license, used_for[]`; `attribution` (null stays null). Not translated: `homepage`, `vintage`, `files[]`. `pl_clc.attribution_pl` is the wording GIOŚ requires, **verbatim**; its English `attribution` is a faithful rendering and the footer and the Almanac print the required wording in both languages |
| `citizens.json` | `rows.<key>` → `rows_pl.<key>` (5 keys: `work, age, commute, education, origin`); `groups.<row>[].label` → `label_pl` (the `lines` strings are source variable ids, not translated; `deferred[].reason` is an id); `rule.text` → `text_pl` |
| `districts.json` | `rule.text, site_note` (`rule.university_rule` is written for both languages: `university_rule_pl`); `catalog[].name, description, caveat, site_rule`; `catalog[].sub.<key>` → `sub_pl.<key>`; `catalog[].badge.label`; `catalog[].badge.labels.<key>` → `labels_pl.<key>`; `cities.<id>.districts[].site_source_name`; `cities.<id>.badge.label, text` and the same on `metros.<id>.badge`. `site_name` is a proper name |
| `trade.json` | `rule, path_note, unit_label, links_note`; `rail.rule, rail.unit_label, rail.note`. Road, section and region names are proper |
| `military.json` | `rule, caveats`; `rules.<key>` → `rules_pl.<key>` (`garrisons, airfields, ranges, wot, veterans, names, encampment`); `kinds[].name`; `components[].name`; `installations[].name_note` (only on a position-assigned range name); `veterans.unit_label` |
| `wonders.json` | `rules[].text`; `categories[].name, description`; `wonders[].note` (null when absent). Wonder names are proper |
| `disasters.json` | `psp.rule, psp.unit_label`; `psp.types[].name`; `imgw.rule, imgw.unit_label`; `imgw.types[].name`. `psp_label` and `imgw_label` are the sources' own Polish category names, not translated |
| `accuracy.json` | `tests[].name, description, threshold`; `tests[].exceptions[].reason`; `tests[].values.definition_note, rule`; `tests[].values.sums[].name`; `tests[].values.places[].name`. Gmina, voivodeship and place proper names, `detail` and `source` strings are not translated |
| `finance.json` | `rules[].text`; `divisions.<code>.name` when `divisions` is not null; `cit.caption, empty, zero, state_label`. Powiat figures are numbers |
| `places.json` | `rules.<key>` → `rules_pl.<key>` (`match, gmina, text, military, power, unmatched, gmina_income, landmarks, clubs`); `leagues[].name` is proper (no `_pl`); `groups[].name`; `categories[].name`; `places[].name` (only on wind, solar and a nameless training ground: it is generated text; `name_pl` is absent for every other place, whose name is proper); `places[].text`; `places[].figures[].label`; `places[].match.note`; `gmina_income.paragraphs.*.name` → `name_pl`. Place names, ids, units and source ids are not translated |
| `places_wiki.json` | `share_alike`, `authors`, `rule`. Quotations are in the language of the article (`quotes.<id>.pl`, `.en`), not translated |

`pipeline/build/catalog.py` owns the `sources.json` texts (a dictionary keyed by source id); every other file's texts are written by
the builder that writes the file.

## world.json

Poland: grid 94 × 106 of radius 5 km (`pipeline/core/country.py`), 16 voivodeships, 2 479 gminas. Grid and projection are fixed
constants, never fitted to the data. The browser reads `projection` (keys `min_x`, `max_y`, `margin_x`, `margin_y`, `lat1`,
`lat2`, `lat0`, `lon0`) to place lon/lat on the map.

```jsonc
{
  "version": 2,
  "grid": {"radius": 5.0, "cols": 94, "rows": 106},
  "width": 818.4, "height": 797.5,   // map km spanned by the grid; "margin" = projection.margin_x (legacy single value)
  "margin": 51.96,
  "projection": {"min_x": -362.16, "max_y": 350.3, "margin_x": 51.96, "margin_y": 45.0,
                 "lat1": 50.0, "lat2": 54.0, "lat0": 52.0, "lon0": 19.3},   // MapProjection.to_dict(): all keys
  "owner":  [int],   // -1 water, -2 foreign land (Germany, Czechia, Slovakia, Ukraine, Belarus, Lithuania, Russia...), >=0 index into states
  "county": [int],   // index into counties (a gmina), -1 if none; a gmina of the cell's own voivodeship
  "elev":   [int],   // metres. Land: mean of land samples only. Water: mean of the hex's ETOPO samples below sea
                     // level (its depth, <= 0); lakes: min(mean, 0); -4000 where ETOPO has no samples
  "elev_max": [int], // metres, the highest land sample in the hex (0 for water); the art uses it for snow
  "water":  [int],   // 0 land, 1 open sea, 2 coastal water (next to land, shallower than 20 m, or a lagoon), 3 lake
  "relief": [int],   // 0 flat, 1 hills, 2 mountains, 3 peaks (see tables.relief for the thresholds). 0 for water
  "cover":  [int],   // land-cover id (see tables.cover). 0 = none (water, foreign land, lakes)
  "pct": {           // share of the cell's land samples, 0..100 ints (Polish cells; 0 elsewhere)
    "forest": [int], "crop": [int], "pasture": [int], "grass": [int], "shrub": [int],
    "wetland": [int], "developed": [int],
    "urban_fabric": [int]   // share of CORINE 111 + 112 only (continuous and discontinuous urban fabric), 0..100; subset of `developed`
  },
  "tables": {
    "water":  [{"id": 0, "name": "Land", "rule": "..."}, {"id": 1, "name": "Open sea", "color": "#1d3f63", "rule": "..."}, ...],
    "relief": [{"id": 0, "name": "Flat", "rule": "..."}, ...],
    "cover":  [{"id": 1, "key": "forest_deciduous", "name": "Deciduous forest", "color": "#4f7a35", "clc": [311], "rule": "..."}, ...],
    "notes":  {"water": "...", "relief": "...", "cover": "...", "rivers": "...", "lakes": "...", "spits": "..."}
  },
  "states":   [{"fips": "02", "abbr": "DS", "name": "dolnośląskie"}],   // voivodeships, alphabetical, fips = TERYT 2 digits
  "counties": [{"geoid": "0201011", "name": "Bolesławiec", "powiat": "0201", "type": "urban"}],   // gminas sorted by geoid
                                                                   // (TERYT 7 digits); type urban | rural | urban_rural
  "rivers":   [{"name": "Wisła", "rank": 1, "pts": [x0, y0, x1, y1, ...]}],   // about 60 BDOO chains, see tables.notes.rivers
  "lakes":    [{"name": "Śniardwy", "area_km2": 102.1, "pts": [x0, y0, ...]}],   // BDOO lakes >= 2 km2, outer ring, closed
  "spits":    [{"cell": 1360, "land_share": 0.216,   // sea hexes whose 37-point lattice has >= 2% on Polish land
                "rings": [[x0, y0, x1, y1, ..., x0, y0]]}],   // Polish land clipped to the hex, see Spits below
  "relief_image": {"file": "relief.png", "width": 1637, "height": 1595, "km_per_px": 0.5, "x0": 0, "y0": 0,
                   "azimuth": 315, "altitude": 45, "z_factor": 2, "source": "ETOPO 2022 (15 arc-second grid)"}
}
```

Rules (each is also written as text in `tables`):

* **Owner.** Seven sample points per hex: the centre and six at 0.6 of the radius. A hex with at least 4 points in the
  lagoons (PRG internal marine waters plus the Natural Earth Vistula Lagoon) is coastal water; with at least 4 in a BDOO lake
  (>= 1 km2) it is a lake; with at least 4 in a voivodeship polygon outside the lagoons it is Polish and belongs to the
  voivodeship holding most of those points (centre breaks ties); with at least 4 in a neighbouring country (Natural Earth
  1:50m) it is foreign land; anything else is water.
* **Water classes.** Lake 3. Sea 2 when next to a land hex (Polish or foreign) or when the mean depth of its ETOPO samples
  below sea level is shallower than 20 m; sea 1 otherwise. The Vistula and Szczecin lagoons are 2.
* **Relief** from the hex's ETOPO 2022 land samples (30 arc-seconds, altitude >= -5 m): hills from a standard deviation of
  28 m, mountains from 110 m or a mean of 750 m, peaks are mountains whose highest sample reaches 1 450 m.
* **Cover** from CORINE 2018 on a 0.5 km lattice in Polish land hexes (about 260 points; no-data and water pixels ignored).
  CORINE codes map to 11 ids: 311 to 1, 312 to 2, 313 to 3, 322 and 324 to 4, 321, 141 and 142 to 5, 231 to 6, 211, 222, 242 and
  243 to 7, 411 and 412 to 8, 111, 112, 121, 122, 123, 124 and 133 to 9, 131, 132, 331, 332, 333 and 334 to 10.
  The dominant cover is the largest group among the land samples; a hex is **urban** (9) when built-up land (the codes of
  id 9) is at least 35% of its land samples (tuned so the centres of Warszawa, Łódź and Katowice are urban and the count
  stays between 40 and 120).
* **Spits.** For each sea or lagoon hex (not a lake), `land_share` is the share of a 37-point lattice that lies on Polish
  land (voivodeship polygon outside the lagoons); hexes from 2% are listed. **`rings`** (new) is the Polish land of that hex
  as outlines in map km: the land (voivodeship polygons minus `inland_waters`) clipped to the hexagon (Sutherland-Hodgman;
  the hexagon is convex). Each ring is a flat `[x0, y0, x1, y1, ...]` list, **closed** (the first point repeated at the end),
  vertices at least 0.2 km apart, and only rings of at least 0.05 km² are kept. Hel's cells carry rings of about 1 to 20 km²
  in total, every point inside the hex. The browser fills them as land (`water` stays 1 or 2).
* **Urban fabric.** `pct.urban_fabric` is the share of the cell's land samples with CORINE 111 or 112, 0..100; it is
  the number `cities.json footprint` thresholds (`nation.rules.footprint`). Other `pct` keys are unchanged.
* **Relief image.** `relief.png` (new, in `web/data/`) is a hill-shade of the whole grid, painted under the cells.
  8-bit grayscale with alpha (PNG colour type 4), `km_per_px = 0.5`, `width = ceil(world.width / 0.5)` and
  `height = ceil(world.height / 0.5)` pixels (1637 × 1595). Pixel `(i, j)` (column, row; (0, 0) = top-left) covers the
  map-km square `[x0 + i·0.5, x0 + (i+1)·0.5) × [y0 + j·0.5, y0 + (j+1)·0.5)`, where `x0 = y0 = 0` is the top-left
  corner of the map (the projection's top-left, not a hex centre). **Grey** = hill-shade from the ETOPO 2022 15 arc-second grid
  (each pixel mapped back through the inverse Albers, bilinear sampling): light from the north-west (azimuth 315°, altitude
  45°), vertical exaggeration `z_factor = 2`, scaled so that flat ground is exactly **128** (`grey = clamp(round(128 ·
  hillshade / sin(altitude)), 0, 255)`). **Alpha** = 255 on land, Polish and foreign, and 0 on water (sea, lagoons, lakes).
  The file stays under 3 MB. `world.json.relief_image` describes it (`file` is relative to `web/data/`;
  `azimuth`/`altitude` in degrees; `source` names the elevation data). The image is optional: `null` or missing = no relief.
* **Rivers.** Rank 1: the longest BDOO chain of the Vistula (MPHP 2) and of the Odra (MPHP 1); rank 2: chains of at least
  100 km of Warta, Bug, Narew, San, Pilica, Noteć; rank 3: every other chain of at least 100 km. Points in map km, vertices
  at least 2 km apart.
* **Lakes.** `pts` is the largest exterior ring of the BDOO polygon, closed, vertices at least 0.5 km apart (islands are not cut
  out).

Cover ids (fixed): 0 none · 1 forest_deciduous · 2 forest_evergreen · 3 forest_mixed · 4 scrub · 5 grassland · 6 pasture ·
7 cropland · 8 wetland · 9 urban · 10 barren · 11 ice (unused in Poland).

## cities.json

A list sorted by population, descending. Two tiers share the file: **380 `city`** entries (one per powiat: the 66 cities
with powiat rights and 314 land powiats; the unit with the full City view) and about **650 `town`** entries (the other
towns of the 1 026 in the GUS list; a banner and a short panel; a click opens the town's city). A `city` is a powiat, so
its numbers are the official numbers for the powiat (Warszawa: 1.87 million people, 941 thousand working residents).

```jsonc
{
  "id": "1465",                   // tier city: 4-digit TERYT of the powiat; tier town: 7-digit TERYT of the gmina
  "tier": "city",                 // "city" | "town"
  "name": "Warszawa", "full": "Warszawa, woj. mazowieckie",
  "states": ["MZ"], "capital": true,   // capital: the national capital (Warszawa only)
  "voivodeship_seat": true,       // city only: true for the 18 seats of a voivode or a marshal's office (16 capitals plus Toruń and Zielona Góra),
                                  // the same table as the districts.json `government_plaza`; false for the other cities
  "voivodeship_seat_role": "both",   // city only: "voivode" | "marshal" | "both" when voivodeship_seat is true, else null
  "metro": true, "metro_id": "PL001",  // metro: true for a city inside a metropolis (metros.json); metro_id its id or null
  "powiat_rights": true,          // city only: the seat is a city with powiat rights (Katowice) vs a land powiat (Zakopane)
  "seat": "1465011",              // city only: 7-digit gmina of the seat (the city itself, else the powiat's largest town
                                  // when the powiat has no seat of its own, i.e. a ring around a big city; the one such
                                  // powiat without a town, suwalski, carries its largest gmina, a rural one: the code
                                  // ends in 2, and the site then says "largest gmina", web/js/country.js seatKind)
  "seat_name": "Warszawa",        // city only: the name of that town; `name` of a land powiat is its seat's name
  "powiat_name": "powiat wołomiński",  // city only: official PRG name of the powiat; null for a city with powiat rights
  "seat_population": 1866929,     // city only: population of the seat town, what the map banner shows
  "population": 1866929,          // city: the POWIAT's population (City view); town: the town's own (GUS town table)
  "level_population": "powiat",   // "powiat" for a city, "town" for a town; the UI labels the number with it
  "employed": 941200,             // working residents, GUS Tabl. 26 (by place of residence), powiat; null for a town
  "x": 3912.1, "y": 1100.4,       // true position of the seat (map km, PROJECTION of the PRNG point)
  "cell": 4567,                   // Polish land cell (owner >= 0) or a world.json `spits` cell; banners anchor here
  "placement": "own",             // which cell rule placed it: own | spit | nearest_land | neighbour | shared
  "shared_cell": true,            // only present (and only true) when the point shares a bigger city's cell
  "yields": {"food": 15523, "production": 190000, "gold": 538008000000, "science": 130000, "culture": 25000},  // any may be null
  "jobs": {"A": 1200, "B": 400, "...": null},   // city: working residents per PKD section (19 keys as in Tabl. 26, see nation.industries)
  "median_income": 10007.16, "home_value": 15449, "unemployment": 0.021,   // PLN gross/month, PLN per m2, share
  "median_rent": null, "rent_burden": null,       // no Polish source: always null
  "gdp": 538008000000, "gdp_year": 2024, "gdp_estimated": false, "gdp_level": "podregion",
  "growth": 0.0174, "growth_years": [2021, 2025],
  "counties": ["1465011", "..."],   // member gminas (TERYT 7 digits), sorted; city: the whole powiat; town: its own gmina
  "city": "1465",                   // town only: id of the city (powiat) the town belongs to; absent on a city
  "footprint": [4567, 4568],        // see below
  "pop_series": {"2021": 1863056, "2025": 1866929},   // city: the two DBW years behind `growth`; town: null
  "ranks": {"population": 1, "gdp": 1, "gdp_per_capita": 3, "growth": 120,
            "food": 380, "production": 12, "gold": 1, "science": 1, "culture": 1},   // 1 = top; null if value null
  "peers": ["1261", "0264", "..."],  // ids of the 5 cities of the same tier closest in population
  "indicators": {"median_wage": 10007.16, "price_m2": 15449, "...": null},   // city only: one comparable number per `nation.indicators[].id`; null when the source has none
  "indicator_ranks": {"median_wage": 1, "price_m2": 2, "...": null},         // city only: place among the 380 cities, 1 = best by the indicator's `direction`; null where the value is null
  "indicator_flags": {"gdp_per_capita": "estimated", "workers_production": "lower_bound"}   // city only: only the indicators that need a caveat for this city (may be {})
}
```

**Poland.** Fields whose meaning needs a word:

* **`tier: "city"`** has everything. `seat` / `seat_name` / `seat_population` / `powiat_rights` / `metro_id` exist only on
  a city. The seat is part of its city and has no separate `town` entry (so 380 cities plus about 650 towns cover the 1 026 PRNG
  towns). `population` (powiat) feeds the City view; `seat_population` feeds the banner. Each is labelled with its level
  in the UI (`level_population`).
* **`powiat_name`** is the official PRG name of the powiat (a proper name, no `_pl`), for example `"powiat wołomiński"`.
  It is `null` for a city with powiat rights (`powiat_rights: true`). The UI shows `powiat_name` wherever a figure is at
  powiat level, in the English UI too (there is no official English name); banners keep `name`.
* **`tier: "town"`** has `city` (the id of its city), `population` (GUS, the town itself) and `ranks.population`; `yields`,
  `jobs`, `employed`, `gdp*`, `growth`, `pop_series` are `null`; gmina-level indicators (`median_income`, `unemployment`,
  ...) are optional and when present describe the gmina (the UI says so). A town has no citizens, districts or metropolis
  rows. `metro` is false and `metro_id` null.
* **`x`, `y`, `cell`, `placement`, `shared_cell`** keep their rules (written as text in `nation.json rules.cell` and
  `rules.taken`) and are computed for the seat's point. The browser still draws no banner for a `shared_cell` city.
* **`metro`** (bool) stays: true when the city is a member of a metropolis. `metro_id` links it to metros.json.
* **`gdp`** is in PLN and `gdp_year` is 2024. **`gdp_estimated` is now a bool** (it was a list of industries): true when
  the value is a share of the podregion's GDP (rule in `nation.rules.gdp`), false for the six cities that are a whole podregion
  (Warszawa, Kraków, Łódź, Wrocław, Poznań, Szczecin). **`gdp_level`** says which: `"podregion"` (exact, the city is the
  podregion) or `"podregion_share"` (apportioned). `gdp_by_industry` and `gdp_undisclosed` are not produced (`null`).
  Trójmiasto (Gdańsk, Gdynia, Sopot) share their podregion, so `gdp_level: "podregion_share"` with `gdp_estimated: true`.
* **Yields** (definitions in `nation.yields`; working residents by place of residence, GUS Tabl. 26, 31 December 2025, level powiat):
  `food` = section A, `production` = B to F, `science` = J + M, `culture` = R, `gold` = GDP in PLN. Units are
  `workers` for the first four and `PLN` for `gold`.
* **Growth**: see the Growth paragraph below.
* **`ranks`** and **`peers`** are computed within the tier (a city is ranked among the 380 cities; a town among the towns).
* **`indicators`, `indicator_ranks`, `indicator_flags`** (city only; a town has none). `ranks` above counts absolute
  numbers (workers, GDP), so a big powiat always tops it. These three keys hold comparable numbers: shares, rates and
  amounts per resident or per hectare, listed in `nation.indicators` (definition, unit, level, year, source, note).
  `indicators.<id>` is the value in the unit of its definition (`format` `pct` is a 0..1 fraction), `null` when the source
  has no number, never 0. `indicator_ranks.<id>` is the **competition rank** among the 380 cities (1, 2, 2, 4: tied values
  share a place and the next place is skipped): 1 is the best by the definition's `direction` (`desc` = highest value
  first, `asc` = lowest first, as for unemployment and for the youngest residents); `null` where the value is `null`.
  Ranks are computed on the stored values. `indicator_flags.<id>` is `"estimated"` (this city's number is an estimate,
  while other cities' are exact; applies to `gdp_per_capita` when `gdp_estimated` is true) or `"lower_bound"` (GUS withheld a
  section, so the number is at least this; applies to `workers_production`). The two median-age indicators carry the same
  number with opposite directions. `ranks` and `peers` are unchanged.
* **`footprint`**: the hexes of the city on the map. A Polish land cell (`owner >= 0`) belongs to a city when a majority
  (at least 4) of its 7 gmina samples (`_world.county_samples`) lie in the city's powiat **and** its
  `pct.urban_fabric` (CORINE 111 + 112 share, see world.json) reaches the threshold written in `nation.rules.footprint`;
  the city's own `cell` is always included, so `footprint` is never empty. A town's `footprint` is `[cell]`. A cell is in at most
  one footprint by the majority rule, but a city's `cell` may sit in a bigger neighbour's footprint.
* **`counties`**: member gminas, from the TERYT powiat code of each gmina (`world.json counties[].powiat`).
* **`pop_series`**: a city's population at 31.12.2021 and 31.12.2025 (DBW variable 581), the two numbers `growth` is
  made of; `null` when `growth` is null.

**Growth** (cities, states and `nation.nation`): `growth = population(31.12.2025) / population(31.12.2021) - 1`, a fraction
(0.0174 = +1.74%), `growth_years = [2021, 2025]`. Both numbers come from GUS DBW variable 581, the population after the 2021
census, on **today's gmina borders and codes**; a powiat sums its gminas. `growth` is **null** (never a guess) when a member
gmina changed its TERYT code between the two dates (the series is not like for like), or when |growth| > 25% (sanity cap).
`growth_years` is `null` with it. `growth_years` does not have to end at nation.json `year`:
`nation.year` is 2026 (the date of the population) and the growth window ends in 2025 by design. `check` fails only when
rows disagree on `growth_years` or when a state or the nation has no rate while some are set.

**Population** is the GUS stock at 30 June 2026 (`Ludność. Stan i struktura`) for gminas and so for powiats; the national
total is the sum of the 2 479 gminas. `employed`, `yields`, `jobs` and `unemployment` are December 2025 / October 2026 data
for the powiat; the UI shows each with its year.

**Seat source, lower bounds, published production.**

* **`seat_source`** (city only): `{"source": "<sources.json id>", "document": "<title of the official seat list and its table or
  annex>"}`. The seat of every powiat comes from an official list (not from a name match); the document is a proper name and
  has no `_pl`. A city whose powiat has no seat of its own (a ring around a big city) names the same list and the rule in
  `nation.rules.seat` (and `rules_pl.seat`).
* **`production_lower_bound`** (bool, city only; `null` on a town): `true` when GUS withheld (statistical confidentiality) a
  PKD section inside `B` to `F` for the powiat. Then `yields.production` is **the sum of the disclosed sections B to F**
  (never `null`, never 0 for a withheld part) and the UI prints "at least". `false` when all of B to F are published.
* **`jobs_suppressed`** (list of section keys, city only; `[]` when nothing is withheld, `null` on a town): the PKD sections
  of the powiat that GUS did not publish. The matching `jobs[key]` is `null`. `production_lower_bound` is `true` exactly when
  the list contains a key from `B` to `F`. `employed` stays the published total of the powiat.
* **Nation and states** take `yields.production` from the GUS **published level value** (national and voivodeship tables of
  Tabl. 26), not from the sum of the cities, and say so with `production_level: "published"` (on `nation.nation` and on
  every `states.json` row). Both carry `production_lower_bound: false` (the published total includes every section). The
  other yields stay sums over the cities; a state's `production` can therefore exceed the sum of its cities' `production`.
  `nation.rules.production` (and `rules_pl.production`) says it in words.

## metros.json

New in Poland, eager (small, under ~30 kB). A metropolis is a **block over cities**, not a city: the 55 functional urban areas
(FUA, Eurostat LAU 2025 file) approximated by whole powiats. A powiat joins when at least half of its residents live in
gminas of the FUA; the name and the core come from the FUA's city. Katowice, Gliwice and Zabrze stay separate cities, the
Upper Silesian metropolis and the Tri-City are shown as an outline and a "Metropolis" block.

```jsonc
{
  "version": 1,
  "vintage": "GUS 30.06.2026; GUS DBW 2024; Eurostat FUA (LAU 2025)",
  "sources": ["pl_gus_ludnosc", "pl_dbw", "pl_fua"],     // sources.json ids
  "rule": "A powiat belongs to a metropolis when at least half of its residents live in gminas of the FUA. ...",   // quote in the UI
  "metros": [{
    "id": "PL001",                // "PL" + 3 digits, in descending population order
    "name": "Warszawa",           // the FUA city's name
    "core": "1465",               // id of the core city (cities.json, tier city)
    "members": ["1465", "1430"],  // ids of the member cities (powiats), core first
    "population": 3100000,        // sum of the members' `population` (powiat stock)
    "gdp": 700000000000,          // sum of the members' gdp in PLN; null when a member's gdp is null
    "gdp_estimated": true,        // true when any member's gdp_estimated is true
    "fua_population": 3050000,    // population of the FUA's gminas in the same GUS stock
    "ratio": 1.02,                // population / fua_population
    "flag": null                  // "ratio_out_of_range" when ratio < 0.8 or > 1.25, else null (a note in the Almanac)
  }]
}
```

Every member city has `metro: true` and `metro_id` equal to the metropolis id; a city is in at most one metropolis.
`ratio` shows how well powiats approximate the FUA (about seven metropolises fall outside 0.8 to 1.25, from Jastrzębie-Zdrój
0.61 to Gniezno 1.39). The browser draws the outline from the members' `footprint`s.

## states.json

The 16 voivodeships in `country.WOJ` order (`fips` = TERYT 2 digits, `abbr` DS … ZP, `name` the Polish name, `label` the
anchor below, `land`). Economic fields are **sums over the state's `tier: "city"` entries** (the 380 powiats cover the whole country, so
towns are not added again): `population`, `employed`, `yields` (each yield summed, `gold` = GDP in PLN), `gdp`, `jobs`; `ranks`
are 1..16 (1 = largest). `growth` and `growth_years` follow the growth rule of cities.json. A sum is `null` when any
member value is null. Exception: `yields.production` is the GUS published voivodeship value (`production_level: "published"`, see cities.json). `gdp_estimated` is true when any member city's is.

A list in the same order as world.json `states`, each with the same economic fields as a city plus `fips`, `abbr`, `name`,
`growth`/`growth_years` (as above), `ranks: {yieldKey: 1..16}`, and `label: {x, y, angle, size}`. `label` is an optional suggested
anchor for the big state name: `angle` in degrees clockwise, `size` a suggested font height in map km, clamped to 14..110 km. The
frontend may compute its own.

Also, per state:

```jsonc
"land": {"forest": 0.312, "crop": 0.204, "pasture": 0.051, "grass": 0.12, "shrub": 0.08, "wetland": 0.06,
         "developed": 0.044},
"energy": {"unit": "MW", "total": 3053,
           "by_type": {"coal_plant": 1200, "gas_plant": 500, "hydro": 20, "pumped_storage": 0, "wind": 800, "solar": 533},
           "sites": {"coal_plant": 1, "hydro": 0, "...": 0},
           "note": "Only the mapped sites in resources.json ... not the voivodeship's total capacity."}
```

* **`land`**: land-cover shares as **0..1 fractions**: the mean of world.json `pct` over the state's cells
  (`owner == index`) that have land-cover samples (`cover > 0`). Keys are world.json `pct` keys.
* **`energy`**: MW summed from resources.json items whose `cell` is in the state, for every resource type with unit
  `MW` (all such types appear; `0` means no mapped site, a real zero for the map, not for the voivodeship). **It only counts
  the mapped sites above each type's threshold** (see the types' `description`), so it is **not** the voivodeship's total
  capacity; `note` says so in plain words for the UI. Items count in their resources.json `state`. `sites` = number of mapped
  sites per type. `energy` is `null` if resources.json was not built.

## nation.json

```jsonc
{
  "vintage": "GUS 30.06.2026; GUS DBW 2024-2025; ...", "year": 2026,        // year of the population date below
  "population_date": "2026-06-30",   // the date of every `population` in the data
  "currency": "PLN",                 // every money amount in the data is whole złoty
  "gdp_vintage": "GUS DBW 2024",
  "nation": { /* same economic shape as a city: population = sum of the 2 479 gminas, gdp = sum of the 73 podregions */ },
  "yields": [{"key": "food", "icon": "y-food", "emoji": "🌾", "label": "Food", "color": "#7fbf3f",
              "unit": "workers|PLN", "industries": ["A"], "description": "..."}],
  "industries": {"A": "Agriculture, forestry, fishing"},   // PKD section key (the keys of `jobs`) → name
  "rules": {"cell": "...", "taken": "...", "peers": "...", "ranks": "...", "unit": "...",
            "footprint": "...", "gdp": "...", "growth": "...", "metro": "..."},   // the text of every rule
  "indicators": [{                   // comparable per-powiat indicators behind cities.json `indicators` and `indicator_ranks`
    "id": "median_wage", "label": "highest median wage", "label_pl": "najwyższa mediana płac",   // the phrase a card says about a city ranked well on it
    "direction": "desc",             // "desc": the highest value is rank 1; "asc": the lowest value is rank 1
    "format": "pln",                 // int | pln | pct (0..1 fraction) | float | years
    "unit": "PLN per month", "unit_pl": "zł miesięcznie",
    "level": "powiat",               // powiat | podregion | gmina_to_powiat (gminas summed to the powiat) | hex (mean over the map hexes)
    "year": 2026, "source": "pl_gus_place",   // data year and the id in sources.json
    "estimated": false,              // true: an estimate for every city; "city": only where the city's `indicator_flags` say so
    "note": "...", "note_pl": "..."
  }]
}
```

* `year` is **2026** and `population_date` `"2026-06-30"`: the population is the GUS stock at that date. This changes
  the meaning of `year` (it was the year of the last census-based population) and means `growth_years` ends in 2025 while `year`
  is 2026 (see Growth in cities.json).
* `currency: "PLN"`: new; `gdp` and every amount are in zł (not mln).
* `nation.population` is the sum of the 2 479 gminas of GUS `Ludność. Stan i struktura`, never null.
* `yields[].unit` is `workers` (food, production, science, culture) or `PLN` (gold); `industries` lists the PKD sections each
  yield sums (`food` A, `production` B to F, `science` J and M, `culture` R, `gold` the GDP).
* `rules` keys: `cell`, `taken`, `peers`, `ranks`, `unit` (what the yields count), `footprint` (the CORINE threshold),
  `gdp` (the apportioning rule of 380 cities from 73 podregions), `growth`, `metro`.
* `indicators` has 17 entries (ids `median_wage`, `price_m2`, `gdp_per_capita`, `unemployment`, `median_age_youngest`,
  `median_age_oldest`, `higher_education`, `workers_science`, `workers_culture`, `workers_production`, `workers_food`,
  `forest_share`, `built_up_share`, `farm_size`, `growth`, `density`, `commute_out`). The two median-age entries share one
  number, ordered in opposite directions. How each value is made is in its `note`.
  Each definition also has `comparable` (bool) and `not_comparable_between`: null, or the two kinds of city it cannot
  compare (`["city_with_powiat_rights", "land_powiat"]` for `commute_out`, a gmina-based share); the card leaves such an
  indicator out.

## lenses.json

Produced by `pipeline/build/lenses.py`.

```jsonc
{
  "vintage": "GUS 2021-2026; CORINE 2018",
  "groups": [{"id": "people", "name": "People"}, {"id": "prosperity", "name": "Prosperity"}, {"id": "knowledge", "name": "Knowledge"},
             {"id": "life", "name": "Daily life"}, {"id": "faith", "name": "Faith"}, {"id": "hazards", "name": "Hazards"},
             {"id": "land", "name": "Land"}],
  "lenses": [{
    "id": "density", "group": "people", "name": "Population", "icon": "l-people", "emoji": "👥",
    "unit": "people / km²", "format": "int|pln|pct|float|years|category",   // pct values are 0..1 fractions; pln is Polish zloty
    "scale": "log|linear", "domain": [1, 2000],   // 2nd-98th percentile of the hex values, computed at build time
    "ramp": ["#..", "..."], "higher_is": "good|bad|neutral",
    "source": "pl_gus_ludnosc", "year": 2026, "level": "gmina",   // source id, data year, level (see Identifiers and levels)
    "description": "...",
    "values": [number|null],       // per cell; null on non-Polish cells
    "note": "..."                  // the short caveat the legend always shows; required where the table below says so
  }],
  "deferred": [{"id": "sewerage", "reason": "..."}]   // lenses of the 19 that could not be built in time; a deferred lens is absent from `lenses`
}
```

Every lens has `source`, `year`, `level` and `note` (the caveat; at least the level when it is not `gmina`), **or** an entry in
`deferred` with the reason. `level` is one of `gmina`, `powiat`, `podregion`, `hex`; the legend prints "powiat data" for a
powiat lens. `check` fails on a lens with none of the four and no `deferred` entry. The groups include `faith` and `hazards`.
Money lenses use format `float` or `pln` (values in zł).

**Categorical lenses** (`"format": "category"`): each value is an integer index into `categories` (or null);
`"categories": [{"id": "orthodox", "name": "Orthodox", "color": "#…", "description"?: "…"}]` (≥ 2), `ramp` = the
categories' colours in the same order, `"scale": "linear"`, `"domain": [0, n - 1]` (so the ramp stops land exactly on the
colours). The legend shows swatches (click one to show only it) and tooltips show the category name. `check` enforces all
of this.

**The 19 lenses** (ids are a contract with the frontend, which may link to them; the ids of the three land lenses are the
ones already in lenses.json and stay). A county value is spread to hexes with the same population weights for every county
lens; the county columns of counties.json use the same formulas (lens id → column: `age` → `median_age`, `home` → `home_value`,
`farmland` → `crop`).

| id | group | source | format, unit | year, level | note (legend caveat) |
|---|---|---|---|---|---|
| `density` | people | GUS Ludność. Stan i struktura | `int`, people / km² (`log`) | 2026 (30.06), gmina | |
| `income` | prosperity | GUS Rozkład wynagrodzeń, Tabl. 13.B | `pln`, median gross monthly wage by place of residence | 2026 (May), gmina | wages of employees only, not self-employed or farmers |
| `home` | prosperity | DBW 307 | `pln`, median price per m² of flats sold | 2025, powiat | powiat data; price per m², not a house value (the id is kept) |
| `poverty` | prosperity | DBW 503 | `float`, people in households receiving social assistance per 1 000 residents | 2025, powiat | powiat data; **meaning changed** (was a pct share below the poverty line); a benefit count, not an income measure |
| `age` | people | DBW 7 | `years`, median age | 2025, gmina | |
| `foreign_born` | people | NSP 2021 | `pct`, born abroad | 2021, gmina | census 2021 |
| `bachelors` | knowledge | NSP 2021 | `pct`, higher education among people 13+ | 2021, gmina | people 13+, not 25+ |
| `sewerage` | life | BDL, gmina (variable to confirm) | `pct`, share of residents using sewerage | N to confirm, gmina | may sit in `deferred` when the variable is missing |
| `commute` | life | NSP 2021 commuting matrix | `pct`, share of working residents who work outside their own gmina | 2021, gmina | **meaning changed** (was minutes); the census records neither time nor mode |
| `homeownership` | life | NSP 2021 | `pct`, dwellings owned by natural persons | 2021, gmina | |
| `unemployment` | prosperity | GUS | `pct`, registered unemployment rate | X 2026, powiat | powiat data; registered, not the labour-force survey rate |
| `forest` | land | CORINE 2018 (311-313) | `pct`, share of land | 2018, hex | existing lens, unchanged |
| `farmland` | land | CORINE 2018 | `pct`, share of land | 2018, hex | existing lens, unchanged |
| `developed` | land | CORINE 2018 | `pct`, share of land | 2018, hex | existing lens, unchanged |
| `faith` | faith | NSP 2021, Tabl. 7 | `float`, Roman Catholics per 100 residents, domain `[0, 100]` | 2021, gmina | required: 20.6% of residents did not answer the question |
| `faith_tradition` | faith | NSP 2021, Tabl. 7 | `category`, the largest religious minority above 1% | 2021, gmina | required: the categories exclude Roman Catholics; `none` = no minority reaches 1%; 223 gminas have one |
| `amenities` | life | DBW 961 and 574 | `float`, index, `higher_is: good` | 2024-2025, powiat | required: a composite index (recipe in `description`), not a survey of happiness; named "Wellbeing", the id stays |
| `disasters` | hazards | KG PSP | `float`, weather-related fire-service callouts per 1 000 residents (wind, rain, snow, rising water) | 2024 + 2025, gmina | required: callouts, not damage; **meaning changed** (was a count of declarations) |
| `veterans` | people | MON | `float`, veterans per 1 000 residents | IX 2026, powiat | powiat data; **meaning changed** (was a pct) |

* `amenities` (`DBW 961` life expectancy by podregion and `DBW 574` deaths from circulatory diseases and cancers per
  100 000 by powiat): the recipe is `100 − 10 × mean(z)` over the components, with the exact formula and the
  reference mean and SD printed in `description`; the level is `powiat` and the podregion component is assigned to its powiats.
* `faith_tradition` categories (fixed ids, in this order): `orthodox`, `lutheran`, `greek_catholic`, `jehovah`,
  `other_christian`, `other`, `none`. A hex's value is the tradition with the most adherents after summing each gmina's
  adherents by hex weight, or `none` when the largest minority is under 1% of residents; null where the census has no
  answers. Roman Catholics are not a category because the lens shows the largest **minority**. Icon `l-faith-tradition`.
* Icons fall back to the emoji until `web/js/icons.js` has them: `l-faith`, `l-faith-tradition`, `l-amenities`,
  `l-disasters`, `l-veterans`, plus `l-sewerage` and `l-unemployment` for the two replacements.
* `lenses.py` defines `check(web_dir)` (presence, required notes, `level`/`source`/`year`/`note` or `deferred`, a coverage summary).

## resources.json

```jsonc
{
  "class_rule": "Design classification of our own resource types, not data from a publisher: ...", "class_rule_pl": "...",   // quote in the UI
  "types": [{"id": "coal", "name": "Hard coal", "category": "mineral",   // "energy" | "mineral"
             "class": "strategic",                                       // "bonus" | "luxury" | "strategic", see below
             "emoji": "⛏️", "icon": "r-coal", "color": "#3b3b3b",
             "unit": "t", "description": "...", "source": "pl_midas"}],
  "items": [{"type": "lignite", "name": "KWB Bełchatów", "x": 1234.5, "y": 2345.6, "cell": 4321,
             "value": 3937, "detail": "...", "detail_pl": "...",
             "output": 38200000, "output_unit": "t", "output_year": 2025,
             "state": "LD", "city": "1020", "cbsa": "1020"}]   // `cbsa`: LEGACY name of `city`, same value; kept because the City View reads it
}
```

An item whose name is generated by us (wind and solar sums, `Wind farms, gmina X`) also has `name_pl` (`Farmy wiatrowe, gmina X`); the UI shows it in Polish. Items with a proper name (a deposit, a plant) have no `name_pl`.

Each item also has `"state": "LD"` (the voivodeship abbr of the item's `cell`) and `"city": "1020"` (the id of the
cities.json **city** whose powiat contains the cell's gmina, `world.county[cell]`, or `null`). `"cbsa"` carries the same value
under its legacy name; it stays in resources.json only (read by the City View: `web/js/ext/cityView/model.js`, `index.js`) and goes
when the City View reads `city`.

**`class`** (every type, required; `pipeline check` FAILs on anything else): `bonus`, `luxury` or `strategic`, after the
resource classes of strategy games. It is a design classification of our own types, not data from a publisher, and the rule is
published as text in `class_rule` / `class_rule_pl`: `strategic` = fuels and the power plants that burn them (`coal`, `lignite`,
`oil`, `gas`, `coal_plant`, `gas_plant`); `luxury` = `salt`, the one mineral kept for trade and prestige; `bonus` = the rest
(`copper`, `hydro`, `pumped_storage`, `wind`, `solar`).

Poland's types (ids are a contract):

| id | category | what | source | value |
|---|---|---|---|---|
| `coal` | mineral | hard coal, active mining areas | MIDAS (PIG-PIB) | extraction value from Bilans 2025 when available, else area |
| `lignite` | mineral | brown coal | MIDAS | same |
| `copper` | mineral | copper ore | MIDAS | same |
| `salt` | mineral | rock and other salt | MIDAS | same |
| `oil` | mineral | crude oil | MIDAS | same |
| `gas` | mineral | natural gas | MIDAS | same |
| `coal_plant` | energy | coal and lignite power plants (200 MW and up) | JRC power plant database, PSE | MW |
| `gas_plant` | energy | gas power plants (200 MW and up) | JRC, PSE | MW |
| `hydro` | energy | hydro plants | JRC, PSE | MW |
| `pumped_storage` | energy | pumped-storage plants (100 MW and up) | JRC, PSE | MW |
| `wind` | energy | wind farms, sum per gmina from 50 MW; `cell` = the gmina's centre | URE (Mapa OZE) | MW |
| `solar` | energy | solar farms, same rule | URE | MW |

The mineral types are the **active** mining areas; where the Bilans 2025 value of the deposit is not read, `value` is
the area in km² and the type's `unit` says `km²` (a unit per type, not mixed). Types with unit `MW` feed `states.json energy`.
Items are the meaningful sites only (thresholds are in each type's `description`). The frontend draws at most one icon
per cell at low zoom (the highest-ranked type wins) and may show more when zoomed in. There are no nuclear, geothermal or battery types.

```jsonc
"summary": {
  "note": "Totals of the mapped sites only (each type's threshold applies) ...",
  "national": {"coal_plant": {"count": 8, "value": 12000, "unit": "MW"}, "coal": {"count": 20, "value": null, "unit": "km²"}},
  "states":   {"SL": {"coal_plant": {"count": 1, "value": 1200, "unit": "MW"}, "...": {}}}   // only types present
}
```

`summary.national` has every type in `types`; `summary.states` has, per voivodeship abbr with at least one item, the types
present there. `value` is the sum of the items' `value` (nulls skipped), or `null` when no item has a value.

Mining items (`coal`, `lignite`, `copper`, `salt`, `oil`, `gas`) also carry `output` (the deposit's production in
`output_unit`, `t` or `thousand m3`), `output_unit` and `output_year` (2025), from PIG-PIB "Bilans zasobów złóż
kopalin w Polsce wg stanu na 31 XII 2025" (production per deposit). All three are `null` when the item's deposit is not
matched to a Bilans row. `summary.output_rule` (and `output_rule_pl`) states the matching rule in words. Other types have no
`output` keys.

## regions.json

Eager file (under 300 kB): the physical-geographic mesoregions of Poland (Kondracki's regionalisation as published by GDOŚ,
WFS layer `GDOS:Mezoregiony`, 344 objects).

```jsonc
{
  "version": 1, "vintage": "GDOŚ 2024", "sources": ["gdos_mezoregiony"],
  "rule": "Every region with at least 15 hexes is a candidate for a map label, and so is every smaller region that has a hex inside a national park (GDOŚ outline) or whose hexes stand on average at least 600 m above sea level; the others are listed without a label. Where two label boxes would overlap, the label of the region with fewer hexes shrinks in 5% steps until they clear (the floor is 5 km, and 2 km for a region under 15 hexes); a label that still overlaps at its floor is left out.",
  "rule_pl": "...",
  "regions": [{"id": "318.52", "name": "Równina Wołomińska",   // id: GDOŚ code; name: Polish proper name, no `_pl`
               "area_km2": 1234.5,                            // area inside Poland
               "label": {"x": 3900.0, "y": 1100.0, "angle": 0.0, "size": 14.0},  // map km, a point inside the largest piece; size 2 to 40 km; null when unlabelled
               "cells": [4567, 4568],                         // Polish land cells whose centre lies in the region
               "macroregion": "Nizina Środkowomazowiecka"}]   // name or null
}
```

## counties.json

Optional file (the app and `check` work without it). One row per **gmina** on the map (2 479, world.json `counties` order),
**column-oriented**. Gmina ids are TERYT 7 digits (`geoid`), powiat ids 4 digits.

```jsonc
{
  "vintage": "GUS 2021-2026; CORINE 2018",
  "fields": [{"key": "population", "label": "Population", "format": "int", "unit": "people", "higher_is": "neutral",
              "source": "pl_gus_ludnosc", "year": 2026, "level": "gmina", "estimated": false,
              "description": "..."}],    // one entry per column, in column order
  "columns": ["geoid", "name", "state", "powiat", "city", "type", "population", "land_km2", "density", "income",
              "home_value", "poverty", "median_age", "foreign_born", "bachelors", "sewerage", "commute", "homeownership",
              "unemployment", "forest", "crop", "pasture", "developed", "faith", "faith_tradition", "amenities",
              "disasters", "veterans", "farm_size", "cell"],
  "rows": [["0201011", "Bolesławiec", "DS", "0201", "0201", "urban", 37500, 22.0, 1700.0, 7200.0, ...,  12345]]
}
```

`rows[i][j]` is column `columns[j]` of gmina i; `fields` describes each column (`fields[j].key == columns[j]`).

* `state` is the voivodeship abbr; `powiat` the 4-digit powiat code; `city` the id of the cities.json **city** (powiat) the
  gmina belongs to (every gmina has one, so never null); `type` is `urban`, `rural` or `urban_rural`.
* `format` is one of the lens formats plus `text` (geoid, name, state, powiat, city, type, faith_tradition) and `km2`; `pct`
  values are **0..1 fractions**, money is PLN (`pln`). Metrics are computed exactly as the matching lenses (see the table in
  lenses.json). `density` = GUS population ÷ land area (people / km²). `foreign_born`, `bachelors`, `commute`,
  `homeownership`, `faith` and `faith_tradition` are NSP 2021 (gmina); `poverty`, `home_value`, `unemployment`, `veterans`
  and `amenities` come at **powiat** level and are repeated for every gmina of the powiat.
* Land shares (`forest`, `crop`, `pasture`, `developed`) are the mean of the hex shares over the gmina's sample points
  (`_world.county_samples`: a hex counts once per sample of the gmina in it), `null` for a gmina that no sample hits.
  `crop` is the farmland lens' column. `cell` (format `int`) is a representative Polish land cell: the one nearest the
  gmina's centre, in its own voivodeship where possible, so a gmina smaller than a hex can still be framed.
* **`fields[]` entries** have `key`, `label`, `format`, `unit`, `higher_is`, `description` and four required provenance keys:
  `source` (a sources.json id), `year` (the data year; an int, or `"2024-2025"` for a pooled value), `level` (`gmina`,
  `powiat`, `podregion`, `hex`, `wojewodztwo`) and `estimated` (bool; true when the column's value for the gmina is
  computed by the pipeline rather than published at its `level`: the hex-sampled land shares and the `amenities`
  composite). `null` always means no data. The columns are the lenses listed above (`sewerage`, `unemployment`, …).
* `farm_size` (format `float`, unit `ha`, 1 decimal) is the average agricultural land (UR) per agricultural holding, from the
  Agricultural Census 2020 (source `pl_gospodarstwa`, GUS BDL P4138 variable 1633208, as published, year 2020). Its `fields[]`
  entry has `level: "powiat"`, `estimated: false`: the powiat value is repeated for every gmina of the powiat; `null` where GUS has no value.
* `faith_tradition` is `text`: a category id of the lens (`orthodox` ... `none`), `null` where the census has no answers.

## Optional map-layer files

Every file below is **optional**: the app and `check` work without it, and each owning builder validates its own file with
a `check(web_dir)` (see Pipeline conventions). Shared rules:

* Top level always has `"version": 1`, `"vintage"` (a human string, or `{part: string}`), and `"sources": [source ids]`
  (sources.json ids, so the Almanac can cite them).
* `cell` = a world.json cell index (pointy-top odd-r, `row * cols + col`); a site's `cell` is a Polish land cell
  (`owner >= 0`) unless stated. `x`, `y` = map km. The key names stay, the values are Polish: `county` = the 7-digit TERYT gmina from
  world.json `counties` (or null), `city` = a cities.json city `id` (4 digits, or null; legacy key `cbsa` holds the same value), `state` = voivodeship abbr (`MZ`).
* Money is **PLN** (whole złoty, not thousands or millions); shares are 0..1 fractions;
  `null` = unknown, never `0`. A value that is a **lower bound** (suppressed parts left out) says so (`lower_bound: true`
  or a `suppressed` count).
* Rules that pick things (districts, wonders, routes) are published inside the file as text (`rule` / `rules`) so the UI
  and the Almanac can quote them.
* **Loading** (browser): `infrastructure`, `military`, `wonders`, `trade` load eagerly right after the first frame (keep
  each **under ~300 kB**); `citizens`, `districts`, `disasters` load on demand with `app.loadData(name)`.

### citizens.json (lazy)

The mix of people of each city, for the City View's person icons. Built by `pipeline/build/citizens.py` from
`pl_gus_praca` (GUS Tabl. 26, working residents per PKD section, 31.12.2025), `pl_gus_ludnosc` (age groups, 30.06.2026),
`pl_nsp_obywatele` (NSP 2021 BDL variables: education) and `pl_nsp_dojazdy` (NSP 2021 commuting matrix). Powiat level: a city is
its powiat, and gminas sum into the powiat by the first 4 TERYT digits. `cities` has the 380 `tier: "city"` ids only (a town has
no citizens); `national` is the row for Poland. About 600 kB: load on demand. Figures are computed in the pipeline with
**largest-remainder rounding** (each row's `figures` sum exactly to its icon count), so the frontend only draws icons.

```jsonc
{
  "version": 1, "vintage": "GUS NSP 2021; GUS 30.06.2026", "year": 2026,
  "sources": ["pl_gus_praca", "pl_nsp_obywatele", "pl_gus_ludnosc", "pl_nsp_dojazdy"],
  "figures": {"work": 20, "age": 10, "commute": 10},         // icons per row; education and origin have none
  "rows":    {"work": "Working residents by sector of employment", "age": "…", "commute": "…", "education": "…", "origin": "…"},
  "rows_pl": {"work": "Pracujący według sekcji PKD", "...": "..."},
  "groups": {   // categories per row, in display order; every entry has key, label, label_pl, lines, icon (c-*)
    "work": [{"key": "agriculture", "label": "Agriculture, forestry and fishing", "label_pl": "Rolnictwo, leśnictwo i rybactwo",
              "lines": "PKD A", "icon": "c-farmer"},
             {"key": "industry"}, {"key": "construction"}, {"key": "trade_transport"}, {"key": "knowledge"},
             {"key": "public_admin"}, {"key": "education_health"}, {"key": "other_services"}],
    "age": [{"key": "child"}, {"key": "young"}, {"key": "midlife"}, {"key": "elder"}],
    "commute": [{"key": "own_gmina"}, {"key": "other_gmina"}, {"key": "metro_core"}],
    "education": [{"key": "primary"}, {"key": "basic_vocational"}, {"key": "secondary"}, {"key": "higher"}],
    "origin": [{"key": "since_birth"}, {"key": "other_gmina"}, {"key": "abroad"}]
  },
  "rule": {"specialist_high": 1.5, "specialist_low": 0.67, "min_share": 0.01, "max_high": 4, "max_low": 2,
           "text": "...", "text_pl": "..."},                  // quote in the UI
  "deferred": [{"row": "origin", "reason": "bdl_gmina_variable_not_fetched"}],   // rows no city has, and why
  "national": { /* a row */ },
  "cities": {"1465": { /* a row */ }}
}
// a row (every row object is null when the source has no value for that city: never zeros):
{
  "work":      {"total": 941200, "counts": {"agriculture": 4853, "...": 0}, "shares": {"agriculture": 0.005}, "figures": {"agriculture": 0},
                "lower_bound": []},                          // group keys whose sum leaves out a withheld section
  "age":       {"total": 1866929, "counts": {}, "shares": {}, "figures": {}, "median": 42.4 | null, "median_estimated": true},
  "commute":   {"total": 941200, "counts": {}, "shares": {}, "figures": {},
                "metro_core_applicable": true, "metro_core_lower_bound": true},
  "education": {"total": 1571788, "counts": {}, "shares": {}, "higher_share": 0.486},
  "origin":    null,                                          // null for every city and for `national` (see `deferred`)
  "specialists": [{"row": "work", "key": "knowledge", "share": 0.349, "national": 0.127, "ratio": 2.75}]
}
```

* **`work`** (working residents by place of residence, GUS Tabl. 26): eight groups of the 19 PKD sections `A` to `S` (the
  section is the employer's main activity; residence stands for workplace): `agriculture` = A; `industry` = B, C, D, E;
  `construction` = F; `trade_transport` = G, H, I; `knowledge` = J, K, L, M (information, finance, real estate and professional
  services); `public_admin` = O; `education_health` = P, Q; `other_services` = N, R, S. They sum to `total`. Where GUS withheld
  a section, the group's count is the sum of the published sections, a **lower bound**, and the group key is listed in
  `lower_bound` (`[]` when nothing is withheld; the UI prints "at least"). A group with no published section makes the row null.
  `lines` is the PKD letters.
* **`age`**: GUS five-year groups at 30.06.2026 grouped into `child` (0 to 14), `young` (15 to 29), `midlife` (30 to 59),
  `elder` (60 and over); the bounds are printed in `groups.age[].label`. `median` is interpolated inside the five-year groups
  (`median_estimated: true`), and null when it falls in the open group 75+.
* **`commute`**: working residents (`total` = the powiat's working residents of Tabl. 29, 2025) in three disjoint keys.
  `metro_core` = leavers to the core city of the resident's metropolis (NSP 2021 matrix, a different powiat); `other_gmina` =
  all other leavers; `own_gmina` = the residual: working residents minus leavers, so it also holds people with no fixed
  workplace. The two dates differ, so the split is approximate. Flows of fewer than 3 people are not in the matrix, so
  `metro_core` is a lower bound where it applies (`metro_core_lower_bound: true`). A city outside a metropolis, or the core itself,
  has `metro_core: 0` with `metro_core_applicable: false` and `metro_core_lower_bound: false` (a zero by definition, not a gap).
  The row is null when the leavers exceed the working residents.
* **`education`** (people 13+, NSP 2021): `primary` (primary and lower), `basic_vocational`, `secondary` (incl. post-secondary),
  `higher`; `higher_share` = the share of `higher`.
* **`origin`** (years of residence and country of birth) has no data: BDL publishes the variables per gmina and they are not
  fetched. `origin` is null in every row and listed in `deferred`; `groups.origin` and `rows.origin` stay so the interface
  can name the row.
* `counts` are whole people; `shares` = count ÷ `total`, 3 decimals; every category of a row is present (a category can be 0).
* `specialists`: categories of the `work`, `age`, `commute` and `education` rows whose share is ≥ 1.5× (up to 4, strongest
  first) or ≤ 0.67× (up to 2, strongest first) the `national` share; categories under 1% both in the city and nationally are
  skipped; `metro_core` is skipped where it does not apply. Ratios use unrounded shares. `national.specialists` is `[]`.

### districts.json (lazy)

Real industry specialisation, as strategy-game districts. Built by `pipeline/build/districts.py` from `pl_gus_praca` (GUS
Tabl. 26: working residents per PKD section, by place of residence, powiat; 31.12.2025), `radon` (RAD-on universities,
geocoded with the GUGiK address service), `pl_gus_transport` (ports, airports), `ourairports`, `gisco_ports`, `pl_clc` (CORINE
class 121), `pl_midas` and `jrc_ppdb` (through resources.json), and infrastructure.json. `sources` lists the ones used; `year`
2025. Only `tier: "city"` ids appear in `cities` (380); a town has none. About 390 kB: load on demand.

```jsonc
{
  "version": 1, "vintage": "GUS Pracujący w gospodarce narodowej XII 2025; RAD-on and GUGiK geocoder; …", "year": 2025, "sources": ["pl_gus_praca", "radon", "…"],
  "rule": {"min_lq": 1.25, "min_jobs": 1000, "min_share": 0.01, "specialty_lq": 3.0, "specialty_jobs": 5000, "specialty_share": 0.005,
           "max_per_city": 5, "badge_lq": 6.0, "badge_share": 0.03, "badge_port_tons": 10000000,
           "text": "…", "text_pl": "…",                 // the selection rules, quote in the UI
           "site_note": "…", "site_note_pl": "…",       // where each district stands, and the cited plant list
           "university_rule": "…", "university_rule_pl": "…"},   // how the city's main university is chosen
  "catalog": [{
    "id": "campus", "name": "Campus", "name_pl": "…", "icon": "d-campus", "color": "#4a7bd0",
    "pkd": ["J", "M"],                                   // PKD sections summed for the district's score; [] when it has none
    "sub": {"J": "Information and communication", "M": "…"}, "sub_pl": {"J": "…", "M": "…"},   // the listed specialities
    "badge": {"id": "scientific", "label": "Knowledge city", "label_pl": "…", "labels": {"J": "Tech city"}, "labels_pl": {"J": "…"}},
    "description": "…", "description_pl": "…", "caveat": "…" | null, "caveat_pl": "…" | null,
    "site_rule": "…", "site_rule_pl": "…"
  }],
  "national": {"emp": 15099918, "sections": {"A": 1127501, "B": 126120, "…": 0}},   // Poland's working residents, in total and per PKD section
  "cities": {"1465": {
    "emp": 941200,                                       // the city's working residents
    "top": [{"pkd": "K", "emp": 94628, "lq": 2.52, "suppressed": 0, "lower_bound": false}],   // up to 6 sections by LQ (LQ > 1)
    "districts": [{"id": "campus", "basis": "gus", "lq": 2.82, "emp": 157377, "share": 0.133,
                   "sub": "M", "sub_lq": 2.1, "sub_emp": 60000, "sub_lower_bound": false,   // strongest speciality (null if none)
                   "via": "broad",            // "broad" (the district passes) | "specialty" (only a speciality does) | "register"
                   "strength": 101000,        // jobs above the national norm, emp − emp/LQ: the ranking key (null for register districts)
                   "suppressed": 0, "lower_bound": false,
                   "cell": 9123, "site_source": "radon", "site_name": "Uniwersytet Warszawski" | null,
                   "site_source_name": "RAD-on, register of universities", "site_source_name_pl": "RAD-on, rejestr uczelni",   // the human name of `site_source`
                   "site_value": null, "site_value_unit": "t" | "passengers", "site_value_year": 2025 | null}],   // `site_value_unit` and `site_value_year` (the year of the GUS Transport figure, from `infrastructure.json`) only on harbor and aerodrome
    "badge": {"id": "scientific", "label": "Knowledge city", "label_pl": "…", "district": "campus", "basis": "gus",
              "text": "Campus: 2.8× the national share of working residents", "text_pl": "…"} | null
  }},
  "metros": {"PL001": {"core": "1465", "members": ["1465", "1434"], "emp": 1683931,
                       "top": [], "districts": [], "badge": null}},   // metros.json ids; the cities' jobs added up, same shape as a city
  "counties": null
}
```

* **LQ.** The location quotient of a district = (city jobs in its sections ÷ city jobs in all sections) ÷ (the same national
  ratio), over the 19 PKD sections `A` to `S` of Tabl. 26 (sections T and U are not in the table). A metropolis (`metros`) is
  the sum of its member cities against Poland. `counties` is `null`.
* **Selection** (also in `rule.text`): a district appears when its summed LQ ≥ 1.25 and it has ≥ 1,000 jobs or ≥ 1% of the
  city's jobs (`via: "broad"`), or when one of its specialities has LQ ≥ 3 with ≥ 5,000 jobs or 0.5% of the city's jobs and never
  under 1,000 (`via: "specialty"`; `lq` is then below 1.25). Districts are ranked by `strength`, at most 5 per city, register
  districts first. Jobs are by place of residence: the section is the employer's main activity and residence stands for
  workplace.
* **Withheld sections.** A section GUS withheld contributes nothing to a sum; the district gets `suppressed` = the count of
  withheld sections in its sums and `lower_bound: true` (the UI prints "at least"); a district whose every section is withheld
  is not produced. A city's `jobs_suppressed` (cities.json) is the source.
* **`basis`** per district: `"gus"` (passes by LQ on its sections) or `"rejestr"` (pinned to a register object: the district
  exists because the object does; no LQ test, so `lq`, `emp`, `share` and `strength` are `null` and `via` is `"register"`). Each
  entry has `cell` (the hex of the object, or the city's `cell`), `site_source` (see table), `site_name` (the object, a proper
  name; `null` for `centre` and `clc_121`) and `site_value` (see table; otherwise `null`).
* **Badge.** `badge` = the strongest district's badge, unless a listed district has LQ ≥ `badge_lq` (6) and ≥ `badge_share` (3%)
  of the city's jobs, in which case the strongest such district; or a harbor whose port handles at least `badge_port_tons`
  (10 million tonnes). The label is the speciality's nickname (`badge.labels[sub]`) when that speciality has LQ ≥ 3, else the
  district's generic one: Knowledge city, Finance city, Factory town, Port city, Arts city, Resort city, Air hub, Government town,
  Military town, Utility town. `basis` is `"gus"` or `"rejestr"`. No "Motor city" badge is awarded: there is no cited
  list of car and van plants, and jobs by section cannot show it. "Capital city" only for the capital; badges of the
  centre districts only in cities with powiat rights. `null` when no district passes ("diversified").
* **Main university** (`radon`): RAD-on has no enrolment, so `rule.university_rule` states how the city's main university is
  chosen: a rule, not a measurement.
* **Encampment.** `encampment` has no PKD sections. The military layer (military.json) fills its slot: it adds the district to
  `cities.<id>.districts[]` with `basis: "rejestr"` and `site_source` `mon_garrison`, `mon_airfield` or `bdoo_range`. A city
  without such an object has no encampment; `catalog[].caveat` of `encampment` says so while no city has one.

| id | PKD sections | rule and site (the site decides `cell`; `site_source` in brackets) |
|---|---|---|
| `campus` | J, M | `rejestr`: the powiat holds the seat of an operating academic university (RAD-on `uTypeName` "akademicka"); `lq` of J+M is shown as information. Site: the head-office address of the city's main academic university, geocoded (`radon`), else the city's `cell` (`centre`) |
| `commercial_hub` | K | `gus`, only in cities with powiat rights (in land powiats a residence-based quotient measures commuting). Site: `centre` |
| `industrial_zone` | C, B | `gus` with the quotient threshold, or `rejestr` (`lq` null) when a mine of the powiat is the site. Site: a mine or thermal plant of the powiat when mining is the strongest section (`resources`; `site_value` is the item's value); else the hex of the city's `footprint` with the largest CORINE class 121 share (`clc_121`; `site_value` is that share) |
| `harbor` | none | `rejestr`: every `infrastructure.json` port of the city. Site: the port's cell; `site_value` = tonnes handled, `site_value_unit: "t"`, `site_value_year` = the year of that figure (`gus_transport`) |
| `theater_square` | R | `gus`, only in cities with powiat rights. Site: `centre` |
| `entertainment_complex` | I | `gus`, only in cities with powiat rights. Site: `centre` |
| `aerodrome` | none | `rejestr`: every `infrastructure.json` airport whose point lies in the city's powiat (PRG powiat polygon), so an airport appears in one city only. Site: the airport's cell; `site_value` = passengers (GUS Transport), `site_value_unit: "passengers"`, `site_value_year` = the year of that figure (`ourairports`) |
| `government_plaza` | O | `rejestr`: the 18 seats of a voivode or a marshal's office (16 capitals plus Toruń and Zielona Góra). Site: `centre` |
| `encampment` | none | `rejestr`: a military.json garrison, military airfield or training-ground polygon. Site: that object (`mon_garrison`, `mon_airfield`, `bdoo_range`) |
| `aqueduct` | D, E | `gus`, only when a power plant or dam lies in the powiat. Site: the largest hydro or pumped-storage plant of the powiat, else its largest thermal plant (`resources`; `site_value` = its value) |

The `site_source` values are `radon`, `clc_121`, `gus_transport`, `ourairports`, `resources`, `mon_garrison`, `mon_airfield`,
`bdoo_range`, `centre`. The selection rules stay in the file as text (`rule.text`, `rule.site_note`,
`catalog[].site_rule`).

### infrastructure.json (eager)

Tile improvements: roads and rail rasterised onto hex links (no polylines), plus ports and airports as sites. Built by
`pipeline/build/infrastructure.py` from BDOO (roads `OT_SKDR_L`, rail `OT_SKTR_L`, source `pl_bdoo`), GUS Transport 2025
(`pl_gus_transport`), OurAirports (airport coordinates) and GISCO PORT_2013 (port coordinates). Under ~300 kB.

```jsonc
{
  "version": 1,
  "vintage": {"roads": "BDOO (2026 download)", "rail": "BDOO", "ports": "GUS Transport 2025, ports of 100 thousand tonnes and up",
              "airports": "GUS Transport 2025, civil airports"},
  "sources": ["pl_bdoo", "pl_gus_transport", "ourairports", "gisco_ports"],
  "rules": {"roads": "…", "rail": "…", "ports": "…", "airports": "…"},   // selection rules, quotable in the UI
  "road_classes": [{"id": "motorway", "name": "Autostrada"}, {"id": "expressway", "name": "Droga ekspresowa"},
                   {"id": "national", "name": "Droga krajowa"}],
  "rail_tiers": [{"id": "main", "name": "Main line"}, {"id": "secondary", "name": "Secondary line"}],
  "hubs": {"L": "Large hub", "M": "Medium hub", "S": "Small hub"},
  "roads": [[3721, 3722, 0, "A4"]],     // [cell a, cell b, class index, route name or null]; a < b, neighbours, unique pair
  "rail": [[3721, 3845, 0]],            // [a, b, tier index]; a < b, neighbours, unique pair
  "ports": [{"id": "gdansk", "name": "Gdańsk", "type": "coastal", "rank": 1,
             "tons": 56000000, "year": 2025,                               // metric tonnes (GUS), not short tons
             "x": …, "y": …, "cell": 9123, "county": "2261011", "city": "2261", "state": "PM"}],   // sorted by rank
  "airports": [{"id": "EPWA", "name": "Warszawa Chopin", "city": "Warszawa", "hub": "L|M|S",
                "passengers": 21000000, "cargo_t": 65000, "year": 2025,
                "x": …, "y": …, "cell": …, "county": "1465011", "city": "1465", "state": "MZ"}]   // sorted by passengers, desc
}
```

* **Roads** come from BDOO classes: `motorway` (autostrada), `expressway` (droga ekspresowa), `national` (droga krajowa).
  Route names are `A4`, `S7`, `DK 1` (the BDOO European number such as E77 is replaced by the national number through a
  table in the builder); where several routes share a link the lowest class wins, then the lowest number. Class index = position in
  `road_classes`. **Rail** from BDOO: `main` = double-track and electrified lines, `secondary` = every other active line (index
  0 / 1 in `rail_tiers`).
* **Links** join **neighbouring** cells, at least one end on Polish land (`owner >= 0`) and neither end foreign land
  (`owner == -2`). Each line is sampled every 4 km, gaps are filled by a hex line walk, and a cell the line only clips at a corner
  is ignored. A pair appears once, with its best class. Samples inside foreign land are ignored.
* **Ports**: the 7 seaports with at least 100 thousand tonnes in GUS Transport 2025 (dział 8, Tabl. 4); `tons` are metric tonnes
  of goods handled. **Airports**: the 15 civil airports of GUS (dział 4, Tabl. 10 and 11); `passengers` = all passengers
  in 2025 (both directions, **not enplanements**), `cargo_t` = cargo in tonnes
  (null when not reported, never 0). `hub` by share of the airports' total passenger traffic: `L` from 1%, `M` from
  0.1%, `S` for the rest (`hub` is never null).
* A site's `cell` is the Polish land cell at its point, else the nearest within 2 hexes; `x`/`y` stay the true position (a
  port's may be on water). `state` = voivodeship abbr, `county` = the 7-digit gmina at the cell's centre, `city` = the id of the
  cities.json city whose powiat holds that gmina. The legacy `cbsa` key was removed (nothing in web/js reads it here).

### trade.json (eager)

Road freight as continuous corridors of one road each, and rail freight between regions. Built by `pipeline/build/trade.py`
from `gddkia_gpr` (GDDKiA General Traffic Measurement, GPR 2025) and `eurostat_rago` (`tran_r_rago`), after infrastructure,
whose road links the `links` follow. Under 300 kB. Version 2 replaced the city-to-city fragments with `corridors`; the legacy `routes` and `zones` views were removed (the frontend reads `corridors`).

```jsonc
{
  "version": 2, "vintage": "GDDKiA GPR 2025; Eurostat tran_r_rago 2020", "year": 2025, "sources": ["gddkia_gpr", "eurostat_rago"],
  "unit": "heavy_vehicles_per_day",
  "unit_label": "heavy vehicles per day", "unit_label_pl": "pojazdy ciężkie na dobę",
  "rule": "Corridors: …", "rule_pl": "...",              // quote in the UI
  "path_note": "GPR measures a section, not a trip: …", "path_note_pl": "...",   // quote in the UI
  "links_note": "…", "links_note_pl": "...",              // quote next to the thickened network
  "corridors": [{"id": "A4", "rank": 1, "road": "A4", "length_km": 631.2, "value": 9120, "value_peak": 17402,
                 "peak_section": {"id": "10101", "name": "W. OPOLE /A4/ - W. …"},
                 "work": 5756000, "sections": 61, "road_total_km": 668.0, "path": [6227, 6133, "…"]}],   // 15, rank order, work descending
  "links": [[6133, 6227, 10234, "A4"]],   // [cell a, cell b, heavy vehicles per day, road], a < b, unique pairs
  "rail": {"unit": "t", "unit_label": "tonnes", "unit_label_pl": "tony", "year": 2020, "level": "nuts2",
           "rule": "...", "rule_pl": "...", "note": "...", "note_pl": "...",
           "suppressed": 53,            // region pairs with no published direction (never shown as 0)
           "suppressed_cells": 146,     // confidential region-to-region cells (of 272)
           "missing_cells": 13,         // cells Eurostat does not have
           "regions": [{"id": "PL21", "name": "Małopolskie", "cell": 7761, "x": 459.6, "y": 610.7}],   // 17, id order
           "flows": [{"a": "PL21", "b": "PL22", "value": 9046911, "partial": false}]}   // a < b
}
```

* **A corridor is one road, end to end.** Each GPR section is traced onto hex links (as before); the sections of one road are
  grouped by base number (`A1a`..`A1d` → `A1`, `S8b` → `S8`, a bare `94` → `DK 94`; `road` is the label as in
  infrastructure.json). The road's links form a graph. **Gaps:** the road is taken as its longest continuous piece, namely the
  connected piece with the most links, and in it the longest chain of links (side branches and loops are dropped); the rest of
  the road is not in the corridor (`road_total_km` is the whole measured road, so the share left out is visible). `path` is that
  chain, an ordered list of hex cells, **continuous**: each consecutive pair are neighbours. The sections on the chain are those
  with at least half of their links on it.
* **Numbers over those sections.** `length_km` = the sum of their GPR lengths; `value` = the mean heavy vehicles per day weighted
  by section length (an integer); `value_peak` = the busiest section's count and `peak_section` its GPR `id` (section number)
  and `name`; `work` = vehicle-kilometres per day = Σ section count × section length (an integer); `sections` = how many.
  Path cells are drawing aids and follow the traced section lines, not the km.
* **Selection.** The file keeps the **15** corridors with the largest `work` among roads whose `length_km` is at least 100 km,
  sorted by `work`, descending (`rank` 1..15, `id` = `road`). The rule text states this and quotes the numbers.
* **`links`**: every road link of infrastructure.json `roads` that GPR measures, `[cell a, cell b, heavy vehicles per day, road]`
  with a < b, one entry per pair; where several sections share a link the busiest counts. It lets the UI thicken the whole road
  network by traffic. Links of roads not measured by GPR are absent, never 0.
* **Heavy vehicles** are GPR's lorries without a trailer and lorries with a trailer, per day, annual mean on national-road
  sections. Buses are not counted. Disclaimer, in the rule text and the UI: heavy vehicles on a section, including transit;
  not tonnes, not zloty.
* **Rail layer** (unchanged, the `rail` object): tonnes between the **17** NUTS-2 regions of the 2016 classification that
  Eurostat's 2020 data use (`id` = NUTS code, `name` the voivodeship; Mazowieckie is split into `PL91` Warszawski stołeczny and
  `PL92` Mazowiecki regionalny). `cell`/`x`/`y` anchor the region at its largest city. `flows` lists the pairs where at least one
  direction is published, both directions summed; `partial: true` when only one direction is published, so `value` is a lower
  bound. Pairs with no published direction are counted in `suppressed` and are not in `flows`. **The UI shows rail off by
  default** (a separate layer the user switches on).

### roads.json (eager)

Smooth real geometry of the national roads and of the railways, for the map's line layer (the hex-link roads of
infrastructure.json stay). Built by `pipeline/build/roads.py` from BDOO (`pl_bdoo`, keys `roads_lines` and `rail_lines`:
operating segments of the road layer `OT_SKDR_L` managed nationally, and of the rail layer `OT_SKTR_L`), GDDKiA GPR 2025
(`gddkia_gpr`) and the corridors of trade.json. `roads_regional.json` (next section) holds the voivodeship roads in the same
shape. About 0.8 MB; the builder's check WARNs above 1.5 MB and FAILs above the per-file limit of the package step.

```jsonc
{
  "version": 1, "vintage": {"roads": "BDOO 2026 (object versions 2026-04-27)", "traffic": "GDDKiA GPR 2025"},
  "vintage_pl": {"roads": "BDOO 2026 (wersje obiektów z 2026-04-27)", "traffic": "GDDKiA GPR 2025"}, "year": 2025,
  "sources": ["pl_bdoo", "gddkia_gpr"],
  "rule": "…", "rule_pl": "…",                   // road identity, segment selection, simplification, rail tiers
  "traffic_rule": "…", "traffic_rule_pl": "…",   // how the traffic numbers are made, and that no data is not zero
  "powiat_rule": "…", "powiat_rule_pl": "…",     // powiaty are found by hex (5 km cells)
  "levels": [{"id": 0, "tolerance_km": 1.0}, {"id": 1, "tolerance_km": 0.25}, {"id": 2, "tolerance_km": 0.06}],
  "classes": [{"id": "motorway", "name": "Motorway", "name_pl": "Autostrada", "level": 0},
              {"id": "expressway", "name": "Expressway", "name_pl": "Droga ekspresowa", "level": 0},
              {"id": "national", "name": "National road", "name_pl": "Droga krajowa", "level": 1},
              {"id": "regional", "name": "Voivodeship road", "name_pl": "Droga wojewódzka", "level": 2}],
  "rail_tiers": [{"id": "main", "name": "Main line", "name_pl": "Linia główna", "level": 1},
                 {"id": "secondary", "name": "Secondary line", "name_pl": "Linia pozostała", "level": 2}],
  "roads": [{"id": "A2", "class": "motorway", "number": "A2", "label": "A2", "level": 0, "length_km": 534.41,
             "powiaty": ["1465", "…"],
             "traffic": {"sdrr": 34859, "hgv": 7731, "sdrr_peak": 110595, "peak_section": {"id": "10935", "name": "…"},
                         "sections": 36, "measured_km": 523.3} | null,
             "corridor": {"rank": 3, "value": 8282, "value_peak": 16363, "work": 3663396, "length_km": 442.3} | null,
             "geom": [[[x, y, x, y, "…"], "…"], [[…]], [[…]]]}],
  "rail": [{"id": "rail-1", "line": "1", "tier": "main", "level": 1, "length_km": 0.0, "tracks_max": 2, "electrified": true,
            "powiaty": ["…"], "traffic": null, "geom": [null, [[…]], [[…]]]}]
}
```

* **A road is a class and a number.** `class` is one of `classes[].id`; `level` is that class's `level` (the coarsest level at
  which the road is drawn): 0 motorway and expressway, 1 national road, 2 voivodeship road. `number` is the number as a
  person writes it without the prefix for DK and DW (`"A2"`, `"S7"`, `"7"`, `"627"`); `label` is what the map prints
  (`"A2"`, `"S7"`, `"DK 7"`, `"DW 627"`); `id` is the label without spaces (`"DK7"`). The segments of one road are stitched
  into lines (ends within 10 m, at a branch the straightest continuation), so a road has one or several lines.
* **Number rules.** BDOO's number is used as published. A segment with a European number beside the national one (E77 beside 7)
  takes the national number; where a segment lists several numbers that are not European, the first listed wins. A segment with a European number only takes the national number of the route it overlaps in the
  same hexes, among the numbers the builder keeps for that E-road, else the first listed (`E_ROUTES` of infrastructure.py);
  one without a match counts as unnumbered. A bare number counts as DK on a national-road segment and as A or S on a
  motorway or expressway segment only when that A or S number is published elsewhere in the data. A national segment
  with an S or A number takes the class of its number. A segment with no usable number is **drawn**: one entry per class with
  `number: null`, `label: null`, `id: "<class>-unnumbered"` (`"motorway-unnumbered"`, `"expressway-unnumbered"`,
  `"national-unnumbered"`), `traffic: null`, `corridor: null`. The rule text states how many segments that is.
* **`length_km`** = the sum of the segments' lengths in EPSG:2180 metres, measured before simplifying, rounded to 0.01 and never below 0.01 (a very short road is never 0; the check FAILs on 0).
* **`powiaty`**: city ids (cities.json, `tier == "city"`, 4 digits) in order of first appearance along the road's lines, the
  longest line first, each once. Each line is sampled every 1 km, a sample falls in a hex, the hex belongs to the gmina holding
  its centre and the gmina to its powiat. It is by hex: a powiat next to the road can appear, a narrow one it crosses can be
  missing (`powiat_rule` says so).
* **`traffic`** (national roads A, S, DK only): GPR sections are grouped onto the road by their road label exactly as trade.json
  groups them (`A1a` to `A1d` are A1, `S8b` is S8, a bare `94` is DK 94). `sdrr` = mean of the sections' all-vehicle count per
  day weighted by section length (integer), `hgv` = the same for heavy vehicles (lorries without and with trailer; sections with
  no heavy-vehicle count are left out of that mean; null when none has one), `sdrr_peak` = the busiest section's count and
  `peak_section` its GPR `id` and `name`, `sections` = how many sections, `measured_km` = their summed GPR length (rounded to
  0.1). **`traffic` is null** for a road with no GPR section, for every voivodeship road, every rail line and every
  unnumbered entry; never 0. GPR rules the builder applies (stated in `traffic_rule`): a section whose road label names several roads, on separate lines (`S6` and `A1`) or joined by a slash (`A8e/S5f`, `35/S8e`), counts for each of them, once per road (the `corridor` figures come from trade.json, which counts such a section only for its first label, and `traffic_rule` says so); sections with no all-vehicle count (`-`) are left out of `sections` and `measured_km`. `traffic_rule` says so in plain words, because the panel quotes it.
* **`corridor`**: the five fields `rank`, `value`, `value_peak`, `work`, `length_km` copied from the trade.json corridor whose
  `id` equals the road's `label`; null when the road has no corridor (only the 15 longest-running corridors exist).
* **`geom`**: three entries, one per level of `levels`. Entry `k` is `null` when `k < level`; otherwise a list of lines, each a
  **flat** array `[x, y, x, y, …]` in map km rounded to 2 decimals, simplified (Douglas-Peucker) with that level's
  `tolerance_km` from the full-detail line (BDOO thinned to 20 m); a line that collapses to one point is dropped, and a road or rail line left with no line at its own level is left out of the file (BDOO parts shorter than a metre). The browser
  draws `geom[levelAt(Rpx)]`. Coordinates lie inside `0 .. world.width` and `0 .. world.height`.
* **Rail** (`rail[]`, only in this file): lines grouped by the published line number (`line`; segments with no number go into
  `rail-unnumbered-main` and `rail-unnumbered-secondary` with `line: null`). `tier`: `main` when at least half of the line's
  length is double-track and electrified, else `secondary`; `level` is the tier's `level` (main 1, secondary 2). `tracks_max` =
  the most tracks on any segment, null when no segment states them; `electrified` = at least half of the length is. `traffic` is
  always null (GPR measures roads only); `geom` as for roads, null for `k < level`. Operating standard and broad gauge only: narrow-gauge tracks (`tor wąski`) are excluded.
* **Sizes and tolerance.** The three tolerances are in the data (`levels`); they are tuned so the eager file stays small. Both
  files are served gzip-compressed by static hosts.
* **Texts** with `_pl`: `vintage` (`vintage_pl`, same keys), `rule`, `traffic_rule`, `powiat_rule`, `classes[].name`, `rail_tiers[].name`. They quote counts (unnumbered
  segments, European numbers) and name no code identifiers.

### roads_regional.json (lazy)

The voivodeship roads (DW) in the shape of roads.json, loaded on demand when the map reaches level 2 (`app.loadData`). Same
top-level keys except that there is no `rail` and no `rail_tiers`. About 0.6 MB.

* `roads[]` has class `regional` and level 2, so `geom` is `[null, null, [[…]]]`: voivodeship roads have geometry only at the
  finest level. Identity: BDOO segments managed by the voivodeship (`wojewódzka`) with a number of one to four digits
  (`"DW 627"`, number `"627"`). A missing number, or a manager-style code such as `520012W`, makes the segment unnumbered; they are
  drawn in one entry `regional-unnumbered` (number null, label null, traffic null) and the rule text gives their count.
* `traffic` is null for every road and `corridor` is null: GPR measures national roads only, and `traffic_rule` (with its `_pl`)
  says so plainly for the panel to quote. `powiaty` as in roads.json.
* Check (`pipeline check`): shape, class and level agree, `geom` is null for `k < level`, coordinates inside the map, powiaty are
  city ids, DW and rail traffic null, national traffic never 0, `_pl` texts present, file size reported (FAIL above the
  package limit, WARN for roads.json above 1.5 MB). Both files are optional; a missing one is a NOTE.

### military.json (eager)

Built by `pipeline/build/military.py` from `pl_mon_garrisons` (the garrison annex of the regulation of the Minister of National
Defence, Dz.U. 2025 poz. 934), `mon_dane` (military airfields, landing sites and Territorial Defence units, api.dane.gov.pl),
`pl_bdoo_kupw` (training grounds, BDOO layer `OT_KUPW_A`) and `pl_mon_weterani` (veterans per powiat, MON, 30 September 2026).
About 150 kB. There are no troop numbers and no spending figures: `troops` is `null` on every installation, and `states` and
`national` are `null`.

```jsonc
{
  "version": 1,
  "vintage": {"garrisons": "…", "airfields": "…", "ranges": "…", "wot": "…", "veterans": "…"},
  "sources": ["pl_mon_garrisons", "mon_dane", "pl_bdoo_kupw", "pl_mon_weterani"],
  "rule": "…", "rule_pl": "…",                    // the Encampment rule, quotable as is
  "rules": {"garrisons": "…", "airfields": "…", "ranges": "…", "wot": "…", "veterans": "…", "names": "…", "encampment": "…"},
  "rules_pl": {"garrisons": "…"},                 // same keys
  "caveats": "…", "caveats_pl": "…",              // show where installation or veteran numbers appear
  "kinds": [{"id": "garrison", "name": "Garrison", "name_pl": "Garnizon"}, {"id": "airfield"}, {"id": "landing_site"},
            {"id": "range"}, {"id": "wot_unit"}],
  "components": [{"id": "land", "name": "Land Forces", "name_pl": "Wojska Lądowe"}, {"id": "air"}, {"id": "navy"},
                 {"id": "special"}, {"id": "wot"}, {"id": "other"}],   // only `wot` is used today; every other installation has component null
  "installations": [{"id": "garrison-bartoszyce", "kind": "garrison|airfield|landing_site|wot_unit|range", "name": "Bartoszyce" | null,
                     "component": null | "wot", "unit_type": null | "brigade" | "battalion",   // unit_type: wot_unit only
                     "area_km2": null,             // range only
                     "cells": null,                // range only: the hexes whose centre the polygon covers (never empty)
                     "troops": null,               // always null
                     "name_assigned": false,       // range only: true when the name was set by position
                     "name_note": null, "name_note_pl": null,   // when name_assigned: how the name was chosen and what to confirm
                     "source": "pl_mon_garrisons|mon_dane|pl_bdoo_kupw",
                     "place": "Bartoszyce",        // the town or gmina the point stands on; absent on ranges
                     "place_kind": "town|gmina",   // absent on ranges
                     "place_approx": false,        // true: a hospital helipad, ship or village placed at the town it belongs to; absent on ranges
                     "x": 512.2, "y": 143.9, "cell": 1845, "county": "2801011", "city": "2801", "state": "WN"}],   // `city`: the powiat of the point (a range: of its centre hex)
  "cities": {"1465": {"veterans": 2221 | null, "veterans_per_1000": 1.19 | null, "tier": null | "garrison" | "fortress",
                      "installations": ["garrison-warszawa", …], "installation_count": 3}},
  "encampments": [{"city": "2819", "tier": "fortress|garrison", "veterans": 204, "veterans_per_1000": 10.13,
                   "site": "garrison-wegorzewo", "site_source": "mon_garrison|mon_airfield|bdoo_range", "installation_count": 1}],
  "veterans": {"year": 2026, "level": "powiat", "total": 40558, "unit_label": "veterans per 1,000 residents", "unit_label_pl": "…"},
  "states": null, "national": null
}
```

* **Counts.** 240 installations: 108 `garrison`, 18 `airfield`, 17 `landing_site`, 85 `wot_unit` (one per Territorial Defence
  brigade command and battalion in the MON list; commands, schools and training centres are left out; the 203rd Border Defence
  Battalion is listed under two brigades and both rows are kept) and 12 `range` (every BDOO polygon of at least 10 km²). Sorted
  by kind in the order garrison, airfield, landing_site, wot_unit, range, then by area (largest first), name and id.
* **Positions.** The sources give no coordinates for garrisons, airfields and WOT units. Each stands at the town named in its row
  (`place_kind: "town"`, the PRNG point) or at the gmina centre (`"gmina"`); `place_approx` marks rows moved to the town they
  belong to. Positions are those of towns, not of barracks. A range stands at the centre of its polygon, in the hex at its centre
  when it covers no hex centre. Areas are planar km² in EPSG:2180.
* **Range names** are assigned by position: a polygon takes the name of the nearest of five reference places (Drawsko, Nowa Dęba,
  Orzysz, Żagań, Świętoszów) when its centre lies within 30 km; each such range has `name_assigned: true` and a `name_note`
  with the rule and what to confirm. Other ranges have `name: null`. The UI marks assigned names.
* **`cities`**: every powiat (`tier: "city"` id, 4 digits) with at least one installation or a veterans count: 380 of 380. The garrison,
  airfield and landing site count in the powiat of their `city`; a range counts in every powiat whose hexes it covers. WOT
  units are not listed in `cities[].installations`. `veterans` = veterans and wounded veterans registered in the powiat (MON;
  `null` when MON publishes none, never 0); `veterans_per_1000` per 1,000 residents of the powiat, two decimals; `installations`
  up to 8 ids ordered garrison, airfield, range, landing_site, then by area; `installation_count` the full number. `tier` is
  `null` for a powiat without an Encampment.
* **Encampments** (`encampments[]`, sorted by `veterans_per_1000` descending, then `city`; 50 entries, 10 `fortress` and 40
  `garrison`): a powiat has an Encampment when (a) it holds a garrison, an airfield or a range of at least 10 km² (a landing
  site or a WOT unit alone does not qualify) **and** (b) MON counts at least 2 veterans per 1,000 residents, or at least 300
  veterans and at least 0.8 per 1,000. `fortress` from 5 per 1,000, else `garrison`. `site` is the id of the first garrison, else
  airfield, else range of the powiat; `site_source` says which (`mon_garrison`, `mon_airfield`, `bdoo_range`).
* `state` / `county` / `city` follow the shared map-layer rules. The legacy `cbsa` key was removed (web/js reads `city`).
* Veterans are status holders, not serving soldiers. `counties.json veterans` carries the same per-1,000 value per gmina
  (powiat data).

### wonders.json (eager)

Built by `pipeline/build/wonders.py` from `pl_parki` (GDOŚ park boundaries; GUS "Ochrona środowiska 2025" visitors), `idub`
(research-university list of 5 November 2026 with Horizon Europe funds from CORDIS and RAD-on addresses), `unesco` (whc001),
`nid` (Pomniki Historii register) and `pot_frekwencja` (POT "Frekwencja w atrakcjach turystycznych 2024", PDF). About 60 kB.
Each category is admitted by a rule written out in `rules[].text`.

```jsonc
{
  "version": 1,
  "vintage": {"parks": "…", "boundaries": "…", "universities": "…", "unesco": "…", "nid": "…", "visits": "…"},
  "sources": ["pl_parki", "idub", "unesco", "nid", "pot_frekwencja"],
  "categories": [{"id": "national_park", "name": "National park", "name_pl": "Park narodowy",
                  "description": "…", "description_pl": "…", "wonder": true},
                 {"id": "research_university"}, {"id": "unesco"}, {"id": "technical_monument"}, {"id": "monument_1994"},
                 {"id": "memorial", "name": "Memorial site", "name_pl": "Miejsce pamięci", "wonder": false}],   // 6, in this order
  "rules": [{"id": "national_park", "category": "national_park", "year": 2024, "count": 15, "source_id": "pl_parki",
             "text": "…", "text_pl": "…"}],            // one rule per category, same order
  "counts": {"wonders": 60, "memorials": 1, "markers": 52},
  "wonders": [{"id": "unesco-29", "name": "Kraków", "short": "Kraków", "category": "unesco", "rule": "unesco",
               "source_id": "unesco", "rank": 1,       // rank: 1-based within the category, null for the memorial
               "metrics": {…},                         // by category, below; unknown values are null, never 0
               "x": 459.5, "y": 611.6, "cell": 7761,
               "cells": null,                          // parks only: the hexes whose centre lies inside the outline
               "outline": null,                        // parks only: [[[x, y], …], …] rings in map km, one decimal
               "county": "1261011", "city": "1261", "cbsa": "1261", "state": "MA",   // `cbsa`: legacy name of `city`
               "curated": true,                        // true for the one hand-set position (Wawel for the Kraków property)
               "note": "…" | null, "note_pl": "…" | null}],
  "markers": [{"cell": 7761, "x": 459.5, "y": 611.6, "ids": ["unesco-29"], "badges": ["unesco"]}]
}
```

| `category` = rule id | n | Admitted by (`source_id`) | `rank` |
|---|---|---|---|
| `national_park` | 15 | the 15 national parks with the most visitors in 2024 (`pl_parki`); a count given in whole thousands only is `visits_estimated: true` (GUS repeats some round estimates of the park directorates); the GDOŚ boundary without its buffer zone (otulina), simplified to about 200 m, gives `outline` and `cells` (protected land) | by visits, 1 = most |
| `research_university` | 10 | the 10 universities of the second research-university (IDUB) edition, list of 5 November 2026, status for 2027 to 2032 (`idub`); position from the RAD-on head-office address through the GUGiK geocoder (`note` says so when a neighbouring house number was used) | by Horizon Europe net EC contribution, 1 = most (`metrics.project_funds`, `currency: "EUR"`, the one amount not in PLN) |
| `unesco` | 17 | every UNESCO property with Poland among its states except Auschwitz-Birkenau (`unesco`); the point stands on the property's most visited object when POT lists one (Kraków: Wawel with its branches, 3.18 million; Warszawa: the Royal Castle), else on a registered component, chosen for serial properties as the component inside Poland with the lowest sum of distances to the others | by the visitors of the face object, no figure last, then by whc id |
| `technical_monument` | 10 | every Pomnik Historii of the class "zabytek techniki" (`nid`) except those within 2.5 km of a UNESCO component (Wieliczka, Bochnia, Tarnowskie Góry); parts of one monument are one entry at their mean point | by date of entry, then name |
| `monument_1994` | 8 | Pomniki Historii of the first list of 8 September 1994 (`nid`), except those within 2.5 km of a UNESCO component or listed by hand as part of one (Warsaw's historic town with the Royal Route) | alphabetical by name |
| `memorial` | 1 | Auschwitz-Birkenau (UNESCO 31) (`unesco`) | `null` |

* **UNESCO licence.** Entries of category `unesco` carry `license` (`"CC BY-SA 4.0"`) and `attribution` (+ `attribution_pl`), because the whc001 data are CC BY-SA 4.0 and these fields are shared under the same licence. Other categories do not have them.

* **Memorial.** Auschwitz-Birkenau has `category: "memorial"`, `rule: "memorial"`, `rank: null`, `metrics: {whc_id: 31, visits,
  visits_year: 2024}`. It is **not a wonder**: `counts.wonders` (60) excludes it, `counts.memorials` is 1, and it is in no rank
  or total. Every text that names it says "miejsce pamięci" (`_pl`) or "memorial site" (base). `wonders[]` has 61 entries: 60
  wonders and the memorial last.
* **`metrics`** by category. Parks: `{visits, year: 2024, visits_estimated, area_km2}`. Universities: `{project_funds, currency, year,
  students}` (`year` 2026; `students` is `null` today). UNESCO: `{whc_id, inscribed, visits, visits_year, face_object,
  face_basis}` (`face_basis` is `"pot"` or `"register"`; `visits` and `face_object` are `null` when POT lists none). Technical
  and 1994 monuments: `{nid_id, entered, ehl_year}` (`entered` is `YYYY-MM-DD`; `ehl_year` is the year of the European Heritage
  Label, 2014 for the Gdańsk Shipyard, else `null`). Memorial: see above.
* **Markers: one per hex, with all badges.** `markers[]` lists every hex that holds at least one entry, once: `cell`, `x`, `y` (of
  the first entry), `ids` (all entry ids in the hex, in category order national_park, research_university, unesco,
  technical_monument, monument_1994, memorial, rank order inside a category) and `badges` (the distinct `category` ids of
  those entries, same order). Entries that share a hex (the Gdańsk Shipyard and Gdańsk Main Town; a UNESCO site inside a park)
  give one marker with several badges. 61 entries make 52 markers. A park's `cells` are protected land, drawn as hatching; the
  marker stands on the park's own `cell`.
* `rules[].text` states each rule in full, including the weak point that Wawel is admitted by attendance from one PDF; `count`
  is the number of entries of the rule and `year` the year of its figures.
* `state` / `county` / `city` follow the shared map-layer rules; `cbsa` is the legacy name of `city` and holds the same value.

### disasters.json (lazy)

Two blocks, built by `pipeline/build/disasters.py` from `pl_psp` (KG PSP interventions, SWD PSP statistics tables 27 and 11)
and `imgw_warnings` (IMGW hydrological warnings archive, monthly ZIP files from `danepubliczne.imgw.pl`). About 270 kB.

```jsonc
{
  "version": 1, "sources": ["pl_psp", "imgw_warnings"],
  "vintage": {"psp": "KG PSP SWD statistics, table 27, 2024 and 2025", "imgw": "IMGW hydrological warnings archive, 2024 and 2025, monthly ZIP files"},
  "psp": {
    "years": [2024, 2025], "unit": "interventions", "unit_label": "fire-service interventions", "unit_label_pl": "interwencje PSP",
    "rule": "...", "rule_pl": "...",      // what counts, the weather set, the level, that these are callouts and not damage
    "types": [{"id": "wind", "name": "Strong winds", "name_pl": "Silne wiatry", "psp_label": "Silne wiatry", "weather": true},
              {"id": "fire", "weather": false}],   // 14 categories as published; `psp_label` is the PSP table's own name
    "counties": {"columns": ["geoid", "year", "total", "wind", "rain", "…", "medical", "weather"],
                 "rows": [["0201011", 2024, 256, 23, 22, "…", 37, 123]]},   // one row per gmina and year: 2 × 2 479 rows
    "national": {"2024": {"gminas": 2479, "total": 283737, "by_type": {"wind": 82286, "…": 0}}, "2025": {}}
  },
  "imgw": {
    "years": [2024, 2025], "level": 3, "unit": "warnings",
    "unit_label": "degree-3 warnings issued", "unit_label_pl": "ostrzeżenia hydrologiczne 3. stopnia",
    "rule": "...", "rule_pl": "...",
    "types": [{"id": "alarm_rise", "name": "River rise above alarm levels", "name_pl": "…", "imgw_label": "wezbranie z przekroczeniem stanów alarmowych"}],
    "states": {"14": {"2024": {"total": 38, "by_type": {"alarm_rise": 38}}, "2025": {"total": 2, "by_type": {"alarm_rise": 2}}}}
  }
}
```

* **PSP.** `counties.columns` is `geoid` (7-digit TERYT gmina, world.json `counties`), `year`, `total`, one column per
  `types[].id` in `types` order, then `weather`. Rows are in world.json `counties` order, years in order within a gmina. `types[].weather`
  marks the four weather categories (`wind`, `rain`, `snow`, `water`); `weather` is their sum, `null` when any of them is null.
  A gmina missing from a year's PSP file is `null` in every count of that year, never 0. `national.<year>` sums the gminas that
  report the year; `gminas` says how many. The `disasters` lens and the counties.json column use the 2024 + 2025 `weather` total per
  1 000 residents, so they always agree with this file. These are callouts, not damage.
* **IMGW.** Degree-3 (highest of three) hydrological warnings per voivodeship and year, 2024 and 2025. `states` is keyed by the
  **voivodeship fips** (the 2-digit TERYT code, `"02"` to `"32"`), 16 keys. A warning is counted per new warning bulletin in the
  year of issue (change and cancellation bulletins are not counted) and once for each voivodeship its area names; `0` means the
  monthly archive is complete and holds none. The only type is `alarm_rise`. A voivodeship-year with no archive would be `null`.

### accuracy.json (lazy)

The Almanac's "Accuracy report", built by `pipeline/build/accuracy.py` (runs last; reads the web files it checks and the cached
interims). About 100 kB. Every verdict comes from the functions `pipeline check` uses (`pipeline/check.py`: `accuracy_report`,
`accuracy_tests`, `named_places`), so the report and the check cannot disagree. `tests/test_accuracy.py` builds both from one
fixture and fails when they do.

```jsonc
{
  "version": 1, "generated_from": "pipeline check",
  "issues_url": "https://github.com/Bochyn/Hexa-Poland/issues",     // where readers report errors
  "tests": [{
    "id": "complete_units",                       // stable id, snake_case
    "name": "Complete units", "name_pl": "...",
    "description": "...", "description_pl": "...", // what is compared with what, and the source
    "threshold": "16 / 380 / 2 479", "threshold_pl": "...",   // the pass rule in words
    "result": "pass_with_exceptions",             // "pass" | "pass_with_exceptions" | "warn" | "fail"
    "checked": 2479,                              // how many items were tested; null when the source is not cached
    "exceptions": [{"item": "Gmina name or id", "reason": "...", "reason_pl": "..."}],   // may carry "value" (number)
    "values": {}                                  // test-specific numbers and lists, see below
  }]
}
```

* **`result`.** `pass`: every item meets the threshold. `pass_with_exceptions`: every item meets it except the listed
  `exceptions`, which the check knows and pins (a new exception, or a vanished one, turns the result to `fail` or `warn`).
  `warn`: a soft rule is missed. `fail`: a hard rule is missed. A test whose source is not cached has `result: "warn"`,
  `checked: null` and `values.skipped` (a source id); `pipeline check` prints a NOTE for it.
* **Tests** (ids, in order): `complete_units` (`values`: `voivodeships`, `powiats`, `gminas`; exceptions = gminas with no hex
  of their own, reason: smaller than a hex, or every hex centre inside is held by a neighbour), `town_positions` (1 026 towns,
  `values.max_km`, `values.threshold_km` 8.7, `values.in_own_powiat`), `banner_powiat` (exceptions = banners in a hex of
  another powiat: the border hex belongs to the gmina holding its centre; `values.other_voivodeship`),
  `control_sums` (`values.sums[]`: `{name, name_pl, ours, expected, source, tolerance}`; a row with a non-zero difference inside
  its tolerance is an exception, with the rounding sentence), `forest_share` (per voivodeship against GUS, BDL 194828;
  `values.voivodeships[]`: `{abbr, ours_pct, gus_pct, diff_pp}`, `values.country`, `values.tolerance_pp` 3, `values.definition_note`
  with `_pl`: CORINE sees land cover, GUS counts forest land from the land register), `named_places` (`values.places[]`:
  `{id, name, name_pl, ok, detail}`; `detail` is a technical `key=value` string, not translated; a failing place that is a
  known gap is an exception), `withheld_production` (powiats with `production_lower_bound`, listed as exceptions with the
  withheld sections), `estimated_gdp` (`values.estimated`, `values.exact`, `values.rule`, `values.rule_pl` copied from
  `nation.rules.gdp`), `independent_review` (a **static** summary of the fresh reviewer's pass of 2026-11-28: `values.date`,
  `values.checked` 320, `ok`, `wrong`, `wrong_fixed`, `unverifiable`, `unverifiable_fixed`, `unverifiable_remaining`
  `{corine_shares, trade_lengths}`, `recomputation_differences` 0 and `seats` `{checked, mismatches, ring_powiats_differ_by_rule}`;
  not recomputed by the check).
* Null is "no data"; a count is never 0 for "unknown".

### finance.json (eager)

Built by `pipeline/build/finance.py` from `pl_mf_jst` (Ministry of Finance budget reports of local governments for 2025: Rb-27S
incomes, Rb-28S expenditures, Rb-Z debt), `pl_mf_klasyfikacja` (division names), `pl_mf_cit` (CIT taxpayers above EUR 50 million),
`pl_mf_wl` (their seats from the VAT white list), `pl_sp_spolki` (State Treasury shareholding) and the population of `cities.json`. About 250 kB. Shown when a powiat is clicked.

```jsonc
{
  "version": 1, "vintage": "MF Sprawozdania budżetowe JST, roczne za 2025 …", "year": 2025, "sources": ["pl_mf_jst", "pl_mf_klasyfikacja", "pl_mf_cit", "pl_mf_wl", "pl_sp_spolki"],
  "rules": [{"id": "netting", "text": "…", "text_pl": "…", "source_id": "pl_mf_jst" | null}],   // ids: source, netting, capital, tax_shares, debt, divisions, per_capita, ranks, units, then cit_source, cit_seat, cit_scope, cit_groups, cit_persons, cit_state, cit_meaning, cit_progress
  // source_id (added 28.11): the sources.json id the rule describes, so the interface links it to the publisher's homepage; null for the project's own method (ranks)
  "national": {"income": n, "spending": n, "income_gross": n, "spending_gross": n, "capital_spending": n, "capital_share": 0.188,
               "debt": n, "pit_share": n, "cit_share": n, "transfers_in": n, "transfers_out": n,
               "population": n, "n_powiaty": 380, "n_gminas": 2413,
               "per_capita": {"income": n, "spending": n, "debt": n, "pit_share": n, "cit_share": n}},
  "divisions": {"801": {"name": "Education", "name_pl": "Oświata i wychowanie"}},   // names of the budget divisions: the Polish text is
                            // the official name from the classification regulation, the English one is the project's translation
                            // (a rule says so). Only codes the regulation names; a code without a name is shown as the code.
  "cit": {                  // texts and progress of the company list of every powiat
    "caption": "…", "caption_pl": "…",   // heading of the list: companies seated in the powiat, by CIT due to the state budget, nationwide
    "empty": "…", "empty_pl": "…",       // shown when a powiat's `cit` is null
    "zero": "…", "zero_pl": "…",         // shown when `cit.companies` is empty: taxpayers seated here had zero tax due
    "state_label": "…", "state_label_pl": "…",   // label of the `state` mark
    "progress": {"batches_total": n, "batches_done": n, "nips_total": n, "nips_placed": n, "nips_pending": n,
                 "max_pending_tax": n | null, "complete": true|false}   // the white-list lookup is resumable; complete once every batch is done
  },
  "cities": {"1465": {                              // every powiat (`tier: "city"` id, 4 digits): 380 of 380
    "population": n | null, "city": true,           // city: a city with powiat rights (66), one budget for gmina and powiat
    "total": {                                      // the powiat budget plus the budgets of its gminas
      "income": n, "spending": n,                   // net of the transfers between local governments (see `netting`)
      "income_gross": n, "spending_gross": n,       // before netting
      "capital_share": 0..1 | null, "debt": n | null, "pit_share": n | null, "cit_share": n | null,
      "per_capita": {"income": n, "spending": n, "debt": n, "pit_share": n, "cit_share": n},   // whole PLN per resident, null without population
      "rank": {"income": 1..380, "spending": …, "debt": …, "pit_share": …, "cit_share": …, "capital_share": …}   // 1 = highest per resident, ranked on the unrounded value (capital_share: highest share)
    },
    "county": {"income": n, "spending": n, "debt": n} | null,   // the starostwo alone, gross; null for a city with powiat rights
    "divisions": [{"code": "801", "amount": n, "share": 0..1}], // the 3 biggest budget divisions by spending of `total`; share of spending_gross, 4 decimals
    "cit": {"companies": [{"nip": "7740001454", "name": "…", "tax_due": n, "state": true}],   // up to 3, tax_due descending
            "complete": true} | null                              // null: no taxpayer seated in the powiat is placed (UI shows `cit.empty`)
  }}
}
```

* **Amounts** are whole PLN, rounded half to even (sums are made in grosze, rounded once), so the sum over powiats differs from a national total by
  under half a złoty per powiat. A figure with no rows is `null`, never 0; a missing transfer row counts as no transfer.
* **Net and gross.** Transfers between local governments (paragraphs 2310, 2320, 6610, 6620) are income for the receiver and
  spending for the payer, so powiat + gminas would count them twice. `income` = `income_gross` minus transfers received,
  `spending` = `spending_gross` minus transfers paid. Nationally 1.76 bn zł received and 1.67 bn zł paid, 0.41% of income; the
  rule text computes the figures. `capital_share` and `divisions[].share` use the gross spending (capital transfers cannot be
  separated).
* **Company list (`cities[id].cit`).** Up to 3 taxpayers with a registered seat in the powiat and the largest CIT due (`tax_due`,
  whole PLN, tax year 2025) among those with positive tax; the amount is the company's national tax to the state budget, never money
  of the powiat. `name` is exactly as the Ministry publishes it. `state` is true when the NIP is in the State Treasury shareholding
  list (direct holding only). Not listed: tax capital groups (no representing company with an address), partnerships carrying a
  natural person's name (`person_name` in `pl_mf_cit`), taxpayers whose seat is foreign or cannot be placed. A NIP published twice
  (two short tax years) is one company with the summed tax. `companies` empty: taxpayers seated here had zero tax due.
  `complete` is true when no taxpayer still to be placed could enter the list: the list has 3 companies and the third one has at
  least the tax of the biggest taxpayer not yet placed (the lookup runs in descending tax order), or the lookup is finished.
  A powiat with `complete: false` may still gain companies after the lookup resumes.
  Seats are placed by `pl_mf_wl` with methods `name` (post town), `geocoder` (address point with the postal code) and `geocoder_place`
  (no address point; the place name alone, accepted only when every place of that name lies in one gmina). Reasons for no placement
  include `seat outside Poland`. `pipeline check` compares each listed `tax_due` with the sum over the file's rows for that NIP and
  checks that placed + unplaced + not found + invalid + pending + person-name + group tax equals the file's positive tax.
* **Per resident** uses `population` from `cities.json` (GUS, 30 June 2026), the number the site shows for the powiat.
* **Ranks** are unique 1..380 per field by per-resident value (ties by powiat code); a `null` value has a `null` rank.
* `national.income_gross` and `spending_gross` equal the Ministry's totals for gminas, cities with powiat rights and powiats
  (voivodeships and associations excluded); `pipeline check` compares the sum over powiats.

### logos.json (eager)

Built by `pipeline/build/logos.py` from `pl_cit_logos` and the company lists of `finance.json` (`cities[id].cit.companies[]`). Small (about
100 kB); the images are separate files in `web/data/logos/`, one per company, loaded by the powiat panel only when a company is shown.
Logos are the one place where the site shows an image that is not drawn in code: the real logo of a company that has a published CIT figure.

```jsonc
{
  "version": 3,
  "max_bytes": 49152, "max_px": 168, "max_h": 84,   // limits every file obeys: size on disk, and the box in pixels (3x the 56 x 28 px frame of the panel)
  "rules": [{"id": "sources", "text": "…", "text_pl": "…"}],   // ids: sources, matching, sanitising, institution, empty, generic, limits, background, choice, site, manual, skips, counts
  "reasons": {"robots": {"text": "robots.txt disallows or is unavailable", "text_pl": "…"}},   // every code used in `missing`, in both languages
  "notice": {"text": "…", "text_pl": "Logotypy są znakami towarowymi ich właścicieli, nie są objęte licencją MIT tego projektu i są usuwane na prośbę właściciela."},
  "logos": {"7740001454": {                 // key: NIP, as in finance.json
    "file": "logos/7740001454.png",         // relative to web/data/; always a PNG with an alpha channel, at most max_px wide and max_h high
    "origin": "commons" | "website",
    "source_url": "https://upload.wikimedia.org/…",   // the file as downloaded
    "page_url": "https://commons.wikimedia.org/wiki/File:…" | "https://example.pl/",   // the file description page, or the company page that names the logo
    "license": "CC0" | null,                // Commons LicenseShortName; null for origin "website" (the owner's trademark)
    "author": "…" | null,                   // Commons Artist, text only; null for origin "website"
    "doubt": "name",                        // optional, only for origin "website": the image names a brand that is not the company's (a licensed or sold brand) and the page has no logo that names the company; a manual list may decide
    "chosen": "manual",                     // optional: the logo was named by the manual list (pipeline/sources/pl_cit_logos_manual.json), not found by the walk
    "relation": "own" | "group"             // with `chosen`: the mark is the company's own, or that of the group it belongs to
  }},
  "missing": {"6120004446": {"code": "robots", "reason": "website: robots.txt disallows"}}   // every listed company with no logo: a code from `reasons`, and a technical detail in English for maintainers
}
```

* **Reader text in two languages** for a missing logo is `reasons[code]` (`text`, `text_pl`); `missing[].reason` is only the English
  technical detail (a file size, an HTTP code) and has no Polish twin (except `reason_pl` of a manual rejection), so the site never shows it.
* **Every company of every `cit.companies[]` in `finance.json` is in `logos` or in `missing`**, never in both. A company the source has not
  looked at yet (the lists grow while the seat lookup resumes) is in `missing` with the code `not_fetched`.
* **Sources, in this order.** (a) Wikidata and Wikimedia Commons: the company is matched to a Wikidata item by identifier only, never by
  name: the Polish taxpayer number (P13728) or the KRS number (P12228, taken from the VAT white list); the logo is P154 (a statement
  that has ended, or is deprecated, is ignored), the licence and author come from the Commons file description. (b) A company with no
  Commons logo: its website (Wikidata P856, else the address in the KRS register), read only when `robots.txt` allows it, and only a logo
  the page itself names, in this order: the logo of the header (`header-img`: an `<img>` in the header that says logo or is the link to the
  home page; `header-css`: the background image an inline style gives to the header's logo; `jsonld-logo`: the `logo` of the page's JSON-LD),
  other `<img>` that say logo outside the footer, and, only when the page shows none of the first three, `apple-touch-icon` and a large or SVG
  `<link rel=icon>` (a favicon, a touch icon or a WordPress `cropped-…` site icon never replaces a header logo), then an `og:image` whose file name
  says logo. An image whose address or surrounding classes hold `addons`, `plugins`, `cookie…`, `consent…`, `gdpr`, `rodo`, `cmp`, `onetrust` or
  `cookiebot` (a plugin, an add-on, a consent banner) is never a candidate. A word such as `client` or `partner` excludes an image only when it
  starts a word of its text (`NavbarClient` does not). When the first image names the brand the site is named after (the first label of its
  registered domain) and that brand is not part of the company's name, another logo whose name holds a word of the company's name goes
  first; if there is none the image is kept with `doubt: "name"`. Up to two more logos of the page are kept in the interim as alternates: a
  logo that is near-white is replaced by the first alternate that is not. A logo from a website is kept only when the site is the company's
  own (`site_match` in the interim): the first label of its address or a word of the logo's file name holds a word of the company's name
  (`name`), else the company's NIP (10 digits, with or without dashes, spaces or dots) or KRS number (10 digits, or without leading zeros after
  the word KRS) is on the home page or on at most two pages of the same site it links as contact, privacy policy or about (`nip`, `krs`);
  else the code is `site_unverified`. A site that answers with a bot challenge, an access refusal (HTTP 403, 429, 503), or no readable logo gives no
  logo. Such a refusal from a company website is remembered in the download status and not asked again on the next run (other 5xx answers
  and network errors are retried; the download client itself may retry a 5xx up to 3 times within one run). Only `https` addresses of DNS
  host names on port 443 are fetched: an IP literal, `localhost`, another port or credentials in an address (of a website or of a logo image
  the page names) are never requested.
* **SVG is sanitised**: no `<script>`, `<foreignObject>`, animation, `on*` attribute, link that is not a `#fragment` (or a
  `data:image/png|jpeg|gif|webp` image), metadata of editors, `@font-face` block, entity or DOCTYPE with an internal subset (such a
  file is refused; the stock `<!DOCTYPE svg PUBLIC "…" "…">` is just removed) and nesting deeper than 64 elements (refused). Any CSS (a `<style>` element, a `style`
  attribute, or a presentation attribute such as `fill` or `filter`) that contains a backslash (a CSS escape), `image-set`, `@import`, `@namespace`, `//`,
  `javascript:`, `vbscript:`, `expression(`, or a `url(` that is not `url(#id)` is removed whole (the attribute is dropped, the
  `<style>` text emptied). The drawing keeps its `viewBox` (negative origins and exponents included; made from width and height only when missing or invalid).
  The sanitised SVG is then drawn by Chrome into a PNG (see **PNG only**); it is drawn by Chrome before and after: when the ink differs by more than 5 % or the ink box by more than 4 px (of 128), the logo is
  dropped as `svg_loss`. A raster is
  scaled down by Chrome to fit the box and saved as PNG; one under 48 px on the long side is refused. A file over `max_bytes` after processing is dropped (`missing`: `over the size limit`). A file that renders blank is dropped, and so is a logo whose ink is
  almost only white on a transparent background (it would vanish on a light background; each pixel counts by its opacity, so faint
  edges and shadows weigh little) and an image with so many colours (300 at 4 bits
  per channel in the 128 px render; 150 for a JPEG) that it is a photograph.
  A website image that is byte-identical for sites of different companies is a generic icon and is dropped.
* **PNG only.** No SVG is written: the sanitised SVG is drawn by headless Chrome on a transparent page, contained and enlarged or reduced to the
  largest size with its aspect ratio that fits `max_px` x `max_h` (168 x 84); a raster is reduced the same way (never enlarged). Every `file` ends in `.png`, is an
  8-bit RGBA PNG at most `max_px` wide and `max_h` high, and the builder removes every other file from `web/data/logos/`.
* **Background** (rule `background`). After drawing, a white background is made transparent: when all four corners are near-white (each channel at least 235) and
  opaque (alpha at least 250), the near-white pixels connected to the border are removed. Their opacity grows with the distance from white and their colour is that of the ink
  next to them, so an antialiased edge leaves no white fringe. White inside the mark that does not touch the background stays. A coloured or dark background (blue, red, black)
  is part of the mark and stays untouched. A logo whose drawing is as light as the background (more than 50 % of the pixels with a darkest channel under 250 are lost) is refused
  as `bg_loss`; the checks of `empty`, `near_white`, `photo` and `generic_letter` run on the render before and on the result after the removal.
* **Rejection rules** (each is a rule text in both languages and a `missing` code; the page that names the logo is read by
  `pick_logos`, the file by `process_file`):
  * `institution`: an image whose file name (also the `url=` of an image proxy such as `/_next/image?url=…`), alt text, class, id or
    surrounding link holds a word of an institution or a funding banner (`nfosigw`, `fundusze`, `ue`, `unia`, `dofinans…`, `feng`, `kpo`,
    `poir`, `efrr`, `parp`, `ncbr`, `bgk`, `rzeczpospolita`, …; a word of the company's own name is exempt) is not taken. Among the
    rest an image whose file name or alt holds a word of the company's name comes first. The check runs again in the build on the
    recorded address.
  * `empty`: the 128 px render is blank, or fewer than 1 % of its pixels carry a mark (not transparent, not near-white), or the whole image
    is one flat colour.
  * `generic_letter` (a favicon that is one connected shape in one colour that fills under 60 % of its bounding box, whose file name
    does not name the company), `generic_cms` (an address of a CMS or hosting default icon), `generic_tiny` (a website bitmap under
    64 px), `generic_shared` (the same file, by sha256 of the download or of the result, on the sites of companies of different
    registered domains; all of them lose it).
  * `too_big`: over `max_bytes` after processing. Other codes: `bg_loss` (see **Background**), `near_white`, `svg_loss`, `site_unverified`, `photo`, `bad_svg`, `bad_image` (also a file that could not be processed), `too_small`, `render_failed` (Chrome gave no picture for this
    file; when more than half of the previously accepted logos fail so, the build stops and keeps the old files), and for no
    file at all `no_source`, `robots`, `bot_protection`, `no_logo_named`, `unreachable`, `not_fetched`.
* **Manual list** (`pipeline/sources/pl_cit_logos_manual.json`, plain data, rule text `manual`): `choices[]` `{nip, wikidata: "Q…" | site: "https://…", relation: "own" | "group", why}`
  and `rejections[]` `{nip, code, reason, reason_pl}` (`code` is a key of `reasons`). The logo is the mark the company itself uses in the header of its own
  website (a site that shows its NIP or KRS); when the company has no own site or its robots.txt keeps us out, the logo of its group from Commons through a
  Wikidata item (P154); a product-brand logo never qualifies. A manual entry bypasses nothing: robots.txt, bot protection, the sanitiser and the build's
  checks apply, and files come only from Commons (Wikidata choices) or the company's own site. A `site` choice needs the company's NIP (also 123-456-78-90)
  or KRS (with or without leading zeros) on the home page or on at most two linked subpages, else `site_unverified`. A `wikidata` choice needs, from the item's
  JSON (`Special:EntityData`), a label, the country Poland (Q36) for `own` (any country for `group`), and an official website (P856) whose registered domain is
  the one cited in `why`; an item without P856 needs a label sharing a word with the company's name (`own`) or naming the group in `why`. A choice that fails
  is listed in `missing` with the reason (and printed by the fetch); a rejection lands in `missing` with its code, and `reason_pl` is kept beside `reason` as an
  additive field `missing[].reason_pl`. A row for a NIP that is not listed in `finance.json` is ignored.
* **Pipeline check** (`pipeline/build/logos.py check()`): every file exists, is within `max_bytes`, and is a PNG (a `.svg` or any other type fails) with the PNG signature, an
  alpha channel (colour type 6), at most `max_px` pixels wide and `max_h` high; no file in `web/data/logos/`
  is unlisted; every listed company is covered.
* **Packaging.** `pipeline package` copies `web/` whole, so `data/logos/` is included. Pages load the files from the same host, which the
  packaged `img-src 'self'` allows.

### club_logos.json (lazy)

Built by `pipeline/build/club_logos.py` from `pl_club_logos` and the club rows of `places.json` (`clubs[powiat][].club`). The images are
separate files in `web/data/club_logos/`, one per club, named by the club's Wikidata id. Loaded on first use
(`app.loadData("club_logos")`) by the Places tab of the Powiat View and by the card of a venue; without the file the clubs show their
names only. It is the second place where the site shows an image that is not drawn in code: the logo of a club named in the Places tab.

```jsonc
{
  "version": 1,
  "max_bytes": 49152, "max_px": 108, "max_h": 108,   // limits every file obeys: size on disk, and the box in pixels (3x the 36 x 36 px frame of a club row)
  "rules": [{"id": "sources", "text": "…", "text_pl": "…"}],   // ids: sources, matching, choice, site, skips, manual, processing, counts
  "reasons": {"robots": {"text": "robots.txt disallows or is unavailable", "text_pl": "…"}},   // every code used in `missing`, in both languages
  "notice": {"text": "…", "text_pl": "…"},   // the same sentence as in logos.json: trademarks of their owners, not under the MIT licence, removed on request
  "logos": {"Q52942": {                     // key: the club's Wikidata id, as in places.json `clubs` and `places[].clubs[].qid`
    "file": "club_logos/Q52942.png",        // relative to web/data/; always a PNG with an alpha channel, at most max_px wide and max_h high
    "origin": "commons" | "website",
    "source_url": "https://upload.wikimedia.org/…",   // the file as downloaded
    "page_url": "https://commons.wikimedia.org/wiki/File:…" | "https://example.pl/",   // the file description page, or the club's home page that names the logo
    "license": "CC BY-SA 4.0" | null,       // Commons LicenseShortName; null for origin "website" (the club's trademark)
    "author": "…" | null,                   // Commons Artist, text only; null for origin "website"
    "chosen": "manual",                     // optional: the file was named by the manual list (pipeline/sources/pl_club_logos_manual.json)
    "relation": "own"                       // with `chosen`
  }},
  "missing": {"Q93585": {"code": "no_logo_named", "reason": "website: the home page names no logo"}}   // every listed club with no logo: a code from `reasons`, and a technical detail in English for maintainers
}
```

* **Every club of `places.json` `clubs` is in `logos` or in `missing`**, never in both.
* **Sources, in this order** (rule `sources`): (a) Wikimedia Commons, through the logo statement (P154, not deprecated, no end date) of
  the club's Wikidata item, with the licence and author of the file; (b) the club's own website, the item's official website (P856, not
  deprecated, no end date, at most two tried), read only when its robots.txt allows it. A club is its Wikidata item: nothing is matched
  by name (rule `matching`). The pages of the leagues are not read for logos.
* **The site must be the club's own** (rule `site`): the address of the site or the file name of the logo holds a word of the club's
  name, or the title of the home page holds every word of that name (words of three letters or more). Otherwise the club is `missing`
  with `site_unverified`. This drops an address that Wikidata still lists and that now belongs to someone else.
* **Which image** (rule `choice`): `pick_logos` of `pl_cit_logos`, unchanged (the header logo first, the site icon only when the page
  shows no logo of its own, never an image of a plugin or of an institution). A club's home page also shows logos of sponsors, leagues
  and opponents, so every accepted file is reviewed on a contact sheet after the download.
* **Manual list** (`pipeline/sources/pl_club_logos_manual.json`, plain data, rule `manual`): `choices[]` is `{qid, site, logo?, why}`
  (the club's own site and, optionally, the logo file to take from it) or `{qid, commons, why}` (a file of Wikimedia Commons by its
  name, for example the crest in the infobox of the club's article on Polish Wikipedia); `rejections[]` `{qid, code, reason, reason_pl}`
  refuses the logo of a club, with the code `not_club` when the file found shows a sponsor, a league, another club or an icon,
  `doubtful_licence` when the licence stated for a Commons file cannot be relied on (its author is a download or image-sharing
  site), and `unreadable` when the mark is a strip too wide for the square frame. A choice
  bypasses no rule: the site has to pass the `site` rule, a named file has to be one the cached home page of that site itself refers
  to, a Commons file needs its licence, and robots.txt, bot protection and the processing apply. A row for a club that `places.json`
  does not list is ignored.
* **Commons descriptions** are asked for one file at a time and cached under the file's name (`commons_info/`), so a change
  of the manual list never invalidates the cache of the other files and an offline rebuild keeps every description it had.
* **Processing** (rule `processing`): the steps of `logos.json` (`process_file`: the SVG sanitiser, the drawing by headless Chrome, the
  removal of a white background, the same refusals and reason codes), with the box `max_px` x `max_h`.
* **Reader text in two languages** for a missing logo is `reasons[code]`; `missing[].reason` is the English technical detail (with
  `reason_pl` only on a manual rejection) and the site never shows it.
* **Use in the site.** `web/js/ui/placeCard.js` `clubLogoSrc()` accepts only `club_logos/Q<digits>.png` and loads it from the same host.
  A row of the Places tab shows the logo in a 36 x 36 px frame before the club's name; the venue card shows it the same way and links it
  to `page_url`. When at least one club of a list has a logo every row of that list has the frame (an empty one for a club without a
  logo) and the `notice` is printed under the list, followed by one line of sources (`clubLogoCredits()`): each club's name
  linked to `page_url`, with "Wikimedia Commons", the `license` and the `author` for a Commons file (the attribution a licence
  such as CC BY-SA asks for) or "the club's site" for a website logo.
* **Pipeline check** (`pipeline/build/club_logos.py check()`): the checks of `logos.json` on the files (existence, size, RGBA PNG within
  the box, no unlisted file), and every club of `places.json` is covered.

### companies.json (lazy)

Largest corporate taxpayers of each PKD industry section with a registered seat in each powiat, by nationwide company revenue.
Built by `pipeline/build/companies.py` from `pl_mf_cit` (individual CIT taxpayers above EUR 50 million revenue, tax year 2025;
tax capital groups and natural-person partnerships left out), `pl_mf_wl` (registered seat mapped to a powiat and 10-digit KRS
number), `pl_krs_pkd` (predominant PKD activity from the National Court Register Open API `OdpisAktualny`, `rejestr=P`),
`pl_gus_podmioty` (REGON entities by employment size class from GUS BDL `P2315`, 2025), and `cities.json`. Loaded on first use
(`app.loadData("companies")`) by the Work section of the Powiat View.

```jsonc
{
  "version": 1,
  "year": 2025,                               // CIT tax year (pl_mf_cit)
  "sources": ["pl_mf_cit", "pl_mf_wl", "pl_krs_pkd", "pl_gus_podmioty"],   // sources.json ids
  "note": "…", "note_pl": "…",                // one honest caveat line (no head counts, seat != workplace, revenue threshold)
  "rules": [                                  // each rule in EN + PL, with optional sources.json id
    {"id": "scope", "source_id": "pl_mf_cit", "text": "…", "text_pl": "…"}
  ],                                          // ids: scope, seat, pkd, groups, revenue, size_classes
  "size_classes": {                           // optional: REGON entities by declared size class (GUS BDL P2315)
    "year": 2025,
    "source": "pl_gus_podmioty",
    "bands": [
      {"id": "0_9", "label": "0–9", "label_pl": "0–9"},
      {"id": "10_49", "label": "10–49", "label_pl": "10–49"},
      {"id": "50_249", "label": "50–249", "label_pl": "50–249"},
      {"id": "250_999", "label": "250–999", "label_pl": "250–999"},
      {"id": "1000_plus", "label": "1,000+", "label_pl": "1000+"}
    ],
    "rule": "…", "rule_pl": "…"
  },
  "counts": {
    "taxpayers": 4541,                        // unique non-person NIPs in pl_mf_cit (tax groups excluded)
    "placed": 4409,                           // taxpayers placed in a powiat by pl_mf_wl
    "classified": 4200,                       // placed taxpayers mapped to a PKD section A..S
    "unclassified": 209,                      // placed taxpayers without a KRS number, without a predominant PKD, or outside A..S
    "no_krs": 94,                             // breakdown of unclassified: no 10-digit KRS in pl_mf_wl
    "no_pkd": 115,                            // breakdown: KRS present, but 404 / empty extract / no predominant PKD in rejestr=P
    "outside_sections": 0,                    // breakdown: predominant PKD division outside A..S (e.g. T or U)
    "powiats_with_any": 350,                  // of 380 powiats with at least one classified company
    "powiats_with_manufacturing": 280         // of 380 powiats with at least one section C company
  },
  "cities": {
    "1465": {                                 // every 4-digit powiat id of cities.json (380 powiats)
      "sections": {                           // PKD sections A..S (same 19 letters as nation.json industries) with >= 1 company
        "C": {
          "n": 42,                            // total listed taxpayers of this section seated in the powiat
          "top": [                            // all n companies, sorted by revenue desc (null last), tax_due desc, nip asc
            {
              "nip": "7740001454",            // 10-digit NIP
              "name": "ORLEN SPÓŁKA AKCYJNA", // exact published taxpayer name (shortened in the browser with cleanCompanyName)
              "pkd": "19.20.Z",               // predominant PKD code as published by KRS
              "revenue": 250000000000,        // whole PLN (whole company, not powiat); null if missing, never 0
              "tax_due": 1234567890           // whole PLN; null if missing, 0 if taxpayer reported no tax due
            }
          ]
        }
      },
      "unclassified": 3,                      // placed taxpayers seated in this powiat with no PKD section A..S
      "sizes": {                              // optional (present when size_classes is present): REGON entity counts per band, or null
        "0_9": 583510, "10_49": 11925, "50_249": 2738, "250_999": 559, "1000_plus": 219
      }
    }
  }
}
```

* **Every 4-digit powiat of `cities.json` (380)** is a key of `cities`. Sections with zero listed companies are omitted from
  `sections`; a powiat with no classified companies has `"sections": {}`.
* **Duplicate NIPs** (two short tax years published for one NIP in `pl_mf_cit`) are summed once per NIP (the same rule as
  `finance.json`), keeping `null` when every row for that NIP is `null`. Amounts are whole PLN.
* **PKD division → section mapping.** The KRS JSON extract carries no field stating whether a code follows PKD 2007 or PKD 2025;
  during the 2025–2026 transition both editions appear in KRS. Because 2-digit divisions `01`–`96` cover the same economic
  domains in both editions (PKD 2025 split section J into J+K and shifted later section letters by one), the builder maps
  `kodDzial` directly to the 19 PKD 2007 sections `A`–`S` used by GUS employment statistics (`pl_gus_praca`, `nation.json`
  `industries`): `01–03→A`, `05–09→B`, `10–33→C`, `35→D`, `36–39→E`, `41–43→F`, `45–47→G`, `49–53→H`, `55–56→I`, `58–63→J`,
  `64–66→K`, `68→L`, `69–75→M`, `77–82→N`, `84→O`, `85→P`, `86–88→Q`, `90–93→R`, `94–96→S`. Divisions outside `01`–`96`
  (sections T/U) are counted in `unclassified`.
* **Rules and caveats** (`note`, `note_pl`, `rules[].text`, `rules[].text_pl`): head counts are not published by any register;
  companies are placed at their registered seat, not where employees work; only individual CIT taxpayers above EUR 50 million
  revenue are listed (tax capital groups are left out); revenue is the whole company's nationwide figure, not the powiat's.
* **Pipeline check** (`pipeline/build/companies.py check()`): validates shape, required `_pl` texts, all 380 powiat ids against
  `cities.json`, section keys in `A`–`S`, `top` length (exactly `n`), descending revenue ordering, non-null strings, and
  consistent counts.
* **The whole list, three at first.** `top` holds every listed company of the section (up to about 400 in a Warsaw
  section, about 4,100 in all). The Powiat View shows the first three of each section open and loads more on request; the
  `scope` rule says so in both languages.

### places.json (lazy)

One record per object that has a card: 22 transport objects, every resources.json item (477), every wonders.json entry (61) and every
military.json installation (240), 800 in all. Built by `pipeline/build/places.py` from the built map-layer files (`infrastructure.json`,
`resources.json`, `wonders.json`, `military.json`) and the interims of their sources for the exact points. MIT: it holds our own numbers,
our own template sentences and links (identifiers, titles, websites), no quotation. Loaded on first use (`app.loadData("places")`) by the
object card and by the powiat view's "Places" tab; about 2 MB with the landmarks (UTF-8, most of it the two texts and the figures' labels; about 0.9 MB without them), so it stays out of the eager files.

```jsonc
{
  "version": 1,
  "vintage": {"links": "Wikidata, 2026-11-29" | null, "power": "JRC-PPDB-OPEN 2019; URE Mapa OZE 30.09.2026"},   // links: null while no Wikidata file was read
  "sources": ["pl_gus_transport", "jrc_ppdb", "…"],     // every source id a position, a figure or the gmina lookup used (+ "wikidata" when links exist)
  "rules": {"match": "…", "gmina": "…", "text": "…", "military": "…", "power": "…", "unmatched": "…"},   // quotable in the card and the Almanac
  "rules_pl": {"match": "…"},                             // same keys
  "groups": [{"id": "transport", "name": "Transport", "name_pl": "Transport"}],   // transport, energy, mining, nature, heritage, science, military
  "categories": [{"id": "airport", "group": "transport", "name": "Airport", "name_pl": "Lotnisko",
                  "linked": true,                         // false: no match is attempted for this category (see `rules.match`)
                  "count": 15}],
  "places": [{
    "id": "airport:EPWA",                                 // "<category>:<ref without its own category prefix>", unique, stable
    "category": "airport",
    "layer": "hubs",                                      // map layer a click opens the card from: hubs | resources | wonders | forts
    "ref": "EPWA",                                        // the key in that layer's file: id (hubs, wonders, forts) or the index in resources.json items[] (a number)
    "name": "Warszawa Chopin", "name_pl": "…",           // name_pl only where the name is generated text (wind, solar, a training ground with no name)
    "x": 527.7, "y": 375.6, "cell": 4761,                 // as in the layer's file
    "gmina": "1465011" | null, "gmina_name": "Warszawa" | null,
    "powiat": "1465" | null, "city": "1465" | null,       // city = the cities.json id of the powiat (same value as powiat)
    "state": "MZ",
    "point": "exact" | "town" | "area" | "gmina_centre",
    "text": "…", "text_pl": "…",
    "figures": [{"key": "passengers", "label": "Passengers", "label_pl": "Pasażerowie", "value": 24088535, "unit": null,
                 "year": 2025, "source": "pl_gus_transport", "estimated": false}],
    "links": {"qid": "Q…" | null, "wiki_pl": "title" | null, "wiki_en": "title" | null, "website": "https://…" | null},
    "match": {"method": "id:P239", "distance_km": null, "note": "…" | null, "note_pl": "…" | null}
  }]
}
```

* **Names.** `name` is always a non-empty string. A training ground with no name in military.json is called `Training ground`
  (`name_pl` `Poligon`); a wind or solar sum is `Wind farms, gmina X` (`name_pl` `Farmy wiatrowe, gmina X`). Every other name is proper. `name_pl` is present whenever the name is generated (`pipeline check` FAILs otherwise), and the UI shows `name_pl` in Polish when it is present. Numbers in `text_pl` group thousands with U+00A0 and use a decimal comma, as `web/js/format.js` does; `text` uses `5,472` and a decimal point.
* **Order**: `places[]` follows `groups[]`, then `categories[]`, then the order of the layer's file (rank, value).
  Groups: `transport` (airport, port), `energy` (coal_plant, gas_plant, hydro, pumped_storage, wind, solar), `mining` (coal, lignite, copper,
  salt, oil, gas), `nature` (national_park), `science` (research_university), `heritage` (unesco, memorial, technical_monument, monument_1994),
  `military` (military_airfield, garrison, wot_unit, landing_site, range). A category with no object is still listed (count 0).
* **Ids** are `<category>:<id in the layer's file>` with the file's own category prefix dropped (`unesco:29`, `national_park:tatrzanski`,
  `garrison:bartoszyce`, `military_airfield:…`). resources.json items carry no id: `<type>:<slug of the name>`, a repeated slug gets `-2`,
  `-3`; wind and solar use the gmina's TERYT code (`wind:2606011`), because their name is generated. The `military_airfield` category is the
  military.json kind `airfield`.
* **Gmina and powiat** (`rules.gmina`): the point is tested against the PRG gmina polygons (`pl_prg`, the same rings as `counties.json`),
  not against the hex, so a plant that stands in a hex of its neighbour still has its own gmina. `gmina` is the 7-digit TERYT code,
  `powiat` its 4-digit powiat, `state` the voivodeship of the gmina. A point outside every polygon (a port point on the water, a point
  just over the border) is given the nearest gmina when it is within 2 km, and `gmina_snap_km` says how far (absent when the point is inside);
  further away `gmina`, `gmina_name`, `powiat` and `city` are `null` and `state` is the layer's. Point by category: `exact` = the publisher's
  coordinate (OurAirports, GISCO, JRC-PPDB, UNESCO, NID, RAD-on address); `town` = the town the source names (garrisons, airfields, landing
  sites, WOT units; never the barracks); `area` = the centre of a mining area, a park or a training ground; `gmina_centre` = the gmina's centre
  (wind, solar and the hydro localities of URE; the gmina is known from the register, no lookup). Where only map km exist (parks, UNESCO,
  military) the point is the map position turned back into lon/lat (error under 0.1 km).
* **Power plants** (`rules.power`): the capacity of a coal, gas, hydro or pumped-storage plant is the capacity of JRC-PPDB-OPEN, state of
  2019 (`figures[].year` 2019, `source` `jrc_ppdb`), not today's. The year is always in the figure and in the text. A newer official source
  replaces it in one function of the builder (`power_figure`).
* **Text** (`text`, `text_pl`): one or two sentences from a template, built only from our own fields (rank, passengers, tonnes, MW, visitors,
  inscription year, extraction, area) with the year and the source. No number or word comes from Wikipedia, Wikidata or a model. Names stay
  in the nominative (no declension). No text is invented for a garrison: the card says what the point is.
* **Figures** (`figures[]`, 0 to 4): `key` an id, `label` / `label_pl`, `value` a number (never 0 for unknown: the figure is left out),
  `unit` a symbol or `null` for a count (`t`, `MW`, `km²`, `m³`, `EUR`), `year` or `null`, `source` a sources.json id, `estimated` a flag.
  The same numbers are in `infrastructure.json`, `resources.json`, `wonders.json`, `military.json`; this file adds only the year and source labels.
* **Links** (`rules.match`): `links` is filled only when `match.method` is an identifier, `class_name_distance` or `override`; otherwise
  every value is `null`. Methods: `id:P239` (ICAO, airports), `id:P757` (WHC number, UNESCO and the memorial), `id:P3424` (a landmark, found by its register number), `id:P115` (a venue, found as the home ground of a club), `class_name_distance` (one
  Wikidata item of the right class within the radius with a matching name), `override` (a line of `pipeline/build/places_overrides.tsv`: place
  id, QID or `none`, reason, who checked, date; it wins over the rules and is the only way a doubtful match becomes a link), `none`
  (tried, no link), `not_attempted` (category without a match). `website` is the Wikidata P856 value: not deprecated, `http(s)` only, the
  preferred rank first, then a value with no language qualifier, then the shortest. `distance_km` is set only for `class_name_distance`.
  `note` / `note_pl` say in one sentence how the link was found (or why not).
* **Military** (`rules.military`): only `military_airfield` is matched, by name alone; coordinates of Wikidata items are never read or stored for
  it. Garrisons, WOT units, landing sites and training grounds are `not_attempted`; a training ground whose name was assigned by position
  (`name_assigned` in military.json) never has a link (an override on it fails the build), and its `match.note` carries the name note.
* **Never matched**: oil, gas, wind and solar (the object is a mining area or a sum of a gmina, not a thing with an article).
* **`unmatched`**: a place that had candidates but no certain one is listed in `data/interim/_places_queue.json` (not in the repository)
  with up to 5 candidates, and stays `none` until a line in the overrides file settles it.

#### places.json, step 2: gmina income and landmarks (additive)

Two top-level objects and one category are added; nothing above changes.

```jsonc
{
  "gminas": {"1001042": {"name": "Kleszczów", "powiat": "1001",
                         "revenue": 227118256, "property_tax": 103629172, "mining_fee": 3010896,      // whole PLN, 2025, Rb-27S column R4
                         "property_tax_share": 0.4563, "mining_fee_share": 0.0133,                     // 0..1, four decimals; null when the unit has no such row
                         "show_property_tax": true, "show_mining_fee": false}},                        // does the share reach its threshold
  "gmina_income": {"year": 2025, "sources": ["pl_mf_jst", "pl_mf_klasyfikacja"], "count": 2479,
                   "median_property_tax_share": 0.0784, "median_mining_fee_share": 0.0,
                   "thresholds": {"property_tax_share": 0.1568, "mining_fee_share": 0.02},
                   "paragraphs": {"0310": {"name": "Revenue from property tax", "name_pl": "Wpływy z podatku od nieruchomości"},
                                  "0460": {"name": "Revenue from the extraction fee", "name_pl": "Wpływy z opłaty eksploatacyjnej"}}},
  "landmarks": {"1001": ["unesco:29", "landmark:Q123"]}                                                  // powiat (4 digits) -> up to 3 place ids, wonders first
}
```

* **`gminas`** has one entry for every gmina that holds at least one place (also a `landmark`), keyed by the 7-digit TERYT code of
  `places[].gmina`. Money is whole PLN (rounded from grosze); a figure with no row is `null`, never `0`. A paragraph that is negative for the year (refunds above receipts) keeps its published signed amount; its share is `null` and `show_*` is false. `year` and `sources` are in
  `gmina_income` (one year for the whole file), not repeated per gmina. A city with powiat rights is one entry: it reports once for the
  gmina and the powiat together. A powiat office (starostwo) is never a gmina entry.
* **`gmina_income`**: `count` is the number of gminas and cities with powiat rights the medians are taken over (all of them, not only those
  with a place); `median_*_share` their median share (a gmina with no such row counts as 0 only for `mining_fee`, where most gminas have none);
  `mining_fee_with_figure` the number of gminas that have a share for 0460 (a unit with no row, or with a negative amount, has none and is left out of the median, never counted as 0; `median_mining_fee_share` is over those), `mining_fee_gminas` the number of gminas with a positive 0460 amount and `median_mining_fee_share_receiving` the median share among them (`null` when none), because the median over all is 0; the UI shows `median_property_tax_share` next to a property-tax share and `median_mining_fee_share_receiving` next to an extraction-fee share (both stated in `rules.gmina_income`); `thresholds` the share from which `show_*` is true; `paragraphs` the names of the two classification paragraphs of the Ministry of Finance's
  regulation (Dz.U. 2022 poz. 513, annex "klasyfikacja paragrafów"), the Polish name verbatim.
* **`rules.gmina_income`** (+ `rules_pl`) states the definition in words: revenue is the sum of column R4 (executed income) of Rb-27S over
  all rows of the unit's highest report version; the shares are paragraph 0310 or 0460 divided by that revenue; the thresholds; that the
  Ministry does not publish who pays the tax or the fee, and that the card only puts two facts side by side (the share and the objects in
  the gmina) without saying that one causes the other.
* **Landmarks.** A new category `landmark` (group `heritage`, name `Landmark building` / `Charakterystyczny budynek`, `linked` true) holds
  the buildings that fill what the wonders leave of the three slots of a powiat. `landmarks` lists, per powiat that has any, up to three place ids
  in display order: first the powiat's wonders (UNESCO, technical monument, 1994 monument; never the memorial site), which keep their own
  category and are only referenced, then the `landmark` places that fill the remaining slots.
  A landmark has `layer: null` (no map layer: a row in the Places tab frames its hex and opens the card), `ref` its Wikidata item id,
  `point: "exact"`, `match.method: "id:P3424"` (the item was found by its number in the register of immovable monuments), `links` and a
  quotation in `places_wiki.json` under the same rules as any place. Its text is a template sentence about the register entry (the register number, as Wikidata gives it in P3424 without the date of the entry, and the gmina). **`rules.landmarks`** (+ `rules_pl`) states the choice: candidates are Wikidata items with a P3424
  number, a Polish article and a coordinate in Poland; in each powiat the wonders come first, then the candidates by number of language
  editions of their article, descending, a tie by the length of the Polish article, descending; a candidate with the same item as a wonder
  or within 300 m of one is skipped; at most three per powiat in all. Memorial and martyrdom sites (the memorial's own items, anything within 300 m of it, camps, museums of martyrdom, mass graves, war cemeteries) are never landmarks. Not listed as landmarks: cemeteries, parks, streets, squares, settlements and workers' estates, canals, monuments and statues, battlefields, prisons, railway lines, tunnels, locks, a railway station named only by its town, and an item that is already a place of the file (same Wikidata item, or same name within 3 km of a wonder, airport, port, park or plant), also in another powiat; the exact lists are in `rules.landmarks`. A landmark's name starts with a capital letter. The powiat of a landmark is the PRG one, not the candidate file's.

#### places.json, step 3: clubs and their venues (additive)

The three largest clubs of a powiat, each with its home ground. Nothing above changes; a new group, a new category, one field on venues and
three top-level members are added.

```jsonc
{
  "groups": [{"id": "sport", "name": "Sport", "name_pl": "Sport"}],
  "categories": [{"id": "venue", "group": "sport", "name": "Sports venue", "name_pl": "Obiekt sportowy", "linked": true, "count": 300}],
  "leagues": [{"id": "plusliga", "name": "PlusLiga", "sport": "volleyball", "season": "2026/27", "source": "pl_leagues",
               "count": 16, "matched": 15}],                // count: clubs the organiser lists; matched: of them found among our clubs
  "clubs": {"1001": [{"club": "Q1234567", "venue": "venue:Q7654321"}]},   // powiat (4 digits) -> up to 3 rows, in display order
  "places": [{"id": "venue:Q7654321", "category": "venue", "layer": null, "ref": "Q7654321", "name": "Hala Energia", "x": 0, "y": 0, "cell": 0,
              "gmina": "1001011", "gmina_name": "Bełchatów", "powiat": "1001", "city": "1001", "state": "LD", "point": "exact",
              "text": "…", "text_pl": "…",
              "opened": 2009 | null,                          // year of P1619, only on venues
              "figures": [{"key": "capacity", "label": "Capacity (Wikidata)", "label_pl": "Pojemność (Wikidane)", "value": 2900, "unit": null,
                           "year": 2019 | null, "source": "wikidata", "estimated": false}],
              "clubs": [{"qid": "Q1234567", "name": "PGE Skra Bełchatów", "sport": "volleyball", "league": "plusliga" | null,
                         "top_league": true}],
              "links": {"qid": "Q7654321", "wiki_pl": "…", "wiki_en": "…", "website": "https://…" | null},
              "match": {"method": "id:P115", "distance_km": null, "note": "…", "note_pl": "…"}}]
}
```

* **A club row** (`clubs[powiat][]`) is one club at one venue, so a multi-sport club that has two sections (two Wikidata items) is two rows,
  and several clubs that play at one venue are several rows over one `venue:` place whose `clubs[]` lists them all. The display data of a row
  (club name, sport, league) is in `places[venue].clubs[]` under the same `qid`.
* **`sport`** is one of `football`, `volleyball`, `basketball`, `handball`, `speedway`, `ice_hockey`, `other`. **`league`** is the id of a
  `leagues[]` entry or `null`; `top_league` is true when the club plays in one of the leagues listed there (all of them are the highest league of
  their sport, season 2026/27) and false otherwise. The leagues come from the organisers' own lists (`pl_leagues`): names of clubs only, no table,
  no statistics.
* **Capacity** is the one Wikidata number shown on a card: `figures[].key: "capacity"`, source `wikidata`, `year` the point-in-time qualifier of
  P1083 or `null`, and the label says where it comes from. Of several values the latest dated one is taken, else the undated one. A venue with no
  capacity has no figure, never 0. `opened` is the year of P1619.
* **Venue place.** The venue's own coordinate (P625) is the point; gmina, powiat and state come from the PRG polygon that contains it
  (`rules.gmina`). A venue with no coordinate, outside Poland, or that has been dissolved (P576) is not listed. A club is dropped (and queued with the reason) when its name ends with the name of a town of 15,000 inhabitants or more and the venue's point lies more than 25 km from that town; a smaller place or a name in the middle is not trusted (a village of the same name may be meant). The venue's `text` names the gmina, the capacity with its year and source, and the opening year, and does not repeat the clubs (the card lists them from `clubs[]`); a club with no known sport has `sport: "other"` and no sport is written for it. A club name has no trailing bracket qualifier. `layer` is `null` (no map layer): a
  row in the Places tab frames the hex and opens the card. `match.method` is `id:P115` (the venue was found as the home ground of a club);
  `links` and the quotation in `places_wiki.json` follow the rules of every other place.
* **`rules.clubs`** (+ `rules_pl`) states in words: the candidates (clubs of football, volleyball, basketball, handball, speedway and ice hockey and
  multi-sport clubs with a home ground, P115, that has a coordinate in Poland); the exclusions (dissolved clubs, national teams, reserve and youth
  teams, found by Wikidata class and by words of the name such as "II", "rezerwy", "U-19", "juniorzy"; a club without a venue point); the order
  in a powiat (clubs of a top league first, by venue capacity, largest first; then the others by capacity; a venue with no capacity last; at most
  three rows); how a league club is matched to a Wikidata club (normalised name, town of the venue's gmina and sport must agree; a doubtful one is
  decided by the overrides file, proposed by one model and checked by a second); that capacity is taken from Wikidata with its year; and that the
  order is by capacity and league only, with no claim that a club is the biggest, the best or the most popular.

### places_wiki.json (lazy)

The quotations: for a place with a certain link, the first sentence of the lead of its Wikipedia article, in the languages the article exists in.
Separate from `places.json` because it is **CC BY-SA 4.0** (the text is not ours), the way `wonders.json` marks its UNESCO fields. Built by the same
builder from `data/interim/wikipedia.json`. Loaded on first use (`app.loadData("places_wiki")`) together with `places.json`.

```jsonc
{
  "version": 1, "vintage": "Wikipedia, 2026-11-29" | null, "sources": ["wikipedia"],
  "license": "CC BY-SA 4.0", "license_url": "https://creativecommons.org/licenses/by-sa/4.0/",
  "share_alike": "…", "share_alike_pl": "…",           // the share-alike condition, as in wonders.json
  "authors": "authors: the article's contributors", "authors_pl": "autorzy: współtwórcy artykułu",
  "rule": "…", "rule_pl": "…",                          // what a quotation is and when none is shown
  "quotes": {"airport:EPWA": {
    "pl": {"title": "Port lotniczy Warszawa-Okęcie", "oldid": 123, "text": "…",
           "url": "https://pl.wikipedia.org/w/index.php?title=Port_lotniczy_Warszawa-Okęcie&oldid=123"},
    "en": {"title": "…", "oldid": 456, "text": "…", "url": "…"}}}
}
```

* `quotes` is keyed by place id and holds only places with at least one quotation; a language with no article or a rejected text
  (empty, a stub shorter than 30 characters, a list) is simply absent: the card never shows the other language in its place.
  A card in Polish shows `pl`, in English `en`.
* `text` is plain text (the card writes it with `textContent`), one sentence, as the Wikipedia API gave it. `url` names the exact revision
  (`oldid`), which is the attribution link. With no Wikipedia file the file is still written, `quotes` empty and `vintage` `null`.
* The card shows the quotation as a quotation ("From Wikipedia", title, link, `license`, `authors`), never mixed into `text`.


## sources.json

Built from the download manifests: a source with no manifest (never fetched) is left out. A list of `{id, title, publisher, publisher_pl, homepage, license, attribution, description, used_for, vintage, files: [{file, url, retrieved, sha256, bytes}]}`.
`files` lists only files the latest `process()` used (`_files`), or every manifest entry if the source didn't say. A file
saved by `download_prefix()` has a `partial` note in the manifest, and its `sha256`/`bytes` describe the saved part.
Five or more requests to one service address are one entry: `{file: "<n> requests", url, retrieved, retrieved_to, count,
sha256, bytes}`, where `url` is the address before `?` (a record number of nine or more digits that ends the path is written `{id}`, as in
the court register's `.../OdpisAktualny/{id}`; a shorter number, such as the id of a GUS BDL variable, stays), `retrieved` and `retrieved_to` the first and the last download, `sha256` the
digest of the files' digests in file order and `bytes` their sum. Every single request stays in the pipeline's manifest.

* **`license`** is required for every source (the licence or terms of use as published, never empty). Texts follow the
  "Texts (Polish and English)" section (`title_pl`, `publisher_pl`, `description_pl`, `license_pl`, `used_for_pl[]`, `attribution_pl`).
* **`attribution`** (new, string or `null`): a sentence the publisher requires in the product. `pl_clc` carries the
  attribution sentence required by GIOŚ (Główny Inspektorat Ochrony Środowiska, `https://clc.gios.gov.pl`); the Almanac
  and the footer print it verbatim. `null` for sources with no such requirement.

## site.json (optional, supplied by the deployment)

Never in the repository: `pipeline package` writes `{}` into `dist/data/site.json`, and a deployment may replace it to
describe what that copy of the site does beyond the map. The Almanac fetches it on first open, together with its other
files; when it is `{}`, missing or invalid the Almanac uses its own texts (the Privacy page then says that the map sends
no data anywhere). `pipeline check` does not read it.

```jsonc
{
  "privacy": {                                            // optional; replaces the text of the Almanac's Privacy page
    "lead": "...", "lead_pl": "...",                      // the first paragraph
    "sections": [{"title": "...", "title_pl": "...", "text": "...", "text_pl": "..."}]   // a heading and a paragraph each
  }
}
```

* Texts follow the "Texts (Polish and English)" section and are plain text: the Almanac escapes them.
* `privacy` is used only when `sections` is a list.

## Browser module boundaries (web/js)

* `world.js`: `prepareWorld(world, cities, extras) → w` with `w.grid`, `w.raw`, `w.stateColor[]`, `w.cityByCell: Map<cell, city>`;
  `applyLens(w, lens, band = null)` sets `w.colors`/`w.rgb`; exports `WATER = -1`, `FOREIGN = -2`.
* `camera.js`: `Camera` with `fit()`, `toScreen()`, `toWorld()`, `zoomAt()`, `panBy()`, `centerOn()`, `flyTo(x, y, scale, ms)`,
  `step(dt) → bool stillMoving`, `view()`.
* `render/*`: map drawing and banners. `main.js` owns input, state and wiring. `ui/*` owns DOM panels.
* The `state` object (owned by `main.js`, read by `render/*`): `cities`, `lens` (a lenses.json lens or null = terrain),
  `band` (`[t0, t1]` in normalised lens units 0..1, or null: cells outside are dimmed, see `applyLens`), `hoverCell`,
  `selectedCity` (a city object or null), `selectedState` (a state index, abbr, fips or `{index|abbr|fips}`, or null;
  resolved with `world.js` `stateIndex(w, ref)`), `showResources`.
* `render/snapshot.js`: `renderToCanvas(target, cam, w, state, nation, opts) → {cam, hits}` draws a full frame off-screen
  (share images, OG cards) without touching the on-screen cache. `target` is a canvas, OffscreenCanvas or 2D context;
  `opts`: `banners = true`, `overlay = true`, `dpr = 1`, `fit = "contain"|"cover"|"same"`, or an explicit `scale`, `x`, `y`.

## Browser extension API (window.__app; main.js "extension API", app/api.js)

Extensions live in `web/js/ext/<name>/index.js` and export `install(app)`; `ext/index.js` loads `cityView`, `advisors` and
`layers` (roads, rail, forts, ports, airports, wonders and trade routes). The API:

**Data.**
* `app.data.<name>`: the core files (`world`, `cities`, `states`, `nation`, `lenses`, `resources`, `sources`) are loaded
  before anything runs. Optional files: `undefined` until loaded, `null` when missing (404) or invalid.
* `app.loadData(name) → Promise<data | null>`: loads `data/<name>.json` once (cached promise; later calls return the same
  promise) and sets `app.data[name]`. Emits `"data"` `{name, data}` when it arrives. `infrastructure`, `military`,
  `wonders`, `trade` are requested automatically right after the first frame; `citizens`, `districts`, `disasters` (and
  `counties`) only when something calls `loadData`. `app.loadCounties()` = `app.loadData("counties")`.

**Static map layers** (art that belongs in the cached map, drawn once per cache render):

```js
const off = app.registerStaticLayer({
  id: "roads",                 // unique; registering the same id again replaces the layer
  z: 55,                       // where it draws among the built-in steps (app.layerZ / render/map.js Z)
  draw(ctx, vp, w, o) {},      // required. ctx starts in world km (saved/restored around the call)
  visible() { return on; },    // optional; false = not drawn, not hit-tested (part of the cache key)
  sig() { return "v1"; },      // optional; any string that changes when the art must re-render (cache key)
  minRpx: 6, maxRpx: Infinity, // optional zoom range in hex radius css px (drawn when minRpx <= Rpx < maxRpx)
  hit(xKm, yKm, Rpx) { return item | null; },   // optional hover / click test, pointer in world km
  tooltip(item) { return "<b>html</b>" | {text: "plain"} | null; },  // optional; a string is HTML: escape data yourself
  click(item, ev) { return true; },             // optional; true consumes the click (see below)
  warm(ctx, vp, w, o) {},      // optional; paint sprites for vp's zoom in idle time (stamps may land anywhere)
  snapshot: true,              // default true: drawn into share images too
});
off();   // or app.unregisterStaticLayer("roads" | layer)
```

* `o` = `{Rpx, s, dpr, lod, lens, selectedCity, showResources, snapshot, app, cells, range: {r0, r1, c0, c1},
  world(), screen(), toScreen(x, y) → [css px]}`. `cells` are the visible cell indices; `o.screen()` switches ctx to
  screen css px of the cache canvas (use `o.toScreen`), `o.world()` back. Use sprites (`render/art/sprites.js`
  getSprite/drawSprite) for anything richer than a few paths.
* Built-in z steps: `WATER 10`, `LAND 20` (land tiles), `GRID 30`, `GLYPHS 40` (terrain), `RIVERS_BORDERS 50`, `CITIES 60`
  (city tiles), `FOG 70` (edge mist), `RESOURCES 80` (screen-space icons), `LABELS 90` (state names). A layer with z
  between two steps draws after the lower one; equal to a step = right after it. Suggested slots: 45 terrain
  improvements, **55 roads and rail**, 58 restricted ground / protected land hatching, **65 sites** (ports, airports,
  forts, wonders, plaques), **85 trade routes** (above resources, under state names).
* The cache key includes every layer's id, `visible()` and `sig()`, so toggling or restyling re-renders the cache and
  nothing else does. Errors in `draw`/`hit`/`sig`/... are logged once per layer and the layer is skipped.
* **Performance**: nothing may animate continuously (an idle map draws no frames); keep each layer under ~3 ms per cache
  render at typical zooms (time it with `drawStatic(..., {layers: app.staticLayers(), timings: T})`: it reports
  `layer:<id>`); precompute geometry once (not per draw); cull to `vp`.
* `app.staticLayers()` lists the registered layers; `app.hitLayer(mx, my)` (screen css px) → `{layer: id, item} | null`.

**Hover and click.** The hover tooltip asks the layers (highest z first, only those drawn at the current zoom) after the
city banners: the first non-null `hit()` wins and its `tooltip(item)` is shown (the cell tooltip otherwise). The
`"hover"` event payload is `{cell, city, resource, x, y, layer, item}` (`layer` = id or null). A click builds
`ev = {cell, city, resource, state, x, y, pointerType, layer, item}`; outside a mode the layer's `click(item, ev)` goes
first (true consumes it), then the `"mapclick"` handlers, then the default (select city/state). While a mode is active
(City View, advisors) the `"mapclick"` handlers go first and the layer's `click` only after them.

**Map toggles.** `app.ui.addMapToggle({id, label, icon, get() → bool, set(on), title?, default?}) → remove()`: a switch
in the "Map" menu next to the Resources toggle in the lens dock (one button + a small menu, so it fits phones). `set` is
yours (flip the state your layer's `visible()` reads); main redraws. The hash key `layers` lists the switches that are on
(`#layers=roads,rail,military`, `layers=none`) and is written only while some switch differs from its default; switches
added after load are set from it, and ids whose extension has not loaded yet stay in the URL. `app.ui.mapToggles()` →
`[{id, label, on}]`. `app.ui.setMapToggle(id, on) → bool` switches one from code exactly as the menu would (redraw,
hash), e.g. an advisor's "show roads, rail and forts" button; false if no toggle has that id (yet).

**URL.** Core keys: `lens`, `city` (city id), `state`, `at`, plus extension keys (`advisor`, `layers`, ...).
* Three keys act once when an address is opened and are not kept in it: `card` (a powiat id; opens the powiat card),
  `src` (the channel a link was shared through) and `almanac` (opens that page of the Almanac, as in
  `#almanac=privacy`). The Almanac page ids are `map`, `division`, `Yields`, `lenses`, `terrain`, `resources`,
  `Sources`, `accuracy` and `privacy`, matched without regard to case. The static pages link the privacy page this way.
* `#state=` accepts the two-digit TERYT code of a voivodeship (`14`, `02`), its abbreviation (`MZ`, `mz`) or its Polish
  name (`mazowieckie`); a link keeps the form it was opened with.
* `at=x,y,z`: `x`, `y` = the map-km point at the centre of the screen (rounded), and `z` = **log2(camera scale ÷
  home-fit scale)**, the zoom relative to the "whole country fits" view: `0` = home framing, `1` = twice as close,
  negative = zoomed out past it. It is relative so a link frames the same area on any screen size; it is *not* the
  absolute scale (css px per km) that `app.flyTo(x, y, scale)` and `camera.scale` use. Convert with
  `scale = fitScale × 2^z`. `at` is written only once the user (or an extension) has moved the camera.
* When the hash is written: during a fly-to the link names the **destination** right away (within one 350 ms debounce
  of the flight starting); after a pan or wheel zoom it catches up 350 ms after the camera settles; `app.setMode`
  writes it on the next task. Lens, selection and mode changes push a history entry (Back undoes them); camera moves
  replace the current one. `app.hash.flush()` writes immediately (Share calls it before copying).

**Actions.** `app.on("action", ({name, data}) => ...)`: one event per user action, for an extension or for a script
the deployment adds to the page. Nothing in the app listens; the app sends nothing anywhere. `web/js/app/actions.js` holds
the closed lists (`ACTIONS`: name → allowed keys of `data`; `VALUES`: key → allowed values) and drops an action that
breaks them, so `data` never carries typed text.

| name | data | when |
|---|---|---|
| `powiat-open` | `id`, `name`, `from` (`map` `search` `finder` `link` `nav` `other`) | a powiat is selected |
| `powiat-time` | `id`, `span` (`<10s` `10-30s` `30s-2m` `>2m`) | the powiat is left, or the page is hidden |
| `lens` | `id` (`terrain` for none) | the lens changes |
| `borders` | `level` (`voivodeship` `powiat`) | the border level changes |
| `city-view` | `id` | the Powiat View opens |
| `powiat-card` | `id` | the powiat card opens |
| `share` | `channel` (`copy` `image` `download` `card-copy` `x` `linkedin` `native`) | a share button is used |
| `language` | `to` (`pl` `en`) | the language button is clicked |
| `almanac` | `page` | an Almanac page is shown |
| `source` | `id` | a link to a source is clicked |
| `search` | `picked` (`yes` `no`) | a search with typed text ends |
| `finder` | `used`, `picked` (`yes` `no`) | the "find your powiat" board closes |

**Ready.** A script outside the app's modules gets the app from `window` event `"app:ready"` (`event.detail` is `app`),
dispatched once when the map is set up and before the URL hash is applied, so a listener added then sees the first
`powiat-open` of a shared link; actions from before it (a link's border level) follow right after it. A classic
`defer` script placed before `js/main.js` in `index.html` runs early enough.

**Optional state and debug handles** (not data contracts; don't rely on them from other extensions without asking):
* `state.cityBadges`: an optional `Map<city id, {label, color: "#rrggbb"}>` that `render/banners.js` reads to draw a
  city-type tab on banners that show their yield row. Filled by `ext/cityView` from districts.json; absent = no tabs.
* `app.cityView.model`: read-only getter on the City View's current model (debugging).
* `app.mapArt = {model, on, layers}`: added by `ext/layers` for debugging. `model` holds `installations`, `ports`,
  `airports`, `wonders`, each item `{data (the json row), cell, x, y}`. The layers' hit items have the shape
  `{kind: "fort"|"range"|"port"|"airport"|"wonder"|"route", data}` (route items: `data.route` with `a`/`b`); the
  advisors rely on that shape for map-to-dashboard links, so keep it.

**Who reads which fields.** The advisors read every counties.json column after `cell`, military.json `states`, districts.json
`cities` and `counties`, and citizens.json `cities`; the City View reads citizens.json, districts.json, military.json
`cities`, infrastructure.json `city` and resources.json `cbsa`. Update `web/js/ext/advisors` and `web/js/ext/cityView`
when renaming a field in those files.

**Lenses.** Legend ticks print numbers only (plus short units: %, zł, /km²); a longer `unit` is printed once under
the ticks, so keep `unit` a plain phrase ("adherents per 100 residents"), not part of the number. `lens.note` is shown in the legend; `format: "category"` lenses get a swatch legend (see lenses.json).

## neighbours.json (core, optional)

The land, borders and names of the countries around Poland, drawn from vectors instead of hexes, so the map has no edge:
sea, foreign land, coasts and borders run to the edge of the screen at every camera position and zoom the camera allows.
Built by `pipeline/build/neighbours.py` from `natural_earth` (Natural Earth 1:50m countries and lakes, release tag in
`pipeline/sources/natural_earth.py`). The browser loads it together with the core files; when it is missing (404) or
invalid the map falls back to the foreign hexes of world.json. world.json does not change.

```jsonc
{
  "version": 1,
  "vintage": "Natural Earth v5.1.2 (1:50m)",
  "sources": ["natural_earth"],
  "window": {"x0": -2700.0, "y0": -1500.0, "x1": 3518.4, "y1": 2297.5},   // map km; every point below lies inside
  "countries": [
    {"id": "DEU",                   // Natural Earth ADM0_A3
     "name": "Germany",             // Natural Earth NAME
     "name_pl": "Niemcy",           // Natural Earth NAME_PL
     "rings": [[x0, y0, x1, y1, ...]],   // map km, 1 decimal, closed (first point repeated last), clipped to `window`
     "labels": [[x, y, r], ...]},   // name anchor candidates, map km; r = km from (x, y) to the nearest edge of the
                                    // country's land (coast, border, label window); largest r first; [] = no name
    {"id": "POL", "name": "Poland", "name_pl": "Polska", "rings": [...], "labels": []}   // always present, never named
  ],
  "lakes": [[x0, y0, ...]],          // Natural Earth lakes in the window (Vistula Lagoon included), closed rings, map km
  "borders": [[x0, y0, x1, y1, ...]],   // land borders between two countries other than Poland, open polylines, map km
  "cell_country": [int],             // per world.json cell: index into `countries` of the country whose rings hold
                                     // the hex centre (lakes not cut out); -1 when no ring holds it (sea)
  "rules":    {"window": "...", "outlines": "...", "borders": "...", "cells": "...", "labels": "..."},
  "rules_pl": {"window": "...", "outlines": "...", "borders": "...", "cells": "...", "labels": "..."}
}
```

Rules (each is also written as text in `rules` / `rules_pl`, so the Almanac can quote it):

* **Window.** The grid rectangle (0, 0, world.width, world.height) grown by 2 700 km west and east and 1 500 km north and
  south: the camera keeps its centre inside the grid rectangle and zooms out to 0.6 of the home view on a computer and
  0.9 on a portrait phone (a pinch to 0.85 of that), so this covers screens up to 3 440 css px wide. Rings and lines are
  clipped to it.
* **Outlines.** Every Natural Earth country with land in the window, Poland included. Rings are projected with the
  world.json projection, simplified (Douglas-Peucker) with a tolerance that grows with the distance from the grid
  rectangle (fine near Poland, coarse far away), and the coast is smoothed: vertices not shared with another country
  are rounded by Chaikin corner cutting, vertices shared by two countries (land borders) stay exactly where they are, so
  neighbouring rings still meet. After smoothing a second, finer Douglas-Peucker pass (half the first tolerance, at
  least 0.1 km) drops the points the smoothing made redundant. Lakes are simplified and smoothed the same way.
* **Borders.** The edges shared by the rings of two countries, neither of them Poland, chained into lines. A line that
  ends where it meets Poland's ring is extended a few km straight on, so it reaches under the Polish hexes instead of
  stopping short of the hex border. The lines are then smoothed on their own (Chaikin, endpoints fixed, within 900 km of
  the grid) and thinned like the rings, so a border line may run a fraction of a km off the ring edges it came from; both
  sides are fog, so only the line shows.
* **Cells.** `cell_country[i]` names the country of the hex centre. The browser uses it to keep the hexes of Polish
  lakes (world.json `water` 3, centre in Poland, at least 3 of the 6 neighbours Polish land and none foreign land; the other lake hexes are filled like foreign land) and to name the country in a foreign hex's tooltip.
* **Labels.** Candidates come from three 5 km rasters over the grid rectangle grown by 60, 200 and 600 km (outside a
  raster counts as an edge, so the small ones give maxima close to Poland): for each country, the raster points farthest
  from the edge of its land (local maxima of the distance), merged over the three rasters, largest `r` first, at least
  60 km apart for two candidates of the 60 km raster and 120 km apart otherwise, with `r` of at least 12 km, at most 24
  per country. The browser draws a country's name at the first candidate whose
  letter-spaced name fits inside its circle of radius `r` (half the text width at most 1.4 r, half its height at most
  r), lies fully on screen clear of the top bar and the dock, and does not overlap a city banner or a name already
  placed; a country with no such candidate is not named at that view.

Texts: `countries[].name` → `name_pl` and `rules.<key>` → `rules_pl.<key>` (both from Natural Earth or the builder;
`pipeline check` FAILs on a missing one). Size: the file stays under 400 kB. The browser draws Poland from world.json
only: Poland's ring is used to fill the gaps between the Polish hexes and the land border, never drawn as a country.
