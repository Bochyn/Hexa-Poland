# Fonts

Local copies of three typefaces from Google Fonts (downloaded 28.11.2026), served as woff2. The site does not load Google Fonts at runtime.

Subsets: `latin` and `latin-ext` (Polish letters are in `latin-ext`), plus a tiny `math` subset (U+2248 ≈, U+2264 ≤, U+2265 ≥) that the two Google Fonts subsets lack. The `math` files were fetched from the Google Fonts CSS2 API with `&text=%E2%89%A4%E2%89%A5%E2%89%88` (about 1.5 KB each) and are declared with `unicode-range: U+2248, U+2264-2265`. Alegreya SC is not used for these signs.

| Files | Typeface | Version (Google Fonts kit) | Use |
|---|---|---|---|
| `source-sans-3-latin.woff2`, `source-sans-3-latin-ext.woff2` | Source Sans 3 | v20, variable (wght 400–700) | interface |
| `crimson-pro-latin.woff2`, `crimson-pro-latin-ext.woff2` | Crimson Pro | v28, variable (wght 400–700) | titles and numbers |
| `source-sans-3-math.woff2`, `crimson-pro-math.woff2` | Source Sans 3, Crimson Pro | v20, v28 (text subset) | ≈ ≤ ≥ |
| `alegreya-sc-400-*.woff2`, `alegreya-sc-700-*.woff2` | Alegreya SC | v28, static 400 and 700 | names on banners |

License: SIL Open Font License 1.1. Full license texts: `OFL-SourceSans3.txt`, `OFL-CrimsonPro.txt`, `OFL-AlegreyaSC.txt`.
