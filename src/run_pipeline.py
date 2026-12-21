"""Run the whole analysis:  uv run python src/run_pipeline.py

Inputs in data/raw/ (see data/SOURCES.md):
  SGO-2021-01_Incident_Reports_ADS*.csv              NHTSA SGO incident reports (ADS)
  waymo_CSV1_RO_Miles_per_Location.csv               Waymo hub CSV1 (latest release)
  waymo_CSV2_Crashes_with_SGO_ID_and_Group_Membership.csv
  waymo_CSV3_Collision_Counts_and_Comparison_to_Benchmarks.csv
  waymo_CSV4_Miles_and_Benchmark_Crashes_for_Dynamic_Benchmark.csv
  waymo_csv1_history/csv1_YYYYMM.csv                 CSV1 from every past hub release
Outputs: results/*.csv, results/summary.json, figures/*.png
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

from robotaxi import (config, credibility, frequency, losscost, plots, severity,  # noqa: E402
                      sgo, waymo_hub)

CSV = {
    1: "waymo_CSV1_RO_Miles_per_Location.csv",
    2: "waymo_CSV2_Crashes_with_SGO_ID_and_Group_Membership.csv",
    3: "waymo_CSV3_Collision_Counts_and_Comparison_to_Benchmarks.csv",
    4: "waymo_CSV4_Miles_and_Benchmark_Crashes_for_Dynamic_Benchmark.csv",
}


def run(raw: Path, results: Path, figures: Path, cfg: dict) -> dict:
    results.mkdir(parents=True, exist_ok=True)
    figures.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(cfg["simulation"]["seed"])
    n_boot = cfg["simulation"]["n_boot"]
    n_full = cfg["credibility"]["full_credibility_claims"]
    summary: dict = {}

    # ---- Step 1: load the hub files --------------------------------------------------
    csv1 = waymo_hub.read_csv1(raw / CSV[1])
    csv2 = pd.read_csv(raw / CSV[2])
    csv3 = pd.read_csv(raw / CSV[3])
    csv4 = pd.read_csv(raw / CSV[4]) if (raw / CSV[4]).exists() else None
    crash_df = waymo_hub.crashes(csv2, cfg)
    summary["data"] = {"hub_crashes": len(csv2), "hub_data_through": str(crash_df["month"].max().date()),
                       "ro_million_miles_all": float(csv1.set_index("County Name").loc[
                           "All Locations (mileage blended)", "Waymo RO Miles (Millions)"])}

    # ---- Step 2: clean the NHTSA reports and check them against Waymo's crash list ----
    sgo_files = sorted(raw.glob("SGO-*ADS*.csv"))
    if sgo_files:
        sgo_raw = sgo.read_sgo_files(sgo_files)
        everyone, _ = sgo.clean_sgo(sgo_raw, cfg["markets"], operator=None)
        ent = everyone["operating_entity"].replace("", np.nan).fillna(everyone["reporting_entity"])
        ent = ent.str.replace(r"[.,]", "", regex=True).str.strip().str.upper()
        by_op = (everyone.assign(operator=ent).groupby("operator")
                 .agg(driverless_incidents=("report_id", "size"), injury=("any_injury", "sum"))
                 .sort_values("driverless_incidents", ascending=False).reset_index())
        by_op["publishes_miles"] = by_op["operator"].str.contains("WAYMO")
        by_op["z_if_all_were_claims"] = credibility.partial_credibility(by_op["driverless_incidents"], n_full)
        by_op.to_csv(results / "driverless_incidents_by_operator.csv", index=False)

        mine, audit = sgo.clean_sgo(sgo_raw, cfg["markets"], operator="waymo")
        audit.to_csv(results / "sgo_cleaning_audit.csv", index=False)
        cols = ["report_id", "version", "incident_month", "city", "state", "market", "severity",
                "any_injury", "airbag", "injury_unknown", "injury", "crash_with"]
        mine[[c for c in cols if c in mine]].to_csv(results / "waymo_driverless_incidents_sgo.csv", index=False)
        (mine[mine["market"].isna()].groupby(["state", "city"]).size().rename("incidents").reset_index()
         .sort_values("incidents", ascending=False).to_csv(results / "sgo_unmatched_cities.csv", index=False))

        hub_ids = set(csv2["SGO Report ID"].astype(str))
        my_ids = set(mine["report_id"].astype(str))
        window = mine["incident_month"] <= crash_df["month"].max()
        my_in_window = set(mine.loc[window, "report_id"].astype(str))
        both = hub_ids & my_in_window
        recon = {
            "hub_crashes": len(hub_ids), "my_driverless_incidents_in_window": len(my_in_window),
            "in_both": len(both), "only_in_hub": len(hub_ids - my_ids), "only_mine": len(my_in_window - hub_ids),
            "share_of_hub_found": len(both) / len(hub_ids),
        }
        # Injury flag agreement on the matched crashes
        m = mine[mine["report_id"].isin(both)].set_index("report_id")["any_injury"]
        h = csv2.drop_duplicates("SGO Report ID").set_index("SGO Report ID")["Is Any-Injury-Reported"]
        h = h.astype(str).str.lower().eq("true").reindex(m.index)
        recon["injury_flag_agreement"] = float((m == h).mean())
        recon["injury_hub_yes_mine_no"] = int((h & ~m).sum())
        recon["injury_mine_yes_hub_no"] = int((m & ~h).sum())
        pd.DataFrame([recon]).to_csv(results / "sgo_vs_hub_reconciliation.csv", index=False)
        only_hub = csv2[~csv2["SGO Report ID"].isin(my_ids)]
        raw_ids = sgo_raw.drop_duplicates("Report ID").set_index("Report ID")
        only_hub = only_hub.assign(sgo_driver_type=only_hub["SGO Report ID"].map(raw_ids["Driver / Operator Type"]))
        only_hub[["SGO Report ID", "Year Month", "County", "sgo_driver_type"]].to_csv(
            results / "sgo_only_in_hub.csv", index=False)
        summary["sgo"] = {"files": [p.name for p in sgo_files],
                          "audit": dict(zip(audit["step"], audit["rows"].astype(int))),
                          "reconciliation": recon,
                          "operators_with_driverless_incidents": int(len(by_op)),
                          "top_operators": by_op.head(6)[["operator", "driverless_incidents"]].to_dict("records")}

    # ---- Step 3: frequency by market, exact Poisson intervals ------------------------
    rates = waymo_hub.attach_miles(waymo_hub.hub_rates(csv3, cfg), csv1, cfg)
    lo, hi = frequency.poisson_ci(rates["waymo_events"], rates["waymo_miles"] / 1e6)
    rates["waymo_pmm"] = rates["waymo_events"] / rates["waymo_miles"] * 1e6
    rates["waymo_ci_low"], rates["waymo_ci_high"] = lo, hi
    rates["pct_of_human"] = rates["waymo_pmm"] / rates["human_rate_pmm"]
    order = list(cfg["hub_markets"].values())
    rates["_o"] = rates["market"].map({m: i for i, m in enumerate(order)})
    rates = rates.sort_values(["outcome", "_o"]).drop(columns="_o")
    rates.to_csv(results / "frequency_by_market.csv", index=False)

    # ---- Step 4: Poisson GLM, log(miles) offset, market + year -----------------------
    hist = waymo_hub.miles_history(raw / "waymo_csv1_history", cfg)
    periods = waymo_hub.miles_by_period(hist)
    panel = waymo_hub.crash_panel(crash_df, periods)
    panel.to_csv(results / "panel_market_period.csv", index=False)
    glm_panel = panel[~panel["launch_period"]]
    glm_panel = glm_panel[glm_panel["market"].map(glm_panel["market"].value_counts()) >= 3]
    summary["glm"] = {}
    tidy_all = []
    for outcome in ["police_reported", "any_injury", "in_transport_1mph_plus"]:
        fit = frequency.fit_glm(glm_panel.assign(crashes=glm_panel[outcome]))
        t = fit["tidy"].assign(outcome=outcome)
        tidy_all.append(t)
        yr = t.set_index("term").loc["year_c"]
        summary["glm"][outcome] = {
            "cells": fit["n_cells"], "markets": sorted(glm_panel["market"].unique()),
            "dispersion": fit["dispersion"], "lr_tests": fit["lr_tests"],
            "yearly_rate_ratio": float(yr["rate_ratio"]), "rr_low": float(yr["rr_low"]),
            "rr_high": float(yr["rr_high"]), "p_value": float(yr["p_value"]),
        }
        with open(results / f"glm_summary_{outcome}.txt", "w") as f:
            f.write(str(fit["model"].summary()))
    pd.concat(tidy_all).to_csv(results / "glm_coefficients.csv", index=False)
    # Reporting-lag check: police reports and injury details for recent crashes arrive late,
    # which makes the latest quarter look too good. Refit with the latest periods removed.
    lag_rows = []
    ends = sorted(glm_panel["period_end"].unique())
    for k in range(0, 3):
        d = glm_panel[glm_panel["period_end"] <= ends[-1 - k]]
        for outcome in ["police_reported", "any_injury", "in_transport_1mph_plus"]:
            t = frequency.fit_glm(d.assign(crashes=d[outcome]))["tidy"].set_index("term").loc["year_c"]
            lag_rows.append({"data_through": str(pd.Timestamp(ends[-1 - k]).date()), "outcome": outcome,
                             "yearly_rate_ratio": t["rate_ratio"], "rr_low": t["rr_low"], "rr_high": t["rr_high"],
                             "p_value": t["p_value"]})
    lag = pd.DataFrame(lag_rows)
    lag.to_csv(results / "glm_trend_lag_check.csv", index=False)
    summary["glm_lag_check"] = lag.to_dict("records")

    # ---- Step 5: severity assumptions ------------------------------------------------
    sevs = severity.severity_assumptions(cfg)
    severity.severity_table(sevs).to_csv(results / "severity_assumptions.csv", index=False)
    summary["severity"] = {"trend_factor": sevs["trend_factor"], "pd_mean": sevs["pd"].mean,
                           "bi_mean": sevs["bi"].mean}

    # ---- Step 6: loss cost per mile with bootstrap bands -----------------------------
    av_p = losscost.pricing_from_config(cfg, sevs, "av")
    hu_p = losscost.pricing_from_config(cfg, sevs, "human")
    lc_rows, cred_rows, bayes_rows = [], [], []
    n_full_pp = credibility.pure_premium_standard(n_full, sevs["bi"].cv)
    for market in order:
        g = rates[rates["market"] == market].set_index("outcome")
        if not {"police_reported", "any_injury"} <= set(g.index):
            continue
        c, i = g.loc["police_reported"], g.loc["any_injury"]
        miles = float(c["waymo_miles"])
        b_c, b_i = losscost.bootstrap_av_rates(int(c["waymo_events"]), int(i["waymo_events"]), miles, n_boot, rng)
        av_boot = av_p.loss_cost_per_mile(b_c, b_i)
        h_c = losscost.sample_benchmark(c["human_rate_pmm"], c["human_ci_low"], c["human_ci_high"], n_boot, rng)
        h_i = losscost.sample_benchmark(i["human_rate_pmm"], i["human_ci_low"], i["human_ci_high"], n_boot, rng)
        hu_boot = hu_p.loss_cost_per_mile(h_c, h_i)
        ratio = av_boot / hu_boot
        av_point = float(av_p.loss_cost_per_mile(c["waymo_pmm"], i["waymo_pmm"]))
        hu_point = float(hu_p.loss_cost_per_mile(c["human_rate_pmm"], i["human_rate_pmm"]))
        for who, p, fc, fi, boot in [("Robotaxi", av_p, c["waymo_pmm"], i["waymo_pmm"], av_boot),
                                     ("Human benchmark", hu_p, c["human_rate_pmm"], i["human_rate_pmm"], hu_boot)]:
            comp = p.components(fc, fi)
            lc_rows.append({"market": market, "who": who, "million_miles": miles / 1e6,
                            "police_reported_pmm": fc, "injury_pmm": fi, **comp,
                            "cents_per_mile": comp["total_per_mile"] * 100,
                            "cents_low": np.quantile(boot, 0.025) * 100, "cents_high": np.quantile(boot, 0.975) * 100})
        lc_rows[-2].update({"pct_of_human": av_point / hu_point, "pct_low": float(np.quantile(ratio, 0.025)),
                            "pct_high": float(np.quantile(ratio, 0.975)),
                            "prob_cheaper_than_human": float((ratio < 1).mean())})

        # ---- Step 7: credibility ----
        for basis, n in [("police-reported crashes", c["waymo_events"]), ("injury crashes", i["waymo_events"])]:
            mm = credibility.miles_to_full_credibility(n, miles, n_full)
            cred_rows.append({"market": market, "basis": basis, "standard": n_full, "claims": int(n),
                              "million_miles": miles / 1e6, "z": mm["z"],
                              "million_miles_needed": mm["miles_needed"] / 1e6,
                              "additional_million_miles": mm["additional_miles"] / 1e6})
        mm = credibility.miles_to_full_credibility(i["waymo_events"], miles, n_full_pp)
        cred_rows.append({"market": market, "basis": "injury crashes, pure-premium standard",
                          "standard": n_full_pp, "claims": int(i["waymo_events"]), "million_miles": miles / 1e6,
                          "z": mm["z"], "million_miles_needed": mm["miles_needed"] / 1e6,
                          "additional_million_miles": mm["additional_miles"] / 1e6})
        # Optional extension: Gamma-Poisson updating with two different starting points:
        # the local human rate (an insurer with no robotaxi experience) and Waymo's
        # all-market rate (the usual complement for a new territory).
        for outcome in ["police_reported", "any_injury"]:
            r = g.loc[outcome]
            fleet = rates[(rates.market == "All") & (rates.outcome == outcome)].iloc[0]
            for prior_name, prior in [("local human rate", r["human_rate_pmm"]), ("Waymo all markets", fleet["waymo_pmm"])]:
                post = credibility.gamma_poisson_update(prior, cfg["credibility"]["prior_weight_million_miles"],
                                                        r["waymo_events"], miles / 1e6)
                bayes_rows.append({"market": market, "outcome": outcome, "prior": prior_name, **post})

    lc = pd.DataFrame(lc_rows)
    lc.to_csv(results / "loss_cost_per_mile.csv", index=False)
    cred = pd.DataFrame(cred_rows)
    cred.to_csv(results / "credibility.csv", index=False)
    pd.DataFrame(bayes_rows).to_csv(results / "gamma_poisson.csv", index=False)

    # ---- Step 8: scenarios and a fleet tail simulation (all markets) -----------------
    av_row = lc[(lc.market == "All") & (lc.who == "Robotaxi")].iloc[0]
    hu_row = lc[(lc.market == "All") & (lc.who == "Human benchmark")].iloc[0]
    av = {"crash_pmm": av_row.police_reported_pmm, "injury_pmm": av_row.injury_pmm}
    hu = {"crash_pmm": hu_row.police_reported_pmm, "injury_pmm": hu_row.injury_pmm}
    all_crash = None
    if csv4 is not None:
        mult = waymo_hub.all_crash_multiplier(csv4)
        blended = [m for m in order if m != "All" and m in set(rates["market"])]
        in_markets = crash_df[crash_df["market"].isin(blended)]
        all_crash = {"multiplier": mult, "human_pmm": hu["crash_pmm"] * mult,
                     "av_pmm": in_markets["in_transport_1mph_plus"].sum() / (av_row.million_miles * 1e6) * 1e6}
        summary["all_crash_basis"] = all_crash
    scen = losscost.scenario_table(av, hu, av_p, hu_p, cfg, all_crash)
    scen.to_csv(results / "scenarios.csv", index=False)
    fleet = cfg["simulation"]["fleet_miles_per_year"]
    tail = []
    for who, r, p in [("Robotaxi", av, av_p), ("Human benchmark", hu, hu_p)]:
        t = losscost.simulate_annual_losses(r["crash_pmm"], r["injury_pmm"], p, sevs, fleet, n_boot, rng)
        tail.append({"who": who, **t})
    pd.DataFrame(tail).to_csv(results / "fleet_tail_simulation.csv", index=False)

    # ---- Step 9: charts --------------------------------------------------------------
    main = cfg["main_markets"]
    lc_main = lc[lc["market"].isin(main)]
    plots.interval_chart(lc_main, "cents_per_mile", "cents_low", "cents_high",
                         "Liability loss cost, cents per mile (95% band)",
                         "Liability loss cost per mile: robotaxi vs human driver",
                         figures / "loss_cost_per_mile.png", fmt=lambda v: f"{v:.2f}¢")
    plots.interval_chart(lc_main, "cents_per_mile", "cents_low", "cents_high",
                         "Liability loss cost, cents per mile (95% band)", "",
                         figures / "loss_cost_per_mile_compact.png", fmt=lambda v: f"{v:.2f}¢",
                         row_height=0.36, width=8.5)
    inj = rates[(rates.outcome == "any_injury") & rates.market.isin(main)]
    f2 = pd.concat([
        pd.DataFrame({"market": inj.market, "who": "Robotaxi", "v": inj.waymo_pmm, "lo": inj.waymo_ci_low,
                      "hi": inj.waymo_ci_high}),
        pd.DataFrame({"market": inj.market, "who": "Human benchmark", "v": inj.human_rate_pmm,
                      "lo": inj.human_ci_low, "hi": inj.human_ci_high})])
    f2["market"] = pd.Categorical(f2["market"], main, ordered=True)
    plots.interval_chart(f2.sort_values("market").astype({"market": str}), "v", "lo", "hi",
                         "Injury crashes per million miles (95% interval)",
                         "Injury crash frequency by market", figures / "injury_frequency.png")
    plots.scenario_chart(scen, figures / "scenarios.png")

    all_cred = cred[cred.market == "All"].to_dict("records")
    summary.update({
        "status": "complete",
        "headline": {**av_row.to_dict(), "human_cents_per_mile": hu_row.cents_per_mile,
                     "human_police_reported_pmm": hu_row.police_reported_pmm,
                     "human_injury_pmm": hu_row.injury_pmm},
        "by_market": lc[lc.who == "Robotaxi"][["market", "million_miles", "cents_per_mile", "pct_of_human",
                                               "pct_low", "pct_high"]].to_dict("records"),
        "scenarios": scen.to_dict("records"),
        "tail": tail,
        "credibility_all": all_cred,
        "full_credibility_pure_premium": n_full_pp,
    })
    with open(results / "summary.json", "w") as f:
        json.dump(summary, f, indent=2, default=_json_default)
    return summary


def _json_default(o):
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, (np.floating, float)):
        return float(o)
    if isinstance(o, np.bool_):
        return bool(o)
    return str(o)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", type=Path, default=config.DATA_RAW)
    ap.add_argument("--results", type=Path, default=config.RESULTS)
    ap.add_argument("--figures", type=Path, default=config.FIGURES)
    ap.add_argument("--assumptions", type=Path, default=config.ASSUMPTIONS)
    a = ap.parse_args()
    s = run(a.raw, a.results, a.figures, config.load_assumptions(a.assumptions))
    h = s["headline"]
    print(f"Robotaxi {h['cents_per_mile']:.2f} c/mile vs human {h['human_cents_per_mile']:.2f} c/mile "
          f"= {h['pct_of_human']:.0%} (95% band {h['pct_low']:.0%} to {h['pct_high']:.0%})")


if __name__ == "__main__":
    main()
