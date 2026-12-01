export const NAMES = {
  median_wage: { pl: "Mediana płac", en: "Median wage" },
  price_m2: { pl: "Ceny mieszkań", en: "Flat prices" },
  gdp_per_capita: { pl: "PKB na mieszkańca", en: "GDP per resident" },
  unemployment: { pl: "Bezrobocie", en: "Unemployment" },
  median_age_youngest: { pl: "Mediana wieku", en: "Median age" },
  median_age_oldest: { pl: "Mediana wieku", en: "Median age" },
  higher_education: { pl: "Wyższe wykształcenie", en: "Higher education" },
  workers_science: { pl: "Pracujący w informacji i usługach profesjonalnych", en: "Information and professional-services workers" },
  workers_culture: { pl: "Pracujący w kulturze i rekreacji", en: "Culture and recreation workers" },
  workers_production: { pl: "Pracujący w przemyśle i budownictwie", en: "Industry and construction workers" },
  workers_food: { pl: "Pracujący w rolnictwie, leśnictwie i rybactwie", en: "Farm, forest and fishing workers" },
  forest_share: { pl: "Lesistość", en: "Forest cover" },
  built_up_share: { pl: "Zabudowa", en: "Built-up land" },
  farm_size: { pl: "Wielkość gospodarstw", en: "Farm size" },
  growth: { pl: "Zmiana liczby ludności", en: "Population change" },
  density: { pl: "Gęstość zaludnienia", en: "Population density" },
  commute_out: { pl: "Dojazdy do pracy poza gminę", en: "Commuting out of the gmina" },
};

export const CHROME = {
  pl: {
    siteName: "Hexa Poland",
    tagline: "Dane publiczne o Polsce na jednej interaktywnej mapie",
    home: "Strona główna",
    privacy: "Prywatność",
    index: "Powiaty",
    indexTitle: "Wszystkie powiaty Polski – 380 powiatów według województw | Hexa Poland",
    indexDescription: "Lista wszystkich 380 powiatów Polski według 16 województw: ludność, płace, budżet i ranking każdego powiatu na podstawie rejestrów publicznych i danych GUS.",
    indexLead: "380 powiatów Polski, w tym 66 miast na prawach powiatu, pogrupowanych według 16 województw.",
    openMap: "Zobacz powiat na mapie",
    facts: "Liczby",
    rank: "Miejsce w kraju",
    budget: "Budżet",
    companies: "Największe firmy z siedzibą w powiecie",
    neighbours: "Sąsiednie powiaty",
    sources: "Źródła danych",
    voivodeship: "Województwo",
    seat: "Siedziba",
    largest: "Największe miasto",
    gmina: "Największa gmina",
    cityRights: "miasto na prawach powiatu",
    otherLang: "English",
    author: "Autor",
    license: "Licencja MIT, fork projektu usaciv Andreja Karpathy'ego. Dane z rejestrów publicznych i statystyk urzędowych.",
    cardAlt: "Karta powiatu",
    estimated: "≈ szacunek",
    year: "rok",
    share: "udział",
    perResident: "na mieszkańca",
    citRules: "Zasady listy",
    indexSources: "Źródła danych",
  },
  en: {
    siteName: "Hexa Poland",
    tagline: "Poland's official data on one interactive map",
    home: "Home",
    privacy: "Privacy",
    index: "Counties",
    indexTitle: "All 380 counties (powiats) of Poland by voivodeship | Hexa Poland",
    indexDescription: "A list of all 380 counties (powiats) of Poland by 16 voivodeships: population, wages, budget and national rank of each county from public registers and official statistics.",
    indexLead: "The 380 counties (powiats) of Poland, including 66 cities with powiat rights, grouped by the 16 voivodeships.",
    openMap: "See it on the map",
    facts: "Key figures",
    rank: "Rank in Poland",
    budget: "Budget",
    companies: "Largest companies headquartered in the county",
    neighbours: "Neighbouring counties",
    sources: "Data sources",
    voivodeship: "Voivodeship",
    seat: "Seat",
    largest: "Largest town",
    gmina: "Largest gmina",
    cityRights: "city with powiat rights",
    otherLang: "Polski",
    author: "By",
    license: "MIT licence, a fork of usaciv by Andrej Karpathy. Data from public registers and official statistics.",
    cardAlt: "County card",
    estimated: "≈ estimate",
    year: "year",
    share: "share",
    perResident: "per resident",
    citRules: "How the list is made",
    indexSources: "Data sources",
  },
};

