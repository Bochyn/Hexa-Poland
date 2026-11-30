from __future__ import annotations

import json
import re
from pathlib import Path

from ..core.paths import INTERIM, WEB_DATA
from ..core.store import load_interim_payload, write_web

REQUIRES = ["pl_mf_jst", "pl_mf_klasyfikacja", "pl_mf_cit", "pl_mf_wl", "pl_sp_spolki", "cities.json"]
PRODUCES = ["finance.json"]

YEAR = 2025
N_POWIATY = 380
TOP_DIVISIONS = 3
TOP_COMPANIES = 3
SOURCES = ["pl_mf_jst", "pl_mf_klasyfikacja", "pl_mf_cit", "pl_mf_wl", "pl_sp_spolki"]
RULE_SOURCE = {
    "source": "pl_mf_jst", "netting": "pl_mf_jst", "capital": "pl_mf_jst", "tax_shares": "pl_mf_jst", "debt": "pl_mf_jst",
    "divisions": "pl_mf_klasyfikacja", "per_capita": "pl_gus_ludnosc", "units": "pl_mf_jst",
    "cit_source": "pl_mf_cit", "cit_seat": "pl_mf_wl", "cit_scope": "pl_mf_cit", "cit_groups": "pl_mf_cit",
    "cit_persons": "pl_mf_cit", "cit_state": "pl_sp_spolki", "cit_meaning": "pl_mf_cit", "cit_progress": "pl_mf_wl",
}
CAPTION = ("Largest companies with a registered seat in the powiat, by CIT due to the state budget, nationwide (tax year 2025)",
           "Największe firmy z siedzibą w powiecie według podatku CIT należnego budżetowi państwa, z całej Polski "
           "(rok podatkowy 2025)")
EMPTY = ("No taxpayer with revenue above EUR 50 million was placed in this powiat; a few seats could not be placed (see the rule on seats)",
         "Żaden podatnik z przychodem powyżej 50 mln euro nie został przypisany do tego powiatu; kilku siedzib nie udało się "
         "ustalić (zob. zasadę o siedzibie)")
ZERO = ("The taxpayers with revenue above EUR 50 million placed in this powiat had zero CIT due",
        "Podatnicy z przychodem powyżej 50 mln euro przypisani do tego powiatu nie mieli podatku CIT do zapłaty")
STATE_LABEL = ("direct State Treasury shareholding", "bezpośredni udział Skarbu Państwa")
BANNED_CAPTION = ("budżetu powiatu", "powiat's budget", "prywat", "private")
RANK_FIELDS = ("income", "spending", "debt", "pit_share", "cit_share", "capital_share")
PER_CAPITA_FIELDS = ("income", "spending", "debt", "pit_share", "cit_share")


def _g(v: float | None) -> int | None:
    return None if v is None else round(v * 100)


def _add(*vals):
    have = [v for v in vals if v is not None]
    return sum(have) if have else None


def _sub(a, b):
    return None if a is None else a - (b or 0)


def _zl(g: int | None) -> int | None:
    return None if g is None else round(g / 100)


def total_of(county: dict | None, gminas: dict | None) -> dict:
    blocks = [b for b in (county, gminas) if b]
    out = {}
    for k in ("income", "spending", "capital_spending", "pit_share", "cit_share", "debt", "transfers_in", "transfers_out"):
        out[k] = _add(*(_g(b.get(k)) for b in blocks))
    div: dict[str, int] = {}
    for b in blocks:
        for code, v in (b.get("divisions") or {}).items():
            if v is not None:
                div[code] = div.get(code, 0) + _g(v)
    out["divisions"] = div
    out["income_gross"], out["spending_gross"] = out["income"], out["spending"]
    out["income"] = _sub(out["income"], out["transfers_in"])
    out["spending"] = _sub(out["spending"], out["transfers_out"])
    return out


def top_divisions(div: dict[str, int], gross: int | None, n: int = TOP_DIVISIONS) -> list[dict]:
    rows = sorted(div.items(), key=lambda kv: (-kv[1], kv[0]))[:n]
    return [{"code": c, "amount": _zl(v), "share": round(v / gross, 4) if gross else None} for c, v in rows]


def rank_desc(values: dict[str, float | None]) -> dict[str, int | None]:
    have = sorted((k for k, v in values.items() if v is not None), key=lambda k: (-values[k], k))
    out = {k: None for k in values}
    out.update({k: i + 1 for i, k in enumerate(have)})
    return out


