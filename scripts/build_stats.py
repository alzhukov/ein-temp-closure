"""Build the aggregated data behind the EIN closure page.

Inputs (local only, never published; see .gitignore)
  data/raw_capacity/ein_baseline.tsv  direct EIN departures per airline x destination:
                                      jan = week of 18-24 Jan 2027 (last normal winter week),
                                      aug = week of 2-8 Aug 2027 (first full summer week after reopening)
  data/raw_capacity/alt.tsv           flights per week at nearby airports that exist because of the closure:
                                      win = week of 15-21 Feb 2027; s14/s19/s25/s28 = weeks of 5 Apr, 10 May,
                                      21 Jun and 12 Jul 2027. "new" = the route did not fly from that airport
                                      before/after the closure; "extra" = added flights on an existing route.
  data/raw_capacity/cbs_ein.tsv       CBS StatLine 37478hvv, Eindhoven Airport, monthly flights and passengers

Outputs (aggregates only)
  data/routes.json    one row per airline x destination with its category
  data/stats.json     headline counts
  data/capacity.json  seats: what EIN would have flown vs what moves, by airline, airport and week
"""
import csv, json, collections, datetime as dt
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw_capacity"
SNAPSHOT = "2026-12-08"
CLOSE, LAST = dt.date(2027, 2, 1), dt.date(2027, 7, 18)
SUMMER = dt.date(2027, 3, 28)
# sample week -> the part of the closure it stands for
SEG = [("win", CLOSE, dt.date(2027, 3, 27)), ("s14", SUMMER, dt.date(2027, 4, 25)),
       ("s19", dt.date(2027, 4, 26), dt.date(2027, 6, 5)), ("s25", dt.date(2027, 6, 6), dt.date(2027, 7, 4)),
       ("s28", dt.date(2027, 7, 5), LAST)]

# Average seats per aircraft, weighted by each airline's 2026 fleet (short-haul only).
FLEET = {
    "Ryanair":    [(26, 180), (1, 148), (410, 189), (210, 197)],   # A320 (Lauda), 737-700, 737-800, 737-8200
    "Transavia":  [(19, 232), (33, 189)],                          # A321neo, 737-800 (Transavia NL)
    "Wizz Air":   [(12, 183), (35, 230), (71, 239)],               # A320ceo/neo, A321ceo, A321neo
    "TUI fly":    [(1, 189)],                                      # 737-800 / 737 MAX 8
    "Pegasus":    [(9, 180), (46, 186), (65, 239), (9, 189)],
    "SunExpress": [(1, 189)],
}
SEATS = {a: sum(n * s for n, s in v) / sum(n for n, s in v) for a, v in FLEET.items()}

def tsv(name):
    return list(csv.DictReader(open(RAW / name), delimiter="\t"))

base = [{**r, "jan": int(r["jan"]), "aug": int(r["aug"])} for r in tsv("ein_baseline.tsv")]
alt = []
for r in tsv("alt.tsv"):
    for k in ("win", "s14", "s19", "s25", "s28"):
        r[k] = float(r[k])
    alt.append(r)

# ---------- CBS: EIN in 2026 for the same dates ----------
cbs = {r["period"]: r for r in tsv("cbs_ein.tsv")}
def cbs_part(field, year, a, b):
    """share of monthly CBS totals between dates a..b (inclusive) of `year`"""
    tot, d = 0.0, a
    while d <= b:
        nd = (dt.date(d.year, d.month % 12 + 1, 1) if d.month < 12 else dt.date(d.year + 1, 1, 1)) - dt.timedelta(1)
        tot += float(cbs[f"{year}MM{d.month:02d}"][field]) / nd.day
        d += dt.timedelta(1)
    return tot
Y = 2026
dep_win = cbs_part("dep_flights", Y, dt.date(Y, 2, 1), dt.date(Y, 3, 27))
dep_sum = cbs_part("dep_flights", Y, dt.date(Y, 3, 28), dt.date(Y, 7, 18))
pax_total = cbs_part("pax_total", Y, dt.date(Y, 2, 1), dt.date(Y, 7, 18))
pax_dep = cbs_part("pax_dep", Y, dt.date(Y, 2, 1), dt.date(Y, 7, 18))

# ---------- baseline: EIN schedule mix scaled to CBS 2026 departures ----------
WDAYS = (SUMMER - CLOSE).days, (LAST - SUMMER).days + 1          # 55, 113
jan_tot, aug_tot = sum(r["jan"] for r in base), sum(r["aug"] for r in base)
f_win = dep_win / (jan_tot * WDAYS[0] / 7)
f_sum = dep_sum / (aug_tot * WDAYS[1] / 7)
for r in base:
    s = SEATS[r["airline"]]
    r["flights_win"] = r["jan"] * WDAYS[0] / 7 * f_win
    r["flights_sum"] = r["aug"] * WDAYS[1] / 7 * f_sum
    r["seats"] = (r["flights_win"] + r["flights_sum"]) * s

