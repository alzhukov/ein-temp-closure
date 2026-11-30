"""Build aggregated route/airline/weekly statistics for the EIN closure page.

Inputs
  data/raw_jan/jan_week_departures.tsv  - direct EIN departures 18-24 Jan 2027 (flight search, snapshot)
  CLASSIFICATION below                  - replacement category per airline x destination

Outputs (aggregates only, safe to publish)
  data/routes.json   - one row per airline x destination
  data/stats.json    - headline numbers, by airline, by airport
  data/weekly.json   - estimated replacement departures per week, 1 Feb - 18 Jul 2027
"""
import csv, json, re, collections, datetime as dt
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLOSE, REOPEN = dt.date(2027, 2, 1), dt.date(2027, 7, 19)
SUMMER = dt.date(2027, 3, 28)          # start of IATA summer schedule 2027
LAST = REOPEN - dt.timedelta(days=1)

GROUP = {"Ryanair": "Ryanair", "Malta Air": "Ryanair", "Buzz": "Ryanair", "Lauda Europe": "Ryanair",
         "transavia": "Transavia", "Wizz Air": "Wizz Air", "Wizz Air Malta": "Wizz Air",
         "Pegasus Airlines": "Pegasus"}

# category codes
#  1a  replaced for the whole closure
#  1b  replaced only until end of winter schedule (27 Mar)
#  1c  replacement starts with summer schedule, ends by reopening
#  2   alternative: starts during closure, continues after 19 Jul
#  2*  as 2, but the route already flew in summer 2026 (possible seasonal return)
#  3   no new route; extra frequencies on an existing route from a nearby airport
#  4   no replacement
CAT_LABEL = {"1a": "Replaced for the whole closure", "1b": "Replaced until end of March",
             "1c": "Replaced from late March", "2": "Alternative (continues after reopening)",
             "2*": "Alternative* (also flew summer 2026)", "3": "Extra frequencies at a nearby airport",
             "4": "No replacement"}
WINDOW = {"1a": (CLOSE, LAST), "1b": (CLOSE, SUMMER - dt.timedelta(days=1)),
          "1c": (SUMMER, LAST), "2": (SUMMER, LAST), "2*": (SUMMER, LAST)}

C = []
def add(airline, cat, items, via=""):
    for it in items.split():
        d, _, v = it.partition(":")
        C.append({"airline": airline, "dest": d, "cat": cat, "via": [x for x in (v or via).split("+") if x]})

add("Ryanair", "1b", "BGY FCO LIS MAD PSA VLC VNO", "NRN")
add("Ryanair", "3", "AGP:NRN+CRL ALC:NRN+FMO FAO:NRN OPO:NRN TFS:NRN GRO:CRL STN:CGN+FMO")
add("Ryanair", "4", "KRK SOF SVQ TIA WMI VIE BLQ TSF BDS ZAG BTS PMI CTA PFO")
add("Transavia", "1a", "ACE:NRN AGP:MST+NRN ALC:MST+NRN BCN:NRN FAO:MST+NRN LIS:NRN LPA:MST+NRN "
                       "PMI:MST RAK:NRN SVQ:MST+NRN TFS:MST+NRN VLC:MST+NRN")
add("Transavia", "4", "PRG ATH BLQ INN SZG")
add("Wizz Air", "1a", "BUD:MST EVN:CRL")
add("Wizz Air", "2*", "KTW", "MST")
add("Wizz Air", "1c", "SKP SOF VAR WAW", "MST")
add("Wizz Air", "4", "KRK OTP TIA VNO GDN BEG CLJ WRO IAS DEB")
add("TUI fly", "1a", "HRG LPA SID TFS NDR OUD", "MST")
add("Pegasus", "4", "SAW")

# Existing routes from a nearby airport found in April 2027 month checks (passenger alternative,
# not a transfer of EIN capacity).
EXISTING = collections.defaultdict(list)
for r in csv.DictReader(open(ROOT / "data/raw_replacement/month_checks.tsv"), delimiter="\t"):
    if r["month"] == "2704" and r["result"] != "none":
        EXISTING[r["dest"].upper()].append(r["origin"].upper())