def valid_nip(nip: str) -> bool:
    if not re.fullmatch(r"\d{10}", nip):
        return False
    w = (6, 5, 7, 2, 3, 4, 5, 6, 7)
    c = sum(int(d) * k for d, k in zip(nip, w)) % 11
    return c != 10 and c == int(nip[9])


def taxpayers_by_nip(rows: list[dict]) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for r in rows:
        if r.get("person_name"):
            continue
        e = out.setdefault(r["nip"], {"name": r["name"], "tax_due": None})
        if r.get("tax_due") is not None:
            e["tax_due"] = (e["tax_due"] or 0) + r["tax_due"]
    return out


def max_pending_tax(tp: dict[str, dict], entities: dict, not_found) -> float | None:
    nf = set(not_found)
    left = [e["tax_due"] for n, e in tp.items() if n not in entities and n not in nf and valid_nip(n) and (e["tax_due"] or 0) > 0]
    return max(left) if left else None


def select_companies(tp: dict[str, dict], entities: dict, state: set[str], powiat_ids, done: bool,
                     pending_max: float | None) -> dict[str, dict | None]:
    ids = set(powiat_ids)
    pos: dict[str, list] = {}
    zero: set[str] = set()
    for nip, ent in entities.items():
        t, e = ent.get("teryt_powiat"), tp.get(nip)
        if t not in ids or e is None:
            continue
        if (e["tax_due"] or 0) > 0:
            pos.setdefault(t, []).append((nip, e))
        else:
            zero.add(t)
    out: dict[str, dict | None] = {t: None for t in ids}
    for t in ids:
        rows = sorted(pos.get(t, []), key=lambda r: (-r[1]["tax_due"], r[0]))[:TOP_COMPANIES]
        if not rows and t not in zero:
            continue
        third = rows[2][1]["tax_due"] if len(rows) == TOP_COMPANIES else None
        out[t] = {"companies": [{"nip": n, "name": e["name"], "tax_due": e["tax_due"], "state": n in state} for n, e in rows],
                  "complete": done or pending_max is None or (third is not None and third > pending_max)}
    return out


def cit_accounting(rows: list[dict], groups: list[dict], entities: dict, not_found) -> dict[str, float]:
    nf = set(not_found)
    parts = {"placed": 0.0, "unplaced": 0.0, "not_found": 0.0, "invalid": 0.0, "pending": 0.0, "persons": 0.0, "groups": 0.0}
    per_nip: dict[str, float] = {}
    for r in rows:
        if r.get("person_name"):
            parts["persons"] += max(r.get("tax_due") or 0, 0)
        else:
            per_nip[r["nip"]] = per_nip.get(r["nip"], 0) + (r.get("tax_due") or 0)
    for nip, tax in per_nip.items():
        if tax <= 0:
            continue
        ent = entities.get(nip)
        part = ("invalid" if not valid_nip(nip) else "not_found" if nip in nf else "pending" if ent is None else
                "placed" if ent.get("teryt_powiat") else "unplaced")
        parts[part] += tax
    parts["groups"] = sum(max(g.get("tax_due") or 0, 0) for g in groups)
    parts["total"] = sum(max(r.get("tax_due") or 0, 0) for r in rows) + parts["groups"]
    return parts


def _pln(x: float, lang: str) -> str:
    if x >= 1e9:
        return _bn(x, lang)
    s = f"{x / 1e6:.1f}"
    return s.replace(".", ",") + " mln zł" if lang == "pl" else s + " m zł"


