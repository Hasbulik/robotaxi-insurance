"""Read the Waymo Safety Impact hub downloads into the tables the models use.

CSV1  rider-only (RO) miles per location, cumulative to the release date
CSV2  one row per crash, with its NHTSA SGO report ID and outcome flags
CSV3  Waymo counts and rates vs human benchmarks, by outcome and location
CSV4  human benchmark crashes and miles by S2 map cell (used for one ratio only)
"""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pandas as pd

# CSV3 "Benchmark Comparison" rows used for each outcome. The plain names are the
# dynamic benchmarks: human rates re-weighted to the streets where Waymo drives.
CSV3_OUTCOMES = {
    "police_reported": "Police-reported",
    "any_injury": "Any-injury-reported",
    "airbag": "Any Airbag Deployment",
    "serious_injury": "Suspected Serious Injury+",
}

CSV2_FLAGS = {
    "in_transport": "Is NHTSA Reportable In-Transport",
    "under_1mph": "Is NHTSA Reportable In-Transport Delta-V Less than 1 MPH",
    "police_reported": "Is Police-Reported",
    "any_injury": "Is Any-Injury-Reported",
    "airbag": "Is Any Vehicle Airbag Deployment",
    "serious_injury": "Is Suspected Serious Injury+",
}


def hub_rates(csv3: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """One row per market and outcome: Waymo events and miles, human benchmark rate and 95% CI."""
    names = cfg["hub_markets"]
    d = csv3[(csv3["Grouping Type"] == "All Crashes")
             & csv3["Benchmark Comparison"].isin(CSV3_OUTCOMES.values())
             & csv3["County Name"].isin(names)].copy()
    inv = {v: k for k, v in CSV3_OUTCOMES.items()}
    out = pd.DataFrame({
        "market": d["County Name"].map(names),
        "outcome": d["Benchmark Comparison"].map(inv),
        "waymo_events": d["Waymo Count"].astype(int),
        # Miles are implied by count / rate; zero-count rows fall back to CSV1.
        "waymo_miles": np.where(d["Waymo IPMM"] > 0, d["Waymo Count"] / d["Waymo IPMM"] * 1e6, np.nan),
        "human_rate_pmm": d["Benchmark IPMM"],
        "human_ci_low": d["Benchmark IPMM CI Lower"],
        "human_ci_high": d["Benchmark IPMM CI Upper"],
        "hub_waymo_ci_low": d["Waymo IPMM CI Lower"],
        "hub_waymo_ci_high": d["Waymo IPMM CI Upper"],
    })
    return out.reset_index(drop=True)


def attach_miles(rates: pd.DataFrame, csv1: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    miles = csv1.assign(market=csv1["County Name"].map(cfg["hub_markets"])).dropna(subset=["market"])
    m = dict(zip(miles["market"], miles["Waymo RO Miles (Millions)"] * 1e6))
    rates = rates.copy()
    rates["csv1_miles"] = rates["market"].map(m)
    rates["waymo_miles"] = rates["waymo_miles"].fillna(rates["csv1_miles"])
    return rates


def read_csv1(path: Path) -> pd.DataFrame:
    # Older files use \r line endings.
    text = Path(path).read_text().replace("\r\n", "\n").replace("\r", "\n")
    from io import StringIO
    return pd.read_csv(StringIO(text))


def miles_history(history_dir: Path, cfg: dict) -> pd.DataFrame:
    """Cumulative RO miles by market at each release, from files named csv1_YYYYMM.csv."""
    rows = []
    for f in sorted(Path(history_dir).glob("csv1_*.csv")):
        end = pd.Timestamp(re.search(r"(\d{6})", f.name).group(1) + "01") + pd.offsets.MonthEnd(0)
        d = read_csv1(f)
        mapping = {**cfg["hub_markets"], **cfg["csv1_history_names"]}
        for r in d.itertuples(index=False):
            market = mapping.get(str(r[0]).strip())
            if market and market != "All":
                rows.append({"market": market, "data_through": end, "cum_miles": float(r[1]) * 1e6})
    return pd.DataFrame(rows).sort_values(["market", "data_through"]).reset_index(drop=True)


def miles_by_period(history: pd.DataFrame) -> pd.DataFrame:
    """Difference cumulative miles into periods between releases.

    A market's first appearance covers everything from launch, with no known start,
    so it is flagged `launch_period` and left out of the time-trend model.
    """
    rows = []
    for market, g in history.groupby("market"):
        g = g.sort_values("data_through")
        prev_end, prev_cum = None, 0.0
        for r in g.itertuples(index=False):
            start = (prev_end + pd.Timedelta(days=1)) if prev_end is not None else pd.Timestamp("2020-09-01")
            rows.append({"market": market, "period_start": start, "period_end": r.data_through,
                         "miles": r.cum_miles - prev_cum, "launch_period": prev_end is None})
            prev_end, prev_cum = r.data_through, r.cum_miles
    out = pd.DataFrame(rows)
    if (out["miles"] < 0).any():
        bad = out[out["miles"] < 0]
        raise ValueError(f"cumulative miles went down between releases:\n{bad}")
    return out


def crashes(csv2: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """CSV2 crash list with a market, a month and 0/1 outcome flags."""
    county_to_market = {(c): m for m, cs in cfg["market_counties"].items() for c in cs}
    d = csv2.copy()
    d["market"] = d["County"].map(county_to_market)
    d["month"] = pd.to_datetime(d["Year Month"].astype(str) + "01", format="%Y%m%d")
    for k, col in CSV2_FLAGS.items():
        d[k] = d[col].astype(str).str.lower().eq("true").astype(int)
    d["in_transport_1mph_plus"] = d["in_transport"] * (1 - d["under_1mph"])
    return d


def crash_panel(crash_df: pd.DataFrame, periods: pd.DataFrame) -> pd.DataFrame:
    """Count crashes by outcome in each market x period cell."""
    flags = ["in_transport", "in_transport_1mph_plus", "police_reported", "any_injury", "airbag", "serious_injury"]
    rows = []
    for r in periods.itertuples(index=False):
        c = crash_df[(crash_df["market"] == r.market) & (crash_df["month"] >= r.period_start.replace(day=1))
                     & (crash_df["month"] <= r.period_end)]
        mid = r.period_start + (r.period_end - r.period_start) / 2
        rows.append({**r._asdict(), "year": mid.year + (mid.day_of_year - 0.5) / 365.25,
                     **{f: int(c[f].sum()) for f in flags}})
    return pd.DataFrame(rows)


def all_crash_multiplier(csv4: pd.DataFrame, counties: list[str] | None = None) -> float:
    """Ratio of all human crashes (incl. unreported, NHTSA 'Blincoe' basis) to police-reported crashes,
    weighted by where Waymo drives. Used to scale the police-reported benchmark for one sensitivity test."""
    d = csv4[csv4["HPMS Yearly Vehicle Miles Traveled"] > 0]
    if counties:
        d = d[d["county_name"].isin(counties)]
    d = d.assign(w=d["Benchmark Crash Count"] / d["HPMS Yearly Vehicle Miles Traveled"] * d["Waymo RO Miles"])
    s = d.groupby("Outcome")["w"].sum()
    return float(s["blincoe"] / s["police_reported"])