export const T = {
  pl: {
    populationLabel: "Ludność",
    populationUnit: "osób",
    gdpLabel: "PKB",
    money: { bn: "mld zł", mn: "mln zł", k: "tys. zł", one: "zł" },
    where: (name, voiv, seat, kind = "seat") => `${name} leży w województwie ${locative(voiv)}, ${{ seat: "jego siedzibą jest", largest: "jego największym miastem jest", gmina: "jego największą gminą jest gmina wiejska" }[kind]} ${seat}.`,
    whereRights: (name, voiv) => `${name} to miasto na prawach powiatu w województwie ${locative(voiv)}.`,
    voivName: (adj) => adj,
    people: (pop, ord, n) => `Mieszka tu ${pop} osób (${ord} miejsce wśród ${n} powiatów pod względem liczby ludności).`,
    rankOrd: (r) => `${r}.`,
    top: (items, n) => `Wysokie miejsca w rankingach ${n} powiatów: ${items.join("; ")}.`,
    topItem: (ord, label, est, of) => `${est ? "≈ " : ""}${ord} miejsce${of ? ` z ${of}` : ""} – ${label}`,
    medianAgeNote: "Pierwsze miejsce ma powiat o najwyższej medianie wieku.",
    low: (name, ord, n, high) => `${name}: ${ord} miejsce wśród ${n} powiatów, jedna z ${high ? "najwyższych" : "najniższych"} wartości.`,
    lowEst: (name, ord, n, high) => `${name}: ≈ ${ord} miejsce wśród ${n} powiatów (szacunek), jedna z ${high ? "najwyższych" : "najniższych"} wartości.`,
    neighbourBest: (k, label, value) => `Na tle ${k} ${k === 1 ? "sąsiedniego powiatu" : "sąsiednich powiatów"}: ${label}, ${value}.`,
    budgetLine: (year, income, perCap, ord, n) => `Dochody budżetu powiatu i jego gmin w ${year} roku wyniosły ${income}, czyli ${perCap} na mieszkańca (${ord} miejsce wśród ${n} powiatów).`,
    budgetLineRights: (year, income, perCap, ord, n) => `Dochody budżetu miasta w ${year} roku wyniosły ${income}, czyli ${perCap} na mieszkańca (${ord} miejsce wśród ${n} powiatów).`,
    financeCaption: (year, rights) => `Budżet ${year} (${rights ? "miasto na prawach powiatu" : "powiat i jego gminy"})`,
    rows: { income: "Dochody", spending: "Wydatki", debt: "Zadłużenie", capital_share: "Udział wydatków inwestycyjnych" },
    citNote: "Kwota to podatek CIT należny budżetowi państwa z całej działalności firmy, nie wpłata do budżetu powiatu.",
    lowerBound: "co najmniej: GUS nie opublikował części danych",
    neighboursRule: "Sąsiedzi są wyznaczeni z mapy heksagonalnej o oczku 5 km (powiaty, których heksy się stykają), więc granica bardzo małego powiatu może odbiegać od urzędowej.",
  },
  en: {
    populationLabel: "Population",
    populationUnit: "people",
    gdpLabel: "GDP",
    money: { bn: "bn", mn: "m", k: "thousand", one: "" },
    where: (name, voiv, seat, kind = "seat") => `${name} is a county (powiat) in ${voiv}; ${{ seat: "its seat is", largest: "its largest town is", gmina: "its largest gmina is the rural gmina of" }[kind]} ${seat}.`,
    whereRights: (name, voiv) => `${name} is a city with powiat rights (a county of its own) in ${voiv}.`,
    voivName: (adj) => `${adj.charAt(0).toLocaleUpperCase("pl")}${adj.slice(1)} Voivodeship`,
    people: (pop, ord, n) => `${pop} people live here (${ord} of ${n} counties by population).`,
    rankOrd: (r) => ordEn(r),
    top: (items, n) => `Top rankings among ${n} counties: ${items.join("; ")}.`,
    topItem: (ord, label, est, of) => `${est ? "≈ " : ""}${ord}${of ? ` of ${of}` : ""} – ${label}`,
    medianAgeNote: "First place goes to the county with the highest median age.",
    low: (name, ord, n, high) => `${name}: ${ord} of ${n} counties, one of the ${high ? "highest" : "lowest"} values.`,
    lowEst: (name, ord, n, high) => `${name}: ≈ ${ord} of ${n} counties (estimate), one of the ${high ? "highest" : "lowest"} values.`,
    neighbourBest: (k, label, value) => `Among its ${k} neighbouring ${k === 1 ? "county" : "counties"}: ${label}, ${value}.`,
    budgetLine: (year, income, perCap, ord, n) => `Income of the county and its municipalities in ${year} was ${income}, or ${perCap} per resident (${ord} of ${n} counties).`,
    budgetLineRights: (year, income, perCap, ord, n) => `Income of the city budget in ${year} was ${income}, or ${perCap} per resident (${ord} of ${n} counties).`,
    financeCaption: (year, rights) => `Budget ${year} (${rights ? "city with powiat rights" : "county and its municipalities"})`,
    rows: { income: "Income", spending: "Spending", debt: "Debt", capital_share: "Share of capital spending" },
    citNote: "The amount is the company's national CIT due to the state budget, not money paid into the county's budget.",
    lowerBound: "at least: GUS did not publish part of the data",
    neighboursRule: "Neighbours are taken from the 5 km hex map (counties whose hexes touch), so the border of a very small county can differ from the official one.",
  },
};