def cit_rules(cit: dict, wl: dict, spolki: dict, pending_max: float | None) -> list[dict]:
    d = cit["data"]
    m = re.search(r"stan (\d+)\.(\d+)\.(\d{4})", cit["vintage"])
    asof_en, asof_pl = (f"{int(m[1])} {MONTHS_EN[int(m[2]) - 1]} {m[3]}", f"{int(m[1])} {MONTHS_PL[int(m[2]) - 1]} {m[3]}") if m else ("", "")
    w = wl["data"]
    prog, ents = w["progress"], w["entities"]
    date = w["date_param"]
    n_tp, n_pos = len(d["taxpayers"]), sum(1 for r in d["taxpayers"] if (r.get("tax_due") or 0) > 0)
    dup = len(d["taxpayers"]) - len({r["nip"] for r in d["taxpayers"]})
    unres = sum(1 for e in ents.values() if not e.get("teryt_powiat"))
    n_foreign = sum(1 for e in ents.values() if e.get("reason") == "seat outside Poland")
    n_unres = unres - n_foreign
    nf = len(w["not_found"])
    n_name = sum(1 for e in ents.values() if e.get("method") == "name")
    n_geo = sum(1 for e in ents.values() if e.get("method") == "geocoder")
    n_place = sum(1 for e in ents.values() if e.get("method") == "geocoder_place")
    groups = d["groups"]
    g_n, g_tax = len(groups), sum(g.get("tax_due") or 0 for g in groups)
    persons = sum(1 for r in d["taxpayers"] if r.get("person_name"))
    sp_date = re.search(r"stan (\d{4})-(\d\d)-(\d\d)", spolki["vintage"])
    sp_en = f"{int(sp_date[3])} {MONTHS_EN[int(sp_date[2]) - 1]} {sp_date[1]}" if sp_date else ""
    sp_pl = f"{int(sp_date[3])} {MONTHS_PL[int(sp_date[2]) - 1]} {sp_date[1]}" if sp_date else ""
    pending = prog["nips_total"] - prog["nips_done"]
    done = prog["batches_done"] >= prog["batches_total"] and not prog.get("geocode_pending")
    if done:
        prog_en = (f"The seat lookup is finished: all {prog['nips_total']} taxpayers sent to the register have an answer, so every "
                   f"list is final.")
        prog_pl = (f"Wyszukiwanie siedzib jest zakończone: wszyscy {prog['nips_total']} podatnicy wysłani do rejestru mają "
                   f"odpowiedź, więc każda lista jest ostateczna.")
    else:
        if pending_max is not None:
            tail_en = f" The largest tax among them is {_pln(pending_max, 'en')}"
            tail_pl = f" Największy podatek wśród nich to {_pln(pending_max, 'pl')}"
            tail_en += ", so a powiat whose third company pays more than that has a final list and any other list may still gain companies."
            tail_pl += ", więc powiat, którego trzecia firma płaci więcej, ma listę ostateczną, a każda inna może jeszcze zyskać firmy."
        else:
            tail_en, tail_pl = " None of them has positive tax.", " Żaden z nich nie ma dodatniego podatku."
        prog_en = (f"The seat lookup is still under way ({prog['batches_done']} of {prog['batches_total']} batches): {prog['nips_done']} of "
                   f"{prog['nips_total']} taxpayers are answered and {pending} are not yet placed.{tail_en}")
        prog_pl = (f"Wyszukiwanie siedzib trwa (partie {prog['batches_done']} z {prog['batches_total']}): odpowiedź mają "
                   f"{prog['nips_done']} z {prog['nips_total']} podatników, a {pending} nie ma jeszcze ustalonej siedziby.{tail_pl}")
    en = [
        ("cit_source", f"Source: the Ministry of Finance publication of individual CIT data under art. 27b of the CIT act, tax year "
         f"2025, state of {asof_en}: taxpayers whose revenue exceeded EUR 50 million ({n_tp} rows, {n_pos} with positive tax due). "
         f"The tax is the tax due to the state budget for the whole year as published. {dup} NIPs are published twice (two short "
         f"tax years); their tax is summed."),
        ("cit_seat", f"Seat: the address in the Ministry of Finance VAT taxpayer register, queried on {date} (the registered seat, or "
         f"the place of business when the register gives no seat). The post town is matched to a town; the other addresses are "
         f"looked up in the national address service ({n_name} placed by the town name, {n_geo} by the address service); "
         f"when the service has no address point, the village name alone is looked up and used if it exists in one gmina only "
         f"({n_place} placed so). {n_foreign + n_unres + nf} taxpayers are left out: {n_foreign} with a seat outside Poland, "
         f"{n_unres} whose address could not be placed (no point, or a name that exists in several gminas) and {nf} NIPs the "
         f"register does not know."),
        ("cit_scope", "Only taxpayers with positive tax due are listed. The seat is the head office, so a bank or a chain counts in "
         "the powiat of its head office, not where it has branches or shops."),
        ("cit_groups", f"Tax capital groups are left out: the file names {g_n} groups with a combined tax of {_pln(g_tax, 'en')} but "
         f"no representing company and no address."),
        ("cit_persons", f"{persons} taxpayers whose name is a partnership carrying the name of a natural person are left out, "
         f"as a person's name is not shown."),
        ("cit_state", f"The mark \"{STATE_LABEL[0]}\" comes from the list of companies with State Treasury shareholding kept by "
         f"the Prokuratoria Generalna, state of {sp_en} (CC BY 4.0). Subsidiaries of such companies are not marked."),
        ("cit_meaning", "The figure is the company's national CIT due to the state budget. It is not money of the powiat and not "
         "an income of its local governments."),
        ("cit_progress", prog_en),
    ]
    pl = {
        "cit_source": f"Źródło: publikacja Ministerstwa Finansów z indywidualnymi danymi podatników CIT na podstawie art. 27b "
        f"ustawy o CIT, rok podatkowy 2025, stan na {asof_pl}: podatnicy z przychodem powyżej 50 mln euro ({n_tp} wierszy, "
        f"{n_pos} z dodatnim podatkiem należnym). Podatek to podatek należny budżetowi państwa za cały rok, tak jak go "
        f"opublikowano. {dup} numerów NIP występuje dwa razy (dwa krótkie lata podatkowe); ich podatek jest zsumowany.",
        "cit_seat": f"Siedziba: adres z rejestru podatników VAT Ministerstwa Finansów, sprawdzony {date} (siedziba, a gdy "
        f"rejestr jej nie podaje, miejsce prowadzenia działalności). Poczta z adresu jest dopasowana do miejscowości; "
        f"pozostałe adresy sprawdzono w krajowej usłudze adresowej ({n_name} ustalono po nazwie miejscowości, {n_geo} "
        f"w usłudze adresowej); gdy usługa nie ma punktu adresowego, sprawdzana jest sama nazwa wsi i używana, jeśli "
        f"istnieje tylko w jednej gminie (tak ustalono {n_place}). Pominięto {n_foreign + n_unres + nf} podatników: "
        f"{n_foreign} z siedzibą poza Polską, {n_unres} z adresem, którego nie dało się ustalić (brak punktu albo "
        f"nazwa występuje w kilku gminach) i {nf} numerów NIP nieznanych rejestrowi.",
        "cit_scope": "Na liście są tylko podatnicy z dodatnim podatkiem należnym. Siedziba to centrala, więc bank albo sieć "
        "liczy się w powiecie centrali, a nie tam, gdzie ma oddziały lub sklepy.",
        "cit_groups": f"Podatkowe grupy kapitałowe pominięto: plik wymienia {g_n} grup z łącznym podatkiem {_pln(g_tax, 'pl')}, "
        f"ale nie wskazuje spółki reprezentującej ani adresu.",
        "cit_persons": f"Pominięto {persons} podatników, których nazwa to spółka osobowa z nazwiskiem osoby fizycznej, bo "
        f"nazwiska osoby fizycznej nie pokazujemy.",
        "cit_state": f"Oznaczenie „{STATE_LABEL[1]}” pochodzi z wykazu spółek z udziałem Skarbu Państwa prowadzonego przez "
        f"Prokuratorię Generalną, stan na {sp_pl} (CC BY 4.0). Spółek zależnych od takich spółek nie oznaczono.",
        "cit_meaning": "Kwota to krajowy podatek CIT firmy należny budżetowi państwa. Nie są to pieniądze powiatu ani dochód "
        "jego samorządów.",
        "cit_progress": prog_pl,
    }
    return [{"id": k, "text": t, "text_pl": pl[k], "source_id": RULE_SOURCE.get(k)} for k, t in en]


