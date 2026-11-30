import { SITE_URL } from "../../js/config.js";
import { badgeOf } from "../../js/ext/cityView/districts.js";

export const SHOTS = [
  { id: "title", t0: 0, t1: 3 },
  { id: "tatry", t0: 3, t1: 6 },
  { id: "warszawa", t0: 6, t1: 10 },
  { id: "lenses", t0: 10, t1: 15 },
  { id: "layers", t0: 15, t1: 20 },
  { id: "city", t0: 20, t1: 25 },
  { id: "corridors", t0: 25, t1: 28 },
  { id: "end", t0: 28, t1: 32 },
];
export const siteAddress = (url) => String(url || "").trim().replace(/^https?:\/\//i, "").replace(/\/+$/, "");

export const DURATION = SHOTS[SHOTS.length - 1].t1;

export const group = (n, sep) => String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, sep);
export const dec = (x, d, pl) => { const s = x.toFixed(d); return pl ? s.replace(".", ",") : s; };
export const bn = (v, pl) => { const n = v / 1e9; return n >= 100 ? group(n, " ") : dec(n, 1, pl); };
function plural(n, forms) {
  const a = Math.abs(Math.trunc(n));
  if (a === 1) return forms[0];
  return a % 10 >= 2 && a % 10 <= 4 && (a % 100 < 12 || a % 100 > 14) ? forms[1] : forms[2];
}
export const thousands = (v, pl) => (pl ? `${dec(v / 1000, 1, true)} tys.` : `${dec(v / 1000, 1, false)}k`);
const SHORT = { pl_etopo: "NOAA ETOPO", pl_clc: "CORINE Land Cover", pl_lesistosc: "GUS BDL" };
function srcLabel(s) {
  if (!s) return "";
  const y = /\b(19|20)\d\d\b/.exec(s.vintage || "") || /\b(19|20)\d\d\b/.exec(s.title || "");
  return SHORT[s.id] ? SHORT[s.id] + (y ? ` ${y[0]}` : "") : String(s.vintage || s.title).split(/[;(]/)[0].trim();
}

export function short(v, pl) {
  if (v >= 1e9) return pl ? `${bn(v, true)} mld` : `${bn(v, false)}bn`;
  if (v >= 1e6) return pl ? `${dec(v / 1e6, v >= 1e7 ? 1 : 2, true)} mln` : `${dec(v / 1e6, v >= 1e7 ? 1 : 2, false)}m`;
  return pl ? `${group(v / 1e3, " ")} tys.` : `${group(v / 1e3, ",")}k`;
}

export function pickCityViewCity(data) {
  const ok = (c) => {
    const b = badgeOf(data.districts, c.id);
    const spec = (data.citizens.cities[c.id]?.specialists || []).filter((s) => s.row === "work" && s.ratio >= 1.5 && s.share > 0).sort((a, b2) => b2.ratio - a.ratio)[0];
    return b?.district && spec ? { city: c, spec } : null;
  };
  const list = data.cities.filter((c) => c.tier === "city" && c.metro && !c.capital).sort((a, b) => b.population - a.population);
  for (const c of list) { const r = ok(c); if (r) return r; }
  return null;
}

export function pickCardPowiat(data) {
  const park = (data.wonders.wonders || []).find((w) => w.category === "national_park" && w.rank === 1);
  return park ? park.city : null;
}

const TXT = {
  pl: {
    title: "POLSKA", titleSub: "jako gra strategiczna. Z prawdziwych danych.",
    tatry: ["Rzeźba", "Każdy heks z danych publicznych: rzeźba, lasy, pola.", ""],
    warsaw: "Miasta", people: "mieszkańców", gdp: "PKB",
    lensesK: "Soczewki", lensesSub: "Zarobki, wykształcenie, gęstość zaludnienia i dalej.",
    layersK: "Warstwy", layersSub: "Drogi, koleje, porty, lotniska, wojsko, zabytki.",
    cardK: "Karta powiatu", card: "Znajdź swój powiat.",
    corK: "Korytarze", corUnit: "pojazdów ciężkich na dobę",
    endSub: "Każda liczba ma podane źródło.", name: "Hexa Poland",
  },
  en: {
    title: "POLAND", titleSub: "as a strategy game. From real data.",
    tatry: ["Terrain", "Every hex from public data: relief, forests, fields.", ""],
    warsaw: "Cities", people: "people", gdp: "GDP",
    lensesK: "Lenses", lensesSub: "Wages, education, population density and more.",
    layersK: "Map layers", layersSub: "Roads, rail, ports, airports, military, heritage.",
    cityK: "Powiat View", corK: "Corridors", corUnit: "heavy vehicles a day",
    endSub: "Every number has a stated source.", name: "Hexa Poland",
  },
};

export function captions(data, lang = "pl") {
  const pl = lang === "pl";
  const T = TXT[pl ? "pl" : "en"];
  const src = new Map(data.sources.map((s) => [s.id, s]));
  const byId = new Map(data.cities.map((c) => [c.id, c]));
  const out = SHOTS.map((s) => ({ ...s }));
  const set = (i, o) => Object.assign(out[i], o);

  set(0, { kicker: "", title: T.title, sub: T.titleSub, source: "" });

  set(1, {
    kicker: T.tatry[0], title: T.tatry[1], sub: "",
    source: ["pl_etopo", "pl_clc"].map((id) => srcLabel(src.get(id))).filter(Boolean).join(" · "),
  });

  const waw = data.cities.find((c) => c.name === "Warszawa" && c.metro) || data.cities.find((c) => c.capital);
  const gdpLevel = { podregion: pl ? "podregion" : "subregion", powiat: "powiat" }[waw.gdp_level] || waw.gdp_level;
  const approx = waw.gdp_estimated ? "≈ " : "";
  const money = pl ? `${approx}${bn(waw.gdp, true)} mld zł ${T.gdp}` : `${approx}PLN ${bn(waw.gdp, false)} bn ${T.gdp}`;
  const pop = pl ? `${dec(waw.population / 1e6, 2, true)} mln ${T.people}` : `${dec(waw.population / 1e6, 2, false)} million ${T.people}`;
  set(2, {
    kicker: T.warsaw, title: waw.name === "Warszawa" ? "Warszawa" : waw.name, sub: `${money} · ${pop}`,
    source: pl ? `PKB ${waw.gdp_year}, poziom: ${gdpLevel} · GUS` : `GDP ${waw.gdp_year}, level: ${gdpLevel} · GUS`,
    cityId: waw.id,
  });

  const nLens = data.lenses.lenses.length, nGmina = data.world.counties.length;
  set(3, {
    kicker: T.lensesK,
    title: pl ? `${nLens} ${plural(nLens, ["soczewka", "soczewki", "soczewek"])}. ${group(nGmina, " ")} ${plural(nGmina, ["gmina", "gminy", "gmin"])}.`
      : `${nLens} ${nLens === 1 ? "lens" : "lenses"}. ${group(nGmina, ",")} municipalities.`,
    sub: T.lensesSub, source: "",
  });

  const nPorts = data.infrastructure.ports.length, nAir = data.infrastructure.airports.length;
  const nGar = data.military.installations.filter((i) => i.kind === "garrison").length;
  const nWon = data.wonders.wonders.filter((w) => w.category !== "memorial").length;
  set(4, {
    kicker: T.layersK,
    title: pl
      ? `${nPorts} ${plural(nPorts, ["port", "porty", "portów"])} · ${nAir} ${plural(nAir, ["lotnisko", "lotniska", "lotnisk"])} · ${nGar} ${plural(nGar, ["garnizon", "garnizony", "garnizonów"])} · ${nWon} ${plural(nWon, ["cud", "cuda", "cudów"])}`
      : `${nPorts} ${nPorts === 1 ? "port" : "ports"} · ${nAir} ${nAir === 1 ? "airport" : "airports"} · ${nGar} ${nGar === 1 ? "garrison" : "garrisons"} · ${nWon} ${nWon === 1 ? "wonder" : "wonders"}`,
    sub: T.layersSub, source: "",
  });

  if (pl) {
    const nPow = data.cities.filter((c) => c.tier === "city").length;
    const nYields = data.nation.yields.length;
    const id = pickCardPowiat(data);
    set(5, {
      variant: "card", kicker: T.cardK, title: T.card,
      sub: `${nYields} ${plural(nYields, ["plon", "plony", "plonów"])} i trzy najlepsze miejsca wśród ${nPow} powiatów.`, source: "", powiatId: id,
    });
  } else {
    const pick = pickCityViewCity(data);
    const work = Object.fromEntries(data.citizens.groups.work.map((g) => [g.key, g]));
    const nat = pick && data.citizens.national.work.shares[pick.spec.key];
    const label = pick ? String(work[pick.spec.key].label) : "";
    set(5, {
      variant: "cityview", kicker: T.cityK,
      title: pick ? `1 in ${Math.round(1 / pick.spec.share)} workers in ${pick.city.name}` : "Powiat View",
      sub: pick ? `${label}${nat ? ` · Poland: 1 in ${Math.round(1 / nat)}` : ""}` : "", source: pick ? `GUS ${String(data.citizens.vintage).split(";")[0].replace(/^GUS /, "")}` : "",
      cityId: pick ? pick.city.id : null, specKey: pick ? pick.spec.key : null,
    });
  }

  const cor = new Map((data.trade.corridors || []).map((c) => [c.id, c]));
  const a4 = cor.get("A4"), a2 = cor.get("A2");
  set(6, {
    kicker: T.corK,
    title: `A4: ${thousands(a4.value, pl)} ${T.corUnit}`,
    sub: `A2: ${thousands(a2.value, pl)}`,
    source: `${srcLabel(src.get("gddkia_gpr"))}`, corridors: ["A4", "A2"],
  });

  const n = data.sources.length;
  set(7, {
    kicker: "", name: T.name, title: pl ? `${n} ${plural(n, ["źródło publiczne", "źródła publiczne", "źródeł publicznych"])}.` : `${n} public sources.`,
    sub: T.endSub, source: "", url: siteAddress(SITE_URL),
  });

  return { lang: pl ? "pl" : "en", duration: DURATION, shots: out };
}