export function ordEn(n) {
  const m = n % 100, d = n % 10;
  return n + (m >= 11 && m <= 13 ? "th" : d === 1 ? "st" : d === 2 ? "nd" : d === 3 ? "rd" : "th");
}

export function locative(adj) {
  return adj.endsWith("kie") ? adj.slice(0, -3) + "kim" : adj;
}

const clean = (s) => s.replace(/ /g, " ");
const nm = (m) => m.baseName ?? m.name;
const fact = (m, id) => m.facts.find((f) => f.id === id);
const SEAT_WORD = { pl: { seat: "siedziba", largest: "największe miasto", gmina: "największa gmina" }, en: { seat: "seat", largest: "largest town", gmina: "largest gmina" } };
const firstFit = (variants, max = 70) => clean(variants.find((v) => clean(v).length <= max) ?? variants[variants.length - 1]);
function fit(base, extras, max = 160) {
  let s = clean(base);
  for (const e of extras) {
    if (!e) continue;
    const next = s + " " + clean(e);
    if (next.length <= max) s = next;
  }
  return s;
}
const rankText = (lang, f) => (f?.rank ? (lang === "pl" ? `${f.rank}. w Polsce` : `${ordEn(f.rank)} in Poland`) : "");
const wage = (m, lang) => {
  const f = fact(m, "median_wage");
  return f ? (lang === "pl" ? `Mediana płac: ${f.text}.` : `Median wage: ${f.text}.`) : "";
};
const budget = (m, lang) => {
  const r = m.finance?.rows.find((x) => x.id === "income");
  return r ? (lang === "pl" ? `Dochody budżetu: ${r.text}.` : `Budget income: ${r.text}.`) : "";
};