MONTHS_EN = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
MONTHS_PL = ["stycznia", "lutego", "marca", "kwietnia", "maja", "czerwca", "lipca", "sierpnia", "września", "października",
             "listopada", "grudnia"]


def _bn(x: float, lang: str) -> str:
    s = f"{x / 1e9:.2f}"
    return s.replace(".", ",") + " mld zł" if lang == "pl" else s + " bn zł"


def rules(nat: dict, population_date: str) -> list[dict]:
    inc, spe = nat["income"], nat["spending"]
    t_in, t_out = nat["transfers_in"], nat["transfers_out"]
    pct = f"{t_in / inc * 100:.2f}"
    en = [
        ("source", "Source: the 2025 budget reports of local governments (Ministry of Finance, Rb-27S incomes, Rb-28S "
         "expenditures, Rb-Z debt), executed figures. A powiat's figures are its powiat budget plus the budgets of its "
         "gminas; a city with powiat rights reports once, as one budget. Voivodeship budgets and associations of local "
         "governments are left out."),
        ("netting", f"Transfers between local governments (paragraphs 2310, 2320, 6610, 6620) are income for the receiver and "
         f"spending for the payer, so a sum over several budgets counts them twice. Income is net of the transfers received "
         f"and spending net of the transfers paid. The gross figures are before netting. Nationally the "
         f"transfers are {_bn(t_in, 'en')} received and {_bn(t_out, 'en')} paid, {pct}% of income. A transfer from or "
         f"to another powiat, a voivodeship or an association is only half inside a powiat's sum, so a powiat's net figure "
         f"can still hold part of one."),
        ("capital", "Capital share = investment spending (paragraphs 6xx) / gross spending, both before netting, because the "
         "capital transfers (6610, 6620) cannot be separated from the other transfers."),
        ("tax_shares", "The PIT and CIT shares are the powiat's and its gminas' shares in personal and corporate income tax "
         "(paragraphs 0010 and 0020). They are part of income, not the tax the residents or companies of the powiat "
         "paid."),
        ("debt", "Debt = total liabilities on 31 December 2025 (Rb-Z) of the powiat and its gminas."),
        ("divisions", "Divisions are the divisions of the budget classification (dział) summed over the powiat and its "
         "gminas; the three biggest by spending are shown, with their share of gross spending. Transfers are not netted "
         "inside divisions."),
        ("per_capita", f"Per resident = amount / population of the powiat as the site shows it ({population_date}), whole "
         "PLN. The budgets are for 2025 and the population is later, so the figures are approximate."),
        ("ranks", f"Ranks run 1 to {N_POWIATY} over the powiats by the per-resident value (capital share by the share); 1 "
         "is the highest, ties are ordered by powiat code."),
        ("units", "Amounts are in whole PLN, rounded to the nearest złoty with halves to the even złoty (sums are made in grosze and rounded once, so the sum over powiats can "
         "differ from the national total by under half a PLN per powiat). A figure with no rows is left empty, never shown as 0."),
    ]
    pl = {
        "source": "Źródło: sprawozdania budżetowe jednostek samorządu terytorialnego za 2025 rok (Ministerstwo Finansów, "
        "Rb-27S dochody, Rb-28S wydatki, Rb-Z zadłużenie), dane wykonane. Liczby powiatu to jego budżet i budżety "
        "gmin w nim; miasto na prawach powiatu składa jedno sprawozdanie, jeden budżet. Budżety województw i związki "
        "jednostek samorządu pominięto.",
        "netting": f"Transfery między jednostkami samorządu (paragrafy 2310, 2320, 6610, 6620) są dochodem odbiorcy i "
        f"wydatkiem płatnika, więc suma kilku budżetów liczy je dwa razy. Dochody są pomniejszone o otrzymane transfery, "
        f"a wydatki o wypłacone. Kwoty brutto są przed pomniejszeniem. W skali kraju transfery to "
        f"{_bn(t_in, 'pl')} otrzymanych i {_bn(t_out, 'pl')} wypłaconych, {pct.replace('.', ',')}% dochodów. Transfer od "
        f"albo do innego powiatu, województwa lub związku jest w sumie powiatu tylko z jednej strony, więc część może "
        f"w niej zostać.",
        "capital": "Udział inwestycji = wydatki majątkowe (paragrafy 6xx) / wydatki brutto, oba przed pomniejszeniem, bo "
        "transferów majątkowych (6610, 6620) nie da się oddzielić od pozostałych transferów.",
        "tax_shares": "Udziały w PIT i CIT to udziały powiatu i jego gmin w podatku dochodowym od osób fizycznych "
        "i prawnych (paragrafy 0010 i 0020). Są częścią dochodów, nie podatkiem zapłaconym przez mieszkańców ani firmy "
        "powiatu.",
        "debt": "Zadłużenie = zobowiązania ogółem na 31 grudnia 2025 (Rb-Z) powiatu i jego gmin.",
        "divisions": "Działy to działy klasyfikacji budżetowej zsumowane dla powiatu i jego gmin; pokazano trzy największe "
        "według wydatków, z ich udziałem w wydatkach brutto. Transfery nie są pomniejszane wewnątrz działów.",
        "per_capita": f"Na mieszkańca = kwota / liczba ludności powiatu, jaką pokazuje serwis ({population_date}), w pełnych "
        "złotych. Budżety są za 2025 rok, a ludność z późniejszej daty, więc liczby są przybliżone.",
        "ranks": f"Rangi od 1 do {N_POWIATY} wśród powiatów według wartości na mieszkańca (udział inwestycji według "
        "udziału); 1 to najwyższa, remisy porządkuje kod powiatu.",
        "units": "Kwoty w pełnych złotych, zaokrąglone do najbliższego złotego, a połówki do parzystego złotego (sumy liczone w groszach i zaokrąglone raz, więc suma po powiatach może się "
        "różnić od kwoty krajowej o mniej niż pół złotego na powiat). Wielkość bez wierszy zostaje pusta, nigdy 0.",
    }
    return [{"id": k, "text": t, "text_pl": pl[k], "source_id": RULE_SOURCE.get(k)} for k, t in en]