# ---------- moved capacity ----------
def seg_days(k):
    _, a, b = next(x for x in SEG if x[0] == k)
    return (b - a).days + 1
for r in alt:
    s = SEATS[r["airline"]]
    r["flights"] = {"new": 0.0, "extra": 0.0}
    for k, *_ in SEG:
        t = r["win_type"] if k == "win" else r["sum_type"]
        if t in ("new", "extra"):
            r["flights"][t] += r[k] * seg_days(k) / 7
    r["seats"] = {t: v * s for t, v in r["flights"].items()}

# ---------- route categories ----------
OWN_NEARBY = {  # where the same airline already sells the destination (Ryanair route lists, Dec 2026)
    "NRN": "AGP ALC BGY BLQ FAO FCO GRO IBZ KRK LIS MAD MAN MLA OPO PFO PMI PSA REU SKG STN SVQ TFS TIA VLC VNO ZAD ZAG",
    "CRL": "AGP ALC BDS BGY BLQ BTS CTA FAO FCO GRO IBZ KRK LIS MAD MAN MLA NAP OPO PMI PSA REU SKG SOF SVQ TFS TIA TSF VIE VLC WMI ZAD ZAG",
    "CGN": "AGP ALC BGY BLQ FAO FCO LIS MAN MLA OPO PFO PMI SOF STN SVQ TFS TIA VIE VLC ZAD",
    "FMO": "AGP ALC PMI STN ZAD"}
LABEL = {"1a": "Replaced for the whole closure", "1b": "Replaced until end of March",
         "1c": "Replaced from spring", "3": "Extra flights on an existing nearby route", "4": "No replacement"}
MON = {3: "28 Mar", 4: "late April", 5: "May", 6: "June", 7: "July"}

routes = []
for b in base:
    a, d = b["airline"], b["dest"]
    rows = [r for r in alt if r["airline"] == a and r["dest"] == d]
    def has(season, t):
        ks = ["win"] if season == "win" else ["s14", "s19", "s25", "s28"]
        return any(r[k] > 0 and (r["win_type"] if k == "win" else r["sum_type"]) == t for r in rows for k in ks)
    flies = {"win": b["jan"] > 0, "sum": b["aug"] > 0}
    new = {s: has(s, "new") for s in flies}
    cov = {s: new[s] or has(s, "extra") for s in flies}
    need = [s for s in flies if flies[s]]
    if any(new.values()):
        late = flies["sum"] and not flies["win"] and not any(
            r["s14"] > 0 and r["sum_type"] in ("new", "extra") for r in rows)
        if all(cov[s] for s in need) and not late:
            cat = "1a"
        elif cov["win"] and not cov["sum"]:
            cat = "1b"
        else:
            cat = "1c"
        via = sorted({r["origin"] for r in rows if r["sum_type"] == "new" or r["win_type"] == "new"})
    elif any(cov.values()):
        cat, via = "3", sorted({r["origin"] for r in rows})
    else:
        cat, via = "4", []
    start = None
    if cat == "1c":
        for k, a0, _ in SEG[1:]:
            if any(r[k] > 0 for r in rows):
                start = "from " + MON[a0.month] if a0 != SUMMER else "from 28 Mar"
                break
    nearby = sorted(o for o, s in OWN_NEARBY.items() if a == "Ryanair" and d in s.split() and o not in via) if cat in ("3", "4") else []
    moved = sum(r["seats"]["new"] + r["seats"]["extra"] for r in rows)
    routes.append({"airline": a, "dest": d, "cat": cat, "via": via, "label": LABEL[cat],
                   "jan_weekly": b["jan"], "aug_weekly": b["aug"], "season": "both" if all(flies.values()) else "winter" if flies["win"] else "summer",
                   "from": start, "seats_base": round(b["seats"], -2), "seats_moved": round(moved, -2),
                   "nearby_existing": nearby})

# every closure flight maps to an EIN route of the same airline
for r in alt:
    assert any(x["airline"] == r["airline"] and x["dest"] == r["dest"] for x in base), r

# ---------- headline counts ----------
dests = sorted({r["dest"] for r in routes})
def dstat(d):
    cs = {r["cat"] for r in routes if r["dest"] == d}
    for k in ("1a", "1b", "1c", "3"):
        if k in cs:
            return k
    return "4"
stats = {
    "snapshot": SNAPSHOT,
    "reference_weeks": {"winter": "2027-01-18..24", "summer": "2027-08-02..08"},
    "destinations": len(dests), "airline_routes": len(routes),
    "destinations_by_status": dict(collections.Counter(dstat(d) for d in dests)),
    "routes_by_category": dict(collections.Counter(r["cat"] for r in routes)),
    "jan_weekly_departures": jan_tot, "aug_weekly_departures": aug_tot,
    "by_airline": {a: {"routes": sum(1 for r in routes if r["airline"] == a),
                       "by_cat": dict(collections.Counter(r["cat"] for r in routes if r["airline"] == a))}
                   for a in sorted({r["airline"] for r in routes})},
}

