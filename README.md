# EIN temp. closure

Eindhoven Airport (EIN) is closed from **1 February to 18 July 2027** for runway works. This project shows where its flights are expected to move (Weeze NRN, Maastricht MST, Charleroi CRL, Cologne/Bonn CGN, Münster/Osnabrück FMO), what does not move, how many seats (both directions) move with the flights, and how much longer the drive to the new airport is.

Status: work in progress. Data as of **8 Dec 2026**. Schedules are not airline statements and may change.

## Layout
- `index.html` – the page (GitHub Pages)
- `data/` – aggregated data only
- `scripts/` – data build scripts
- `mockups/` – earlier design mock-ups
- `archive/` – earlier versions of the page with their data, e.g. [`archive/2026-11-30/`](https://alzhukov.github.io/ein-temp-closure/archive/2026-11-30/)

## Method (short)
Built from public information: EIN routes in a normal winter week (18–24 Jan 2027) and summer week (2–8 Aug 2027), compared with the same airlines' flights from neighbouring airports during the closure, checked against airline and airport announcements and published schedules. Seats use each airline's fleet-average seats per aircraft; the EIN side is scaled to CBS departures for the same dates in 2026. Only aggregated counts are published. Driving times: OSRM on OpenStreetMap data, no traffic.

## Licence
Code: MIT. Data: CC BY 4.0. Map data © OpenStreetMap contributors.