def build_entries(powiaty: dict, population: dict[str, int | None]) -> dict:
    cities: dict[str, dict] = {}
    raws: dict[str, dict] = {}
    for t in sorted(powiaty):
        p = powiaty[t]
        tot = total_of(p["county"], p["gminas"])
        pop = population.get(t)
        gross = tot["spending_gross"]
        cap = round(tot["capital_spending"] / gross, 4) if tot["capital_spending"] is not None and gross else None
        raw = {k: (tot[k] / 100 / pop if tot[k] is not None and pop else None) for k in PER_CAPITA_FIELDS}
        raw["capital_share"] = (tot["capital_spending"] / gross
                                          if tot["capital_spending"] is not None and gross else None)
        raws[t] = raw
        pc = {k: (None if raw[k] is None else round(raw[k])) for k in PER_CAPITA_FIELDS}
        county = None
        if not p["city"] and p["county"]:
            c = p["county"]
            county = {k: _zl(_g(c.get(k))) for k in ("income", "spending", "debt")}
        cities[t] = {
            "population": pop, "city": p["city"],
            "total": {
                "income": _zl(tot["income"]), "spending": _zl(tot["spending"]), "capital_share": cap,
                "debt": _zl(tot["debt"]), "pit_share": _zl(tot["pit_share"]), "cit_share": _zl(tot["cit_share"]),
                "income_gross": _zl(tot["income_gross"]), "spending_gross": _zl(tot["spending_gross"]),
                "per_capita": pc, "rank": {},
            },
            "county": county,
            "divisions": top_divisions(tot["divisions"], gross),
            "cit": None,
        }
    for f in RANK_FIELDS:
        vals = {t: raws[t][f] for t in cities}
        for t, r in rank_desc(vals).items():
            cities[t]["total"]["rank"][f] = r
    return cities


