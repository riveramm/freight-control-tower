"""Generate 90 days of sample freight data for four Florida distribution centers
and load it into data/freight.db (SQLite), with CSV copies in data/.

All carriers, loads and figures are simulated. Carrier names are sample labels.
A fixed seed makes every run produce the same data.

Run:  python scripts/generate_data.py
"""

from __future__ import annotations

import csv
import random
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

random.seed(427)

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
AS_OF = datetime(2026, 11, 5, 18, 0)          # "now" for the dashboard
START = AS_OF - timedelta(days=90)
STORM = (datetime(2026, 9, 28), datetime(2026, 10, 4, 23, 59))   # late-September storm week
FMT = "%Y-%m-%d %H:%M"
FREE_MINUTES = 120                            # detention starts after 2 hours of free time
DETENTION_PER_HOUR = 75.0

DCS = [
    ("ORL", "Orlando DC", "Orlando", "FL"),
    ("LAK", "Lakeland DC", "Lakeland", "FL"),
    ("JAX", "Jacksonville DC", "Jacksonville", "FL"),
    ("TPA", "Tampa DC", "Tampa", "FL"),
]

# carrier_id, sample name, mode, contract rate per mile, on-time skill, tender reject rate, share of loads
CARRIERS = [
    ("C01", "FTL Carrier 1", "FTL", 2.45, 0.95, 0.04, 0.21),
    ("C02", "FTL Carrier 2", "FTL", 2.30, 0.88, 0.14, 0.22),
    ("C03", "FTL Carrier 3", "FTL", 2.55, 0.96, 0.03, 0.24),
    ("C04", "FTL Carrier 4", "FTL", 2.20, 0.85, 0.18, 0.20),
    ("C05", "LTL Carrier 1", "LTL", 3.10, 0.89, 0.05, 0.10),
    ("C06", "Intermodal Carrier 1", "IMDL", 1.85, 0.80, 0.06, 0.03),
]

# origin city, state, miles to each DC, relative volume
ORIGINS = [
    ("Laredo", "TX", {"ORL": 1180, "LAK": 1150, "JAX": 1110, "TPA": 1120}, 3),
    ("Atlanta", "GA", {"ORL": 440, "LAK": 470, "JAX": 345, "TPA": 455}, 5),
    ("Savannah", "GA", {"ORL": 280, "LAK": 320, "JAX": 140, "TPA": 345}, 6),
    ("Charlotte", "NC", {"ORL": 525, "LAK": 565, "JAX": 380, "TPA": 580}, 3),
    ("Memphis", "TN", {"ORL": 770, "LAK": 780, "JAX": 680, "TPA": 740}, 2),
    ("Miami", "FL", {"ORL": 235, "LAK": 210, "JAX": 350, "TPA": 280}, 4),
    ("Dallas", "TX", {"ORL": 1110, "LAK": 1080, "JAX": 1000, "TPA": 1050}, 2),
]

SKUS = [
    ("10-4471", "Bottled water 24pk", "Beverage", 4.10),
    ("10-5520", "Sports drink 12pk", "Beverage", 7.80),
    ("22-0918", "Paper towels 6 roll", "Household", 6.25),
    ("22-1340", "Laundry detergent", "Household", 9.40),
    ("31-2207", "Canned soup case", "Grocery", 11.20),
    ("45-0950", "Flashlight 2pk", "Seasonal", 12.50),
    ("52-1188", "Pet food 30lb", "Pet", 28.00),
    ("60-0420", "Batteries AA 24pk", "Seasonal", 14.80),
]

# a few planned shortages: storm-prep items selling over forecast
SHORT = {  # (dc, sku): (on hand, daily demand, inbound units, days until inbound)
    ("LAK", "45-0950"): (610, 240, 2400, 6),
    ("TPA", "60-0420"): (420, 165, 1500, 4),
    ("ORL", "10-4471"): (1050, 350, 3500, 5),
    ("JAX", "52-1188"): (690, 230, 1800, 7),
}


def pick_carrier(mode_ok=("FTL", "LTL", "IMDL")):
    pool = [c for c in CARRIERS if c[2] in mode_ok]
    return random.choices(pool, weights=[c[6] for c in pool])[0]


def transit_hours(miles: int, mode: str) -> float:
    speed = {"FTL": 45, "LTL": 32, "IMDL": 28}[mode]
    return miles / speed + 2


