# Freight Control Tower (SQL + Python)

**Sample data, learning project.** All carriers, loads and figures are simulated, and carrier names are sample labels.

![Weekly on-time delivery](reports/weekly_on_time.png)

## The question
Across four Florida distribution centers, which loads, lanes and carriers need attention right now, and what is driving late deliveries, detention and stock-outs?

## The data
`scripts/generate_data.py` builds 90 days of freight (August 7 to November 5, 2026) with a fixed seed, so every run gives the same data:

- **4 distribution centers** (Orlando, Lakeland, Jacksonville, Tampa), **28 lanes** from 7 origins, **6 carriers** (full truckload, LTL and intermodal)
- **1,146 loads** with pickup, planned and actual delivery, tender rejections, detention, freight value and linehaul cost
- **3,798 load events** (tendered, picked up, delivered, detention, ETA updates)
- **an inventory snapshot** for 8 SKUs at each distribution center, with daily demand and the next inbound

The data goes into a SQLite database (`data/freight.db`) using `sql/01_schema.sql`, with CSV copies of every table in `data/`.

**Business rule:** a load is on time if it's delivered no more than 60 minutes after plan. Detention starts after 2 hours of free time.

## What I built
Ten named SQL queries in `sql/02_kpi_queries.sql`, using CTEs, joins, subqueries, `EXISTS`, `UNION ALL` and date math:

| Query | What it answers |
|---|---|
| `kpi_snapshot` | Freight value in motion, active loads, on-time % for the last 7 days |
| `weekly_otd` | On-time % by week |
| `carrier_scorecard` | Each carrier's loads, on-time %, tender acceptance, hours late and cost per mile |
| `worst_lanes` | The five lanes with the lowest on-time rate (20+ loads) |
| `detention_by_dc` | Detention loads, wait time and cost by DC, last 30 days |
| `inventory_risk` | SKUs that run out before the next inbound arrives |
| `open_exceptions` | Running late, tender rejected and stock-out risk, with dollars at risk |
| `risk_queue` | Every open exception ranked by dollars at risk, scored 0 to 100 |
| `weather_impact` | On-time % in the storm week against the rest of the period |
| `recent_events` | The latest 40 events for a live feed |

`scripts/run_queries.py` runs them all and writes `data/results.json` and [`reports/query_results.md`](reports/query_results.md). Power BI measures that use the same on-time rule are in `powerbi/measures.dax`.

## What I found (sample data)
- **On-time delivery was 90.1% over 90 days,** but it fell to **52% during the late-September storm week** on Georgia and Florida lanes, against 93% the rest of the time.
- **The best carrier is also among the most reliable at accepting loads.** FTL Carrier 3 delivered 95% on time and accepted 93% of tenders. FTL Carriers 2 and 4 accepted only 76% to 79%, so they caused more re-tendering.
- **The weakest lane is Charlotte to Orlando** at 77% on time.
- **Detention cost about $9,000 across the four DCs in the last 30 days,** spread fairly evenly, which points to dock scheduling rather than one problem site.
- **Four SKUs will run out before their next inbound,** led by flashlights at Lakeland (2.5 days of cover, inbound in 6 days), so storm-prep items need a faster reorder.

A load that's both running late and was re-tendered appears in the risk queue once for each problem.

![Carrier scorecard](reports/carrier_scorecard.png)

## Run it
```bash
pip install -r requirements.txt
python scripts/generate_data.py
python scripts/run_queries.py
python scripts/make_charts.py   # redraws the charts
pytest
```

## Tools
SQL (SQLite), Python (pandas, pytest), Power BI (DAX)

## Copyright
© 2026 Melanie Rivera. All rights reserved. Shared as a portfolio for viewing. Please don't copy, reuse or redistribute this work without permission.