export const PATTERNS = {
  title: {
    pl: [
      (m) => firstFit([`${m.name}: ludność, płace, budżet i ranking | Hexa Poland`, `${m.name}: ludność, płace, budżet | Hexa Poland`, `${m.name}: ludność i budżet | Hexa Poland`]),
      (m) => firstFit(m.kind === "rights"
        ? [`${m.name} – miasto na prawach powiatu: dane i budżet | Hexa Poland`, `${m.name} – miasto na prawach powiatu | Hexa Poland`, `${m.name} – dane i budżet | Hexa Poland`]
        : [`${m.name} – dane, budżet, ranking | Hexa Poland`, `${m.name} – dane i budżet | Hexa Poland`]),
      (m) => firstFit([`${m.name} w liczbach – ${m.kind === "rights" ? "miasto na prawach powiatu" : "powiat"}, woj. ${m.voivodeship} | Hexa Poland`, `${m.name} w liczbach | Hexa Poland`]),
    ],
    en: [
      (m) => firstFit([`${m.name}: population, wages, budget and rank | Hexa Poland`, `${m.name}: population, wages, budget | Hexa Poland`, `${m.name}: population and budget | Hexa Poland`]),
      (m) => firstFit(m.kind === "rights"
        ? [`${m.name} – city with powiat rights: data and budget | Hexa Poland`, `${m.name} – city with powiat rights | Hexa Poland`, `${m.name} – data and budget | Hexa Poland`]
        : [`${m.name} – county data, budget and ranking | Hexa Poland`, `${m.name} – county data and budget | Hexa Poland`, `${m.name} – data and budget | Hexa Poland`]),
      (m) => firstFit([`${m.name} in numbers – ${m.voivodeship} | Hexa Poland`, `${m.name} in numbers | Hexa Poland`]),
    ],
  },
  description: {
    pl: [
      (m) => {
        const p = fact(m, "population");
        const kind = m.kind === "rights" ? "miasto na prawach powiatu" : "powiat";
        const base = `${nm(m)} (${kind}, woj. ${m.voivodeship}${m.kind === "rights" ? "" : `, ${SEAT_WORD.pl[m.seatKind ?? "seat"]}: ${m.seat}`})${p ? `: ${p.text} mieszkańców${p.rank ? `, ${p.rank}. miejsce w Polsce` : ""}` : ""}.`;
        return fit(base, [wage(m, "pl"), budget(m, "pl"), "Dane, budżet i ranking na tle 380 powiatów."]);
      },
      (m) => fit(`${nm(m)} w liczbach: ludność, płace, ceny mieszkań, bezrobocie i budżet na tle 380 powiatów Polski.`, [`Województwo ${m.voivodeship}.`, "Dane z rejestrów publicznych i GUS."]),
      (m) => fit(`Sprawdź, jak wypada ${nm(m)} wśród 380 powiatów: ranking, liczby, budżet i największe firmy.`, [wage(m, "pl"), "Mapa i dane z rejestrów publicznych."]),
    ],
    en: [
      (m) => {
        const p = fact(m, "population");
        const kind = m.kind === "rights" ? "city with powiat rights" : "county";
        const base = `${nm(m)} (${kind}, ${m.voivodeship}${m.kind === "rights" ? "" : `, ${SEAT_WORD.en[m.seatKind ?? "seat"]}: ${m.seat}`})${p ? `: population ${p.text}${p.rank ? `, ${rankText("en", p)}` : ""}` : ""}.`;
        return fit(base, [wage(m, "en"), budget(m, "en"), "Data, budget and ranking among the 380 counties."]);
      },
      (m) => fit(`${nm(m)} in numbers: population, wages, flat prices, unemployment and budget compared with the 380 counties of Poland.`, [`In ${m.voivodeship}.`, "From public registers and GUS."]),
      (m) => fit(`See how ${nm(m)} ranks among the 380 counties of Poland: figures, budget and the largest companies.`, [wage(m, "en"), "Map and data from public registers."]),
    ],
  },
};
