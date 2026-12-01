# Hexa Poland

Poland's official data on one interactive map: **[hexapoland.app](https://hexapoland.app/)**

Poland drawn as a hex map in the style of a turn-based strategy game, built from public registers and official
statistics. It is an atlas, not a game: terrain comes from elevation and land-cover data, borders and towns from the
national registers, and every number from a publisher's file. The interface and the data texts are in Polish and
English.

![The whole country: hex terrain, motorways and expressways, city plates and voivodeship names, with the neighbouring countries under a fog veil](docs/images/polska.jpg)

The map keeps growing, and it is open. If you know a public dataset that belongs on it, see a number that looks wrong
or have an idea for a new lens, [open an issue](https://github.com/Bochyn/Hexa-Poland/issues/new/choose) or read
[how to contribute](#contributing).

## What is on the map

- Map of Poland on a 94 x 106 hex grid, hex radius 5 km, in an Albers equal-area projection centred on Poland
  (standard parallels 50 and 54 degrees north).
- 4,803 Polish land hexes in 16 voivodeships, 61 rivers, 354 lakes and the spits of the Baltic coast. The data lists
  all 2,479 gminas; 2,187 of them own at least one hex. The other 292 are smaller than a hex or lose every hex centre
  to a neighbour.
- 380 cities, one per powiat, with residents, working residents by industry and GDP, plus 647 towns and 55
  metropolitan areas. GDP is the published figure for the six cities that are their own statistical subregion and a
  flagged estimate for the other powiats.
- 19 lenses by gmina or powiat, among them land cover, population, wages, flat prices, age, education, commuting and
  religion. Each states its source, year and caveat.
- Powiat View for every powiat: residents by work, age, origin, commuting and education, districts placed on the
  hex of their university, port, airport or garrison, and a Places tab with the powiat's mapped objects, landmark
  buildings, gmina revenue shares and up to three sports clubs with their venues (Wikidata, league lists of the
  organisers) and their crests where a licensed or official file exists.
- Under every industry of a powiat's Work section, the largest listed companies seated there, by revenue (the
  Ministry of Finance list of large CIT taxpayers joined with the National Court Register), with the number of REGON
  entities by size class. No register publishes head counts per company and powiat, and the page says so.
- A card for every mapped object, opened by a click on the map: its figures with year and source, a sentence built
  from them, gmina property-tax and extraction-fee revenue shares where available, the first sentence of its Wikipedia
  article as a quotation (CC BY-SA 4.0) and links to Wikipedia, Wikidata and its official site. Objects are matched to
  Wikidata by identifier, or by class, distance and name.
- Motorways, expressways, national and voivodeship roads and rail lines from BDOO 2026, drawn at three zoom levels:
  6 motorways, 21 expressways, 139 national roads, 831 voivodeship roads and 520 rail lines. A road number opens a
  panel with the road's length, the powiats along it and, for national roads, traffic from the 2025 General Traffic
  Measurement and the figures of the 15 busiest freight corridors.
- 15 airports and 7 seaports; 477 mining areas, power plants and wind and solar farms,
  with 2025 output for the deposits listed in the PIG-PIB mineral balance.
- 108 garrisons, 35 military airfields and landing sites, 85 territorial defence units and 12 training grounds. No
  troop numbers, because none are published.
- 60 wonders chosen by five published rules: national parks, research universities, UNESCO sites, technical
  monuments and the historic monuments of 1994. The Auschwitz-Birkenau memorial site is listed separately and is not
  ranked.
- Fire-service interventions by gmina and high-water warnings by voivodeship for 2024 and 2025.
- The 2025 budget of every powiat together with its gminas, from the Ministry of Finance reports: income, spending,
  debt, the investment share, local shares in PIT and CIT and the largest spending divisions, each with its rank
  among the 380 powiats.
- A page for every powiat in Polish and English, under `/powiat/<name>/` and `/en/powiat/<name>/`, with an index of
  all powiats, a sitemap and structured data. Every number comes from `web/data`, and every source links to its
  publisher.
- Nine advisor screens and an explorer table.
- A share card for every powiat with its official name, five yields and its three best places among the 380
  powiats, opened from the city panel, by address, or from the "find your powiat" box shown on the first visit.
- An accuracy report in the Almanac, built from `web/data/accuracy.json`: nine tests, each with its known exceptions.
- Names of 344 physico-geographical mesoregions as map lettering, and field patterns that follow the average farm
  size of the powiat.
- An Arctic Navy map under a liquid-glass interface, with texts in Polish and English.
- A borders switch that draws voivodeship or powiat boundaries; a shared link keeps the choice.
- The land around Poland drawn under a fog veil from Natural Earth outlines, with the neighbours' borders and names,
  so the sea and the borders run on to the edge of the screen.

![The Powiat View of Kraków: working residents by industry with the largest companies seated in the powiat](docs/images/powiat-view.jpg)

![The wage lens: median gross pay by place of residence](docs/images/lens-wages.jpg)

![The share card of a powiat with its best places among the 380 powiats](docs/images/powiat-card.jpg)

## How the map is read

- Positions are schematic. A hex covers about 65 km² and shows the place it contains, not an exact outline.
- Missing data stays empty, never 0. Where a figure is not available, the map says so.
- A city stands for its powiat. Its plate shows the residents of the seat town; the panel shows the whole powiat. A
  powiat with no seat of its own, the ring around a big city, carries its own name and names its largest town.
- Every lens states its source, its year and its caveats. An estimate carries the sign "≈".

## Run it locally

You need [uv](https://docs.astral.sh/uv/). The built data in `web/data/` is in the repository, so the site runs at
once:

```bash
uv run --frozen python -m pipeline serve        # http://127.0.0.1:8765
```

Tests and the data check:

```bash
uv run --frozen python -m unittest discover -s tests
uv run --frozen python -m pipeline check
```

To rebuild the map data from the publishers:

```bash
uv run --frozen python -m pipeline all          # fetch, process, build, then check
```

The first full fetch downloads about 800 MB into `data/raw/`, which is not in the repository. Some tables come from the
GUS BDL API, which serves 1,000 anonymous calls per 12 hours per address. Responses are cached, and a free key from GUS
in the `GUS_BDL_KEY` environment variable raises the limit. One source, the PIG-PIB mineral balance, is a manual
download: `pipeline fetch` prints the page and the file name, and without the file the deposit output stays empty.

`uv run --frozen python -m pipeline list` shows the sources and builders. [docs/DATA_CONTRACTS.md](docs/DATA_CONTRACTS.md)
describes every file in `web/data/`.

`uv run --frozen python -m pipeline package --base-url <site address>/` builds `dist/`, a folder for any static file
host: the site without the developer pages, the powiat pages `powiat/<name>/` and `en/powiat/<name>/`, the indexes
`powiaty/` and `en/counties/`, the card images in both languages, `sitemap.xml`, `robots.txt` and a `_headers` file with
a strict Content-Security-Policy that allows no other host. It needs Node 22+ and Chrome or Chromium (overridable with
the `CHROME` environment variable) for the card images and ends with a check that no file is over 25 MiB. The package
this command builds loads nothing from other hosts and sends no data anywhere.

## Contributing

Ideas, corrections and new data are welcome. [CONTRIBUTING.md](CONTRIBUTING.md) explains how, in five minutes. In short:

- **A dataset the map should hold**: open the "Propose a dataset" form. It needs a public source with a file, its
  licence and the level it describes (gmina, powiat, voivodeship or a point).
- **A wrong number, a bug or a broken link**: open the "Report a problem" form with the place and what you expected.
- **An idea**: a new lens, a view, a comparison. Open the "Share an idea" form.
- **Code**: fork the repository and open a pull request against `dev`. For anything larger than a small fix, say in
  an issue first what you would like to build. Every pull request is reviewed by the maintainer; nothing is merged
  or published automatically.

Everyone taking part follows the [code of conduct](CODE_OF_CONDUCT.md). Security reports go through
[SECURITY.md](SECURITY.md).

## The rules the map is built by

- **Sources only.** Every entry and every number comes from a publisher's file. Nothing is written from memory.
- **Rules are data.** Every selection rule, estimate and caveat is text in the data file, and the site shows it.
- **Two languages.** Every text exists in English and in Polish.
- **Nothing to install.** The pipeline is Python with the standard library only; the site is plain ES modules and
  Canvas 2D with no build step. All art is drawn in code.
- **A memorial is not an attraction.** The Auschwitz-Birkenau memorial site has its own category, no rank and no
  visitor count.

`main` holds the released version, the one the live site runs. Work happens on `dev`.

## Origin

This is a fork of [usaciv](https://karpathy.ai/usaciv) by Andrej Karpathy (MIT). The engine, the art system and the
architecture are his. This project replaces the US datasets with Polish public data and adapts the map to Poland.
See [NOTICE.md](NOTICE.md) for details.

## Data

The data come from Polish public registers and official statistics, Eurostat, the European Commission, UNESCO, NOAA,
OurAirports and Natural Earth. [NOTICE.md](NOTICE.md) lists every dataset with its publisher and licence.
`web/data/sources.json` has the address and vintage of each one, and the site shows them in the Almanac.

## Licence

The code is MIT-licensed, original copyright Andrej Karpathy (see [LICENSE](LICENSE)). Changes in this fork are
copyright Mateusz Bochyński, under the same licence.

The licence covers code only:

- The data belong to their publishers and are used under their terms (see [NOTICE.md](NOTICE.md)).
- The fields taken from the UNESCO World Heritage List and the Wikipedia quotations in `web/data/places_wiki.json`
  are under CC BY-SA 4.0.
- The fonts in `web/fonts/` are under the SIL Open Font License 1.1.
- The company logos in `web/data/logos/` and the club logos in `web/data/club_logos/` remain the copyright and the
  trademarks of their owners. Those taken from an owner's website are shown without a licence, only to identify the
  company or the club. Those taken from Wikimedia Commons keep the licence of their file, which the data records with
  its author; some are CC BY-SA 4.0 or CC BY 4.0, scaled and saved as PNG. No logo is under the MIT licence, and each
  is removed on the owner's request: open an issue or contact the author via
  [mateuszbochynski.com](https://mateuszbochynski.com).

The look is inspired by turn-based 4X strategy games. All glyphs, icons and textures are drawn in code. This project
is not affiliated with or endorsed by any game publisher.

## Author

Mateusz Bochyński ([mateuszbochynski.com](https://mateuszbochynski.com)), Founder & Creator of [Proposition Studio](https://propositionstudio.com).
