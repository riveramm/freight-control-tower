"""Draw the README charts from the query results.

Usage:
    python scripts/make_charts.py   (after generate_data.py)
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from run_queries import run_all  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
BLUE, ORANGE, GREY, RED = "#2f6690", "#e07a2f", "#9aa5b1", "#c0392b"


def axes(w=8, h=4.2):
    fig, ax = plt.subplots(figsize=(w, h), dpi=130)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.tick_params(labelsize=9)
    return fig, ax


def weekly_chart(w):
    fig, ax = axes(h=3.8)
    ax.plot(w["week_start"], w["otd_pct"], marker="o", color=BLUE)
    low = w["otd_pct"].idxmin()
    ax.plot(w.loc[low, "week_start"], w.loc[low, "otd_pct"], marker="o", color=RED, markersize=9)
    ax.annotate(f"Storm week: {w.loc[low, 'otd_pct']:.0f}%", (low, w.loc[low, "otd_pct"]),
                textcoords="offset points", xytext=(12, -4), fontsize=9, color=RED)
    ax.set_xticks(range(len(w)))
    ax.set_xticklabels([d[5:] for d in w["week_start"]], fontsize=8)
    ax.set_ylim(40, 100)
    ax.set_ylabel("On-time %")
    ax.set_xlabel("Week starting (month-day, 2026)")
    ax.set_title("Weekly on-time delivery", loc="left", fontsize=12, fontweight="bold")
    fig.tight_layout()
    fig.savefig(ROOT / "reports" / "weekly_on_time.png")


def carrier_chart(c):
    c = c.sort_values("otd_pct")
    fig, ax = axes()
    y = range(len(c))
    ax.barh([i + 0.2 for i in y], c["otd_pct"], height=0.4, color=BLUE, label="On-time %")
    ax.barh([i - 0.2 for i in y], c["tender_accept_pct"], height=0.4, color=GREY, label="Tender acceptance %")
    ax.set_yticks(list(y))
    ax.set_yticklabels(c["carrier_name"], fontsize=9)
    ax.set_xlim(60, 100)
    ax.set_xlabel("%")
    ax.set_title("Carrier scorecard: on time and accepting loads", loc="left", fontsize=12, fontweight="bold")
    ax.legend(fontsize=8, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=2)
    fig.tight_layout()
    fig.savefig(ROOT / "reports" / "carrier_scorecard.png")


if __name__ == "__main__":
    r = run_all()
    weekly_chart(r["weekly_otd"])
    carrier_chart(r["carrier_scorecard"])
    print("Wrote reports/weekly_on_time.png and reports/carrier_scorecard.png")