# ---------- capacity ----------
def rnd(x, n=-3):
    return int(round(x, n))
AIRL = ["Ryanair", "Transavia", "Wizz Air", "TUI fly", "Pegasus", "SunExpress"]
by_air = []
for a in AIRL:
    bs = sum(r["seats"] for r in base if r["airline"] == a)
    nw = sum(r["seats"]["new"] for r in alt if r["airline"] == a)
    ex = sum(r["seats"]["extra"] for r in alt if r["airline"] == a)
    ap = {o: rnd(sum(r["seats"]["new"] for r in alt if r["airline"] == a and r["origin"] == o))
          for o in ("MST", "NRN", "CRL")}
    by_air.append({"airline": a, "seats_per_flight": round(SEATS[a]), "base": rnd(bs), "new": rnd(nw), "extra": rnd(ex),
                   "new_by_airport": ap})
by_ap = collections.Counter()
for r in alt:
    by_ap[r["origin"]] += r["seats"]["new"] + r["seats"]["extra"]

# weekly: EIN seats per week (CBS 2026 daily departure rate x season seat mix) vs moved seats per week
mix_win = sum(r["jan"] * SEATS[r["airline"]] for r in base) / jan_tot
mix_sum = sum(r["aug"] * SEATS[r["airline"]] for r in base) / aug_tot
weekly, d = [], CLOSE
while d <= LAST:
    days = [d + dt.timedelta(i) for i in range(7) if d + dt.timedelta(i) <= LAST]
    row = {"week": d.isoformat(), "days": len(days), "base": 0.0}
    for x in days:
        y = dt.date(Y, x.month, x.day)
        dep = cbs_part("dep_flights", Y, y, y)
        row["base"] += dep * (mix_win if x < SUMMER else mix_sum)
        k = next(s[0] for s in SEG if s[1] <= x <= s[2])
        for r in alt:
            t = r["win_type"] if k == "win" else r["sum_type"]
            if t in ("new", "extra"):
                ap = r["origin"] if r["origin"] in ("NRN", "MST", "CRL") else "OTH"
                row[ap] = row.get(ap, 0.0) + r[k] / 7 * SEATS[r["airline"]]
    weekly.append({k: (round(v) if isinstance(v, float) else v) for k, v in row.items()})
    d += dt.timedelta(7)

base_seats = sum(r["seats"] for r in base)
new_seats = sum(r["seats"]["new"] for r in alt)
extra_seats = sum(r["seats"]["extra"] for r in alt)
cap = {
    "snapshot": SNAPSHOT,
    "window": [CLOSE.isoformat(), LAST.isoformat()],
    "baseline": {"flights": rnd(dep_win + dep_sum, -1), "seats": rnd(base_seats),
                 "seats_winter": rnd(sum(r["flights_win"] * SEATS[r["airline"]] for r in base)),
                 "seats_summer": rnd(sum(r["flights_sum"] * SEATS[r["airline"]] for r in base))},
    "moved": {"seats": rnd(new_seats + extra_seats), "new": rnd(new_seats), "extra": rnd(extra_seats),
              "flights": rnd(sum(r["flights"]["new"] + r["flights"]["extra"] for r in alt), -1),
              "by_airport": {k: rnd(v) for k, v in sorted(by_ap.items(), key=lambda x: -x[1])}},
    "cbs_2026_same_dates": {"passengers_both_ways": rnd(pax_total, -4), "passengers_departing": rnd(pax_dep, -4),
                            "departing_flights": rnd(dep_win + dep_sum, -1)},
    "cbs_2025_passengers": int(cbs["2025JJ00"]["pax_total"]),
    "by_airline": by_air,
    "weekly": weekly,
    "notes": ["Seats are one-way departures from EIN or from the replacement airports; return flights double both sides.",
              "Baseline: EIN's own route mix (January week for winter, August 2027 week for summer) scaled to CBS 2026 departures for the same dates.",
              "Moved: flights at Maastricht, Weeze, Charleroi, Cologne/Bonn and Münster/Osnabrück that exist only because EIN is closed."],
}
out = ROOT / "data"
(out / "routes.json").write_text(json.dumps(routes, ensure_ascii=False, indent=1))
(out / "stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=1))
(out / "capacity.json").write_text(json.dumps(cap, ensure_ascii=False, indent=1))
print(json.dumps({k: v for k, v in cap.items() if k != "weekly"}, ensure_ascii=False, indent=1))
print(json.dumps(stats, ensure_ascii=False, indent=1))
print("scale win %.3f sum %.3f; load factor %.1f%%" % (f_win, f_sum, 100 * pax_dep / base_seats))
for w in weekly[::4]:
    print(w)