def build() -> None:
    payload = load_interim_payload("pl_mf_jst")
    d = payload["data"]
    pop_rows = json.loads((WEB_DATA / "cities.json").read_text())
    population = {c["id"]: c["population"] for c in pop_rows if c.get("tier") == "city"}
    ludnosc = load_interim_payload("pl_gus_ludnosc")["data"]["population_date"]
    inc = d["national"]["included"]
    nat_pop = sum(v for v in population.values() if v)
    cities = build_entries(d["powiaty"], population)
    cit, wl, sp, kl = (load_interim_payload(n) for n in ("pl_mf_cit", "pl_mf_wl", "pl_sp_spolki", "pl_mf_klasyfikacja"))
    tp = taxpayers_by_nip(cit["data"]["taxpayers"])
    ents, prog = wl["data"]["entities"], wl["data"]["progress"]
    done = prog["batches_done"] >= prog["batches_total"] and not prog.get("geocode_pending")
    pmax = max_pending_tax(tp, ents, wl["data"]["not_found"])
    state = {c["nip"] for c in sp["data"]["companies"]}
    for t, v in select_companies(tp, ents, state, cities, done, pmax).items():
        cities[t]["cit"] = v
    n_placed = sum(1 for n, e in ents.items() if e.get("teryt_powiat") and n in tp)
    div_pl, div_en = kl["data"]["divisions"], kl["data"]["divisions_en"]
    divisions = {c: {"name": div_en[c], "name_pl": div_pl[c]} for c in sorted(div_pl)}
    gross_in, gross_out = _g(inc["income"]), _g(inc["spending"])
    net_in, net_out = _sub(gross_in, _g(inc["transfers_in"])), _sub(gross_out, _g(inc["transfers_out"]))
    nat = {
        "income": _zl(net_in), "spending": _zl(net_out), "income_gross": _zl(gross_in), "spending_gross": _zl(gross_out),
        "capital_spending": round(inc["capital_spending"]), "debt": round(inc["debt"]),
        "pit_share": round(inc["pit_share"]), "cit_share": round(inc["cit_share"]),
        "transfers_in": round(inc["transfers_in"]), "transfers_out": round(inc["transfers_out"]),
        "capital_share": round(inc["capital_spending"] / inc["spending"], 4),
        "population": nat_pop, "n_powiaty": len(cities), "n_gminas": d["national"]["n_gminas"],
    }
    nat["per_capita"] = {k: round(nat[k] / nat_pop) for k in PER_CAPITA_FIELDS}
    write_web("finance.json", {
        "version": 1, "vintage": payload["vintage"], "year": YEAR, "sources": SOURCES,
        "rules": rules({"income": inc["income"], "spending": inc["spending"], "transfers_in": inc["transfers_in"],
                        "transfers_out": inc["transfers_out"]}, ludnosc)
        + cit_rules(cit, wl, sp, pmax),
        "national": nat,
        "divisions": divisions,
        "cit": {
            "caption": CAPTION[0], "caption_pl": CAPTION[1], "empty": EMPTY[0], "empty_pl": EMPTY[1],
            "zero": ZERO[0], "zero_pl": ZERO[1], "state_label": STATE_LABEL[0], "state_label_pl": STATE_LABEL[1],
            "progress": {"batches_total": prog["batches_total"], "batches_done": prog["batches_done"],
                         "nips_total": prog["nips_total"], "nips_placed": n_placed,
                         "nips_pending": prog["nips_total"] - prog["nips_done"],
                         "max_pending_tax": pmax, "complete": done},
        },
        "cities": cities,
    })