def main() -> None:
    DATA.mkdir(exist_ok=True)
    lanes, lane_ids = [], {}
    for o_city, o_state, miles, _ in ORIGINS:
        for dc_id, *_ in DCS:
            lid = f"L{len(lanes) + 1:02d}"
            lanes.append({"lane_id": lid, "origin_city": o_city, "origin_state": o_state,
                          "dest_dc_id": dc_id, "miles": miles[dc_id]})
            lane_ids[(o_city, dc_id)] = lid
    lane_by_id = {l["lane_id"]: l for l in lanes}

    loads, events = [], []
    n = 0
    day = START
    while day < AS_OF + timedelta(days=2):
        for _ in range(random.randint(10, 15)):
            o = random.choices(ORIGINS, weights=[x[3] for x in ORIGINS])[0]
            dc_id = random.choice(DCS)[0]
            lane = lane_by_id[lane_ids[(o[0], dc_id)]]
            carrier = pick_carrier()
            mode = carrier[2]
            pickup = day.replace(hour=random.randint(5, 18), minute=random.choice([0, 15, 30, 45]))
            planned = pickup + timedelta(hours=round(transit_hours(lane["miles"], mode)))
            rejections = sum(random.random() < carrier[5] for _ in range(2))
            sku = random.choice(SKUS)
            units = random.randint(600, 2200)
            n += 1
            load = {
                "load_id": f"LD{46000 + n}", "po_number": f"PO{880000 + n}", "lane_id": lane["lane_id"],
                "carrier_id": carrier[0], "mode": mode, "sku": sku[0], "units": units,
                "pallets": max(1, units // 60), "pickup_ts": pickup.strftime(FMT),
                "planned_delivery_ts": planned.strftime(FMT), "actual_delivery_ts": None,
                "status": "Scheduled", "tender_rejections": rejections, "detention_minutes": 0,
                "freight_value": round(units * sku[3] * random.uniform(1.6, 2.4), 2),
                "linehaul_cost": round(lane["miles"] * carrier[3] * (0.4 if mode == "LTL" else 1.0)
                                       * random.uniform(0.97, 1.05), 2),
                "detention_cost": 0.0, "weather_flag": 0,
            }
            storm = STORM[0] <= planned <= STORM[1] and lane["origin_state"] in ("GA", "FL")
            load["weather_flag"] = int(storm)
            on_time_chance = carrier[4] - (0.30 if storm else 0)
            if pickup > AS_OF:
                pass                                   # still scheduled
            elif planned > AS_OF:
                load["status"] = "In Transit"
            else:
                late = random.random() > on_time_chance
                delay_min = random.randint(75, 900) if late else random.randint(-90, 55)
                actual = planned + timedelta(minutes=delay_min)
                if actual > AS_OF:
                    load["status"] = "In Transit"
                else:
                    load["status"] = "Delivered"
                    load["actual_delivery_ts"] = actual.strftime(FMT)
                    if random.random() < 0.18:
                        wait = random.randint(FREE_MINUTES + 10, 330)
                        load["detention_minutes"] = wait
                        load["detention_cost"] = round((wait - FREE_MINUTES) / 60 * DETENTION_PER_HOUR, 2)
            loads.append(load)

            def ev(ts, kind, detail):
                if ts <= AS_OF:
                    events.append({"load_id": load["load_id"], "event_ts": ts.strftime(FMT),
                                   "event_type": kind, "detail": detail})
            tender_ts = pickup - timedelta(hours=random.randint(8, 30))
            for r in range(rejections):
                ev(tender_ts + timedelta(minutes=10 * r), "Tender rejected", "Previous carrier declined")
            ev(tender_ts + timedelta(minutes=10 * rejections + 5), "Tender accepted", carrier[1])
            ev(pickup, "Picked up", f"{lane['origin_city']}, {lane['origin_state']}")
            if load["status"] == "Delivered":
                act = datetime.strptime(load["actual_delivery_ts"], FMT)
                ev(act, "Delivered", "On time" if act <= planned + timedelta(hours=1) else "Late")
                if load["detention_minutes"]:
                    ev(act, "Detention started", f"Dock wait {load['detention_minutes']} min")
        day += timedelta(days=1)

    # a few in-transit loads are running late right now
    in_transit = [l for l in loads if l["status"] == "In Transit"]
    for l in random.sample(in_transit, min(3, len(in_transit))):
        hrs = round(random.uniform(2.5, 11.5), 1)
        events.append({"load_id": l["load_id"], "event_ts": (AS_OF - timedelta(minutes=random.randint(5, 40))).strftime(FMT),
                       "event_type": "ETA updated", "detail": f"+{hrs}h vs plan"})
    events.sort(key=lambda e: e["event_ts"])
    for i, e in enumerate(events, 1):
        e["event_id"] = i

    inventory = []
    for dc_id, *_ in DCS:
        for sku, *_ in SKUS:
            if (dc_id, sku) in SHORT:
                on_hand, demand, inbound, days = SHORT[(dc_id, sku)]
            else:
                demand = random.randint(80, 420)
                on_hand = int(demand * random.uniform(9.0, 24.0))
                inbound = demand * random.randint(5, 10)
                days = random.randint(2, 9)
            inventory.append({"snapshot_date": AS_OF.strftime("%Y-%m-%d"), "dc_id": dc_id, "sku": sku,
                              "on_hand_units": on_hand, "avg_daily_demand": demand, "inbound_units": inbound,
                              "inbound_eta": (AS_OF + timedelta(days=days)).strftime("%Y-%m-%d")})

    tables = {
        "dcs": [dict(zip(["dc_id", "dc_name", "city", "state"], d)) for d in DCS],
        "carriers": [dict(zip(["carrier_id", "carrier_name", "mode", "contract_rate_per_mile"], c[:4])) for c in CARRIERS],
        "lanes": lanes,
        "skus": [dict(zip(["sku", "description", "category", "unit_cost"], s)) for s in SKUS],
        "loads": loads,
        "load_events": [{k: e[k] for k in ("event_id", "load_id", "event_ts", "event_type", "detail")} for e in events],
        "inventory": inventory,
    }
    db = DATA / "freight.db"
    db.unlink(missing_ok=True)
    con = sqlite3.connect(db)
    con.executescript((ROOT / "sql" / "01_schema.sql").read_text())
    for name, rows in tables.items():
        cols = list(rows[0])
        con.executemany(f"INSERT INTO {name} ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                        [tuple(r[c] for c in cols) for r in rows])
        with open(DATA / f"{name}.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            w.writerows(rows)
    con.commit()
    con.close()
    print({k: len(v) for k, v in tables.items()})


if __name__ == "__main__":
    main()