# January frequencies
freq = collections.Counter()
for r in csv.DictReader(open(ROOT / "data/raw_jan/jan_week_departures.tsv"), delimiter="\t"):
    for f in r["flights"].split(";"):
        f = f.strip()
        if f:
            freq[(GROUP[re.sub(r"\s+\d\d:\d\d$", "", f)], r["dest"])] += 1

routes = []
for c in C:
    f = freq.get((c["airline"], c["dest"]))
    if f is None and c["airline"] == "TUI fly":
        f = None                      # charter; not listed on flight search
    else:
        f = f or 0
    alt = sorted(set(EXISTING.get(c["dest"], [])) - set(c["via"])) if c["cat"] == "4" else []
    routes.append({**c, "jan_weekly": f, "label": CAT_LABEL[c["cat"]], "nearby_existing": alt})

known = sum(1 for _ in freq)          # sanity: every frequency maps to a classified pair
unmapped = [k for k in freq if not any(r["airline"] == k[0] and r["dest"] == k[1] for r in routes)]
assert not unmapped, unmapped

# headline
dests = sorted({r["dest"] for r in routes})
def dest_status(d):
    cs = {r["cat"] for r in routes if r["dest"] == d}
    for k in ("1a", "1c", "2", "2*", "1b", "3"):
        if k in cs:
            return k
    return "4"
by_dest = collections.Counter(dest_status(d) for d in dests)
by_pair = collections.Counter(r["cat"] for r in routes)
by_airport = collections.Counter()
for r in routes:
    if r["cat"] in WINDOW:
        for a in r["via"]:
            by_airport[a] += 1
by_airline = {}
for a in sorted({r["airline"] for r in routes}):
    rr = [r for r in routes if r["airline"] == a]
    jan = sum(r["jan_weekly"] or 0 for r in rr)
    by_airline[a] = {"routes": len(rr), "jan_weekly": jan if any(r["jan_weekly"] is not None for r in rr) else None,
                     "by_cat": dict(collections.Counter(r["cat"] for r in rr)),
                     "replaced_jan_weekly": sum(r["jan_weekly"] or 0 for r in rr if r["cat"] in WINDOW)}

# weekly estimate: a replaced route keeps its January weekly frequency while its window is open,
# split evenly over its replacement airports.
weeks = []
d = CLOSE
while d <= LAST:
    row = {"week_start": d.isoformat(), "NRN": 0.0, "MST": 0.0, "CRL": 0.0}
    for r in routes:
        w = WINDOW.get(r["cat"])
        if not w or not r["jan_weekly"]:
            continue
        days = sum(1 for i in range(7) if w[0] <= d + dt.timedelta(i) <= w[1])
        for a in r["via"]:
            row[a] += r["jan_weekly"] * days / 7 / len(r["via"])
    weeks.append({k: (round(v, 1) if isinstance(v, float) else v) for k, v in row.items()})
    d += dt.timedelta(days=7)

jan_total = sum(freq.values())
stats = {
    "snapshot": "2026-11-27 (routes), 2026-11-30 (January frequencies)",
    "jan_week": "2027-01-18..24",
    "destinations": len(dests), "airline_routes": len(routes),
    "jan_weekly_departures": jan_total,
    "destinations_by_status": dict(by_dest), "routes_by_category": dict(by_pair),
    "replacement_routes_by_airport": dict(by_airport), "by_airline": by_airline,
    "notes": ["TUI fly charters are not listed on flight search; their frequencies are missing.",
              "Weekly series is an estimate: January frequency carried into each replacement window.",
              "Category 3 (extra frequencies) is not counted as replaced departures."],
}
out = ROOT / "data"
(out / "routes.json").write_text(json.dumps(routes, ensure_ascii=False, indent=1))
(out / "stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=1))
(out / "weekly.json").write_text(json.dumps(weeks, indent=1))
print(json.dumps(stats, ensure_ascii=False, indent=1))
print("weeks:", weeks[0], weeks[8], weeks[-1], sep="\n")