def check(web_dir: Path) -> list[tuple[str, str]]:
    path = Path(web_dir) / "finance.json"
    if not path.exists():
        return [("NOTE", "finance.json not built (run: build finance --deps)")]
    doc = json.loads(path.read_text())
    out = []
    for k in ("version", "vintage", "year", "sources", "rules", "national", "divisions", "cit", "cities"):
        if k not in doc:
            out.append(("FAIL", f"finance.json lacks '{k}'"))
    if out:
        return out
    bad_rules = [r.get("id") for r in doc["rules"] if not (r.get("text") or "").strip() or not (r.get("text_pl") or "").strip()]
    if not doc["rules"] or bad_rules:
        out.append(("FAIL", f"finance.json rules without text or text_pl: {bad_rules or 'no rules'}"))
    cities = doc["cities"]
    if len(cities) != N_POWIATY:
        out.append(("FAIL", f"finance.json has {len(cities)} powiats (expected {N_POWIATY})"))
    cpath = Path(web_dir) / "cities.json"
    if cpath.exists():
        ids = {c["id"] for c in json.loads(cpath.read_text()) if c.get("tier") == "city"}
        if ids != set(cities):
            out.append(("FAIL", "finance.json powiat ids differ from the cities of cities.json"))
    neg, nopc, norank, nocounty = [], [], [], []
    for t, e in cities.items():
        tot = e["total"]
        if any((tot.get(k) or 0) < 0 for k in ("income", "spending", "income_gross", "spending_gross", "debt")):
            neg.append(t)
        if e["population"] and any(tot[k] is not None and tot["per_capita"].get(k) is None for k in PER_CAPITA_FIELDS):
            nopc.append(t)
        if any(tot["rank"].get(f) is None for f in RANK_FIELDS if tot["per_capita"].get(f, tot.get(f)) is not None):
            norank.append(t)
        if e["city"] != (e["county"] is None):
            nocounty.append(t)
    for what, bad in (("negative amounts", neg), ("missing per-resident figures", nopc), ("missing ranks", norank),
                      ("a starostwo line that does not match the city flag", nocounty)):
        if bad:
            out.append(("FAIL", f"finance.json: {what} in {len(bad)} powiats, e.g. {bad[:3]}"))
    out += _check_cit(doc, Path(web_dir))
    gross = sum(e["total"]["income_gross"] or 0 for e in cities.values())
    want = doc["national"]["income_gross"]
    if abs(gross - want) > len(cities):
        out.append(("FAIL", f"finance.json: income_gross over powiats is {gross}, national {want}"))
    if not out:
        out.append(("PASS", f"finance.json: {len(cities)} powiats, income {doc['national']['income'] / 1e9:.1f} bn zł, "
                            f"spending {doc['national']['spending'] / 1e9:.1f} bn zł, debt {doc['national']['debt'] / 1e9:.1f} bn zł"))
    size = path.stat().st_size
    if size > 400_000:
        out.append(("WARN", f"finance.json is {size / 1e3:.0f} kB (eager files should stay small)"))
    return out


