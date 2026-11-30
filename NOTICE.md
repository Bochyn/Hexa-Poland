# Notice

## Provenance

Hexa Poland is made by Mateusz Bochyński (https://mateuszbochynski.com), Founder & Creator of Proposition Studio
(https://propositionstudio.com). The repository started on 2026-11-27 as an unmodified import of usaciv by Andrej Karpathy
(https://karpathy.ai/usaciv), released under the MIT licence, copyright (c) 2026 Andrej Karpathy. The licence text is
in `LICENSE`. The engine, the art system and the architecture come from that project.

## Changes in this fork

The pipeline targets Poland: a country configuration, a parametrised Albers projection, TERYT code helpers and Polish
sources in `pipeline/sources/`. The builders produce the hex map, powiat cities and towns, gmina lenses, infrastructure,
resources, citizens, districts, traffic routes, military sites, wonders and hazards from them. The US sources and
builders were removed. The browser reads the projection from `world.json`, draws the map in its own Arctic Navy look
and has a Polish and English text layer.

## Data attributions

The licence of the code does not cover the data. Each dataset stays with its publisher. `web/data/sources.json` lists
every source with its address, vintage and licence, and the app shows that list in the Almanac.

- GUGiK: PRG (State Boundary Register), BDOO 2026 (rivers, lakes, national and voivodeship roads, rail, military
  training grounds `OT_KUPW_A`), PRNG and the address geocoder. Free for any use (GUGiK open data);
  credit GUGiK.
- GUS (Statistics Poland): population on 30 June 2026, working residents by PKD section, registered unemployment,
  median wage by place of residence, airports and seaports 2025, NSP 2021 census tables, forest cover by
  voivodeship, average farm size by powiat (Agricultural Census 2020), and the DBW and BDL databases. CC BY 4.0.
- GUS: the list of powiats and their seats (2022), and national park visitors from "Ochrona środowiska 2025". Public
  information, reused with the source cited.
- CORINE Land Cover 2018 (CLC18_PL). GIOŚ and IGiK. The data were processed: the polygons are rasterised and
  summarised per hex. Credit required by GIOŚ: "Projekt Corine Land Cover 2018 w Polsce został zrealizowany przez
  Instytut Geodezji i Kartografii i sfinansowany ze środków Unii Europejskiej. Wyniki projektu zostały pozyskane ze
  strony internetowej Głównego Inspektoratu Ochrony Środowiska clc.gios.gov.pl."
- Eurostat: functional urban areas (LAU 2025, NUTS 2024) and rail goods transport between NUTS-2 regions
  (tran_r_rago). Eurostat reuse policy, CC BY 4.0.
- Eurostat GISCO: ports 2013. Eurostat/GISCO reuse policy, free reuse with attribution.
- GDDKiA: General Traffic Measurement (GPR) 2025 on national roads. Public sector information.
- PIG-PIB: MIDAS active mining areas and the mineral deposit balance 2025 (Bilans zasobów złóż kopalin). CC BY 4.0.
- European Commission, Joint Research Centre: JRC Open Power Plants Database. CC BY 4.0.
- European Commission, CORDIS: Horizon Europe project data. CC BY 4.0.
- URE: map of renewable energy installations. Public sector information.
- KG PSP, published on dane.gov.pl: fire-service interventions by gmina. CC BY 4.0.
- IMGW-PIB: archive of hydrological warnings. CC BY 4.0.
- Ministry of National Defence: garrisons from Dziennik Ustaw 2025 poz. 934 (a legal act); military airfields,
  landing sites, WOT units and veterans per powiat from dane.gov.pl (CC0).
- GDOŚ: outlines of the national parks and the physico-geographical mesoregions. Open data of the Polish public
  administration.
- NID (National Institute of Cultural Heritage): register of Pomniki Historii. Open data of the Polish public
  administration.
- UNESCO World Heritage Centre: World Heritage List (whc001). CC BY-SA 4.0. The fields that `web/data/wonders.json`
  takes from this list (names, inscription years, categories and positions of the UNESCO entries and of the memorial
  site) are shared under the same licence.
- Ministry of Science and Higher Education: the IDUB second-edition announcement (open data of the Polish public
  administration) and the RAD-on register of institutions (reuse terms not published).
- POT (Polish Tourism Organisation): attendance at tourist attractions in 2024. A public report with no licence
  stated; single figures are quoted with the source.
- Ministry of Finance: 2025 budget reports of local governments (Rb-27S, Rb-28S, Rb-Z), the budget classification
  (division names from Dz.U. 2022 poz. 513) and the 2025 data of the largest corporate income tax payers (art. 27b of
  the CIT act). Public sector information; the figures were processed by Hexa Poland.
- Ministry of Finance and KAS: the VAT taxpayer register (white list), used to find the registered seat of each CIT
  taxpayer. Public sector information.
- Prokuratoria Generalna RP, published on dane.gov.pl: the list of companies with a State Treasury share. CC BY 4.0.
- Wikidata: identifiers, article titles and official websites of the mapped places, and sports clubs with their venues and the venues' capacity. CC0.
- Organisers of six top leagues (Ekstraklasa, PlusLiga, ORLEN Basket Liga, ORLEN Superliga, PGE Ekstraliga, TAURON Hokej Liga): the names of the clubs of the season, as published on their sites; no other content is taken.
- Wikipedia: the first sentence of the introduction of the Polish and English article about a mapped place, quoted
  in `web/data/places_wiki.json`. Text under CC BY-SA 4.0; the authors are the article's contributors. Each quotation
  keeps its article title and a link to the quoted revision (oldid), and the file is shared under the same licence.
  `web/data/places.json` holds no Wikipedia text and stays under the licence of the rest of the data.
- OurAirports: airport list. Public domain.
- ETOPO 2022, 15 arc-second relief, read at every 2nd sample (30 arc-seconds). NOAA NCEI. Public domain.
- Natural Earth 1:50m. Public domain.

## Company logos

`web/data/logos/` holds the logos shown next to the published CIT figures of the companies on the powiat lists. Each
logo remains the copyright and the trademark of its owner. A logo taken from a company's own website is shown without
a licence from the owner, only to identify the company. No logo is covered by the MIT licence, and each is removed on
the owner's request (open an issue at https://github.com/Bochyn/Hexa-Poland/issues or contact the author via
https://mateuszbochynski.com).
`web/data/logos.json` records where every file comes from: Wikidata (CC0) for the link to a logo, Wikimedia Commons
under the licence stated for each file, or the company's own website.

## Club logos

`web/data/club_logos/` holds the logos shown next to the names of the sports clubs in the Places tab of a powiat. Each
logo remains the copyright and the trademark of its club. A logo taken from a club's own website is shown without a
licence from the club, only to identify it. No logo is covered by the MIT licence, and each is removed on the owner's
request (open an issue at https://github.com/Bochyn/Hexa-Poland/issues or contact the author via
https://mateuszbochynski.com).
`web/data/club_logos.json` records where every file comes from: Wikidata (CC0) for the link to a logo, Wikimedia
Commons under the licence stated for each file, or the club's own website.

A logo taken from Wikimedia Commons, here and among the company logos, keeps the licence of its file: the data file
records the licence, the author and the address of the file's page. The site prints them under the list of clubs and
beside a company on its powiat page; on the map a company's logo links to the page of its file, and the title of that
link names the author and the licence of a file under a Creative Commons licence.
Files under CC BY-SA 4.0 (https://creativecommons.org/licenses/by-sa/4.0/) or CC BY 4.0
(https://creativecommons.org/licenses/by/4.0/) were changed: each was scaled, a white background touching its border
was made transparent, and it was saved as PNG.

## Fonts

`web/fonts/` holds three font families as woff2 files, each under the SIL Open Font License 1.1. The licence texts
are next to the files.

- Source Sans 3: copyright Adobe, with Reserved Font Name "Source".
- Crimson Pro: copyright The Crimson Pro Project Authors.
- Alegreya SC: copyright The Alegreya Project Authors.
