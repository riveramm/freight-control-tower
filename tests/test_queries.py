import sqlite3
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import generate_data  # noqa: E402
from run_queries import run_all  # noqa: E402


@pytest.fixture(scope="module")
def results():
    generate_data.main()
    return run_all()


@pytest.fixture(scope="module")
def loads():
    con = sqlite3.connect(ROOT / "data" / "freight.db")
    df = pd.read_sql_query("SELECT * FROM loads", con, parse_dates=["planned_delivery_ts", "actual_delivery_ts"])
    con.close()
    return df


def test_all_ten_queries_return_rows(results):
    assert len(results) == 10
    assert all(len(df) > 0 for df in results.values())


def test_delivered_loads_have_a_delivery_time(loads):
    delivered = loads[loads.status == "Delivered"]
    assert delivered["actual_delivery_ts"].notna().all()
    assert loads[loads.status != "Delivered"]["actual_delivery_ts"].isna().all()


def test_on_time_rule_matches_pandas(results, loads):
    d = loads[loads.status == "Delivered"]
    on_time = d["actual_delivery_ts"] <= d["planned_delivery_ts"] + pd.Timedelta(hours=1)
    card = results["carrier_scorecard"]
    sql_rate = (card["otd_pct"] * card["loads"]).sum() / card["loads"].sum()
    assert sql_rate == pytest.approx(100 * on_time.mean(), abs=0.1)
    assert card["loads"].sum() == len(d)


def test_storm_week_is_worse(results):
    w = results["weather_impact"].set_index("period")["otd_pct"]
    assert w["Storm week"] < w["Normal"]


def test_inventory_risk_only_lists_real_gaps(results):
    r = results["inventory_risk"]
    assert (r["days_of_cover"] < r["days_to_inbound"]).all() and (r["days_of_cover"] < 7).all()


def test_risk_scores_run_0_to_100(results):
    s = results["risk_queue"]["score"]
    assert s.max() == 100 and s.min() >= 0