def _check_cit(doc: dict, web_dir: Path) -> list[tuple[str, str]]:
    out = []
    block = doc["cit"]
    for k in ("caption", "empty", "zero", "state_label"):
        for sfx in ("", "_pl"):
            if not (block.get(k + sfx) or "").strip():
                out.append(("FAIL", f"finance.json cit.{k}{sfx} is missing"))
    for k, v in block.items():
        if k.startswith("caption") and isinstance(v, str) and any(b in v.lower() for b in BANNED_CAPTION):
            out.append(("FAIL", f"finance.json cit.{k} says the company pays the powiat or uses a banned word"))
    for k in ("state_label", "state_label_pl"):
        if any(b in (block.get(k) or "").lower() for b in ("prywat", "private")):
            out.append(("FAIL", f"finance.json cit.{k} uses a banned word"))
    ids = {r.get("id") for r in doc["rules"]}
    miss = [i for i in ("cit_source", "cit_seat", "cit_groups", "cit_persons", "cit_state", "cit_meaning", "cit_progress") if i not in ids]
    if miss:
        out.append(("FAIL", f"finance.json lacks cit rules {miss}"))
    cit_file = INTERIM / "pl_mf_cit.json"
    names, persons, file_tax = {}, set(), {}
    if not cit_file.exists():
        out.append(("NOTE", "data/interim/pl_mf_cit.json missing: company names and person-name checks skipped (run: uv run --frozen python -m pipeline all)"))
    else:
        cit_data = json.loads(cit_file.read_text())["data"]
        for r in cit_data["taxpayers"]:
            names.setdefault(r["nip"], set()).add(r["name"])
            if not r.get("person_name"):
                file_tax[r["nip"]] = file_tax.get(r["nip"], 0) + (r.get("tax_due") or 0)
            if r.get("person_name"):
                persons.add(r["nip"])
    bad = []
    for t, e in doc["cities"].items():
        c = e.get("cit")
        if c is None:
            continue
        rows = c["companies"]
        taxes = [r["tax_due"] for r in rows]
        if len(rows) > TOP_COMPANIES or taxes != sorted(taxes, reverse=True) or any((x or 0) <= 0 for x in taxes):
            bad.append((t, "size, order or tax"))
        if not isinstance(c.get("complete"), bool):
            bad.append((t, "complete flag"))
        for r in rows:
            if names and r["name"] not in names.get(r["nip"], ()):
                bad.append((t, f"name of {r['nip']} not as published"))
            if r["nip"] in persons:
                bad.append((t, f"{r['nip']} carries a person's name"))
            if file_tax and abs(r["tax_due"] - file_tax.get(r["nip"], -1)) > 0.005:
                bad.append((t, f"tax of {r['nip']} differs from the MF file"))
    if bad:
        out.append(("FAIL", f"finance.json cit: {len(bad)} problems, e.g. {bad[:3]}"))
    wl_file = INTERIM / "pl_mf_wl.json"
    if cit_file.exists() and wl_file.exists():
        w = json.loads(wl_file.read_text())["data"]
        a = cit_accounting(cit_data["taxpayers"], cit_data["groups"], w["entities"], w["not_found"])
        parts = sum(v for k, v in a.items() if k != "total")
        if abs(parts - a["total"]) > 0.5:
            out.append(("FAIL", f"finance.json cit: tax of the parts ({parts:.0f}) differs from the MF file total ({a['total']:.0f})"))
    return out
