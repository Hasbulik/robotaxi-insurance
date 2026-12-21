"""End-to-end run on SYNTHETIC files in the real hub/NHTSA layouts, in a temp folder.
Checks the plumbing, not the results."""
import json

import numpy as np
import pandas as pd

import run_pipeline

HUB = {"Maricopa": ("Phoenix", "Arizona", "AZ", "PHOENIX"), "Los Angeles": ("Los Angeles", "California", "CA", "LOS ANGELES"),
       "Travis": ("Austin", "Texas", "TX", "AUSTIN")}


def _write_synthetic(raw, rng):
    raw.mkdir()
    (raw / "waymo_csv1_history").mkdir()
    ends = pd.period_range("2024-06", "2026-09", freq="Q").to_timestamp(how="end")
    cum = {c: 0.0 for c in HUB}
    crashes, sgo_rows, k = [], [], 0
    for e in ends:
        for county, (_, state, st, city) in HUB.items():
            add = rng.uniform(3, 8)  # million miles this quarter
            cum[county] += add
            for _ in range(rng.poisson(add * 2.0)):
                k += 1
                inj = rng.random() < 0.3
                rid = f"30270-{k}"
                month = (e - pd.DateOffset(months=int(rng.integers(3)))).strftime("%Y%m")
                crashes.append({"SGO Report ID": rid, "Year Month": month, "State": state, "County": county,
                                "Is NHTSA Reportable In-Transport": True,
                                "Is NHTSA Reportable In-Transport Delta-V Less than 1 MPH": rng.random() < 0.3,
                                "Is Police-Reported": rng.random() < 0.5, "Is Any-Injury-Reported": inj,
                                "Is Any Vehicle Airbag Deployment": False, "Is Suspected Serious Injury+": False})
                sgo_rows.append({"Report ID": rid, "Report Version": 1, "Reporting Entity": "Waymo LLC",
                                 "Operating Entity": "Waymo LLC", "Make": "Jaguar", "Same Incident ID": f"S{k}",
                                 "Incident Date": pd.Timestamp(month + "01").strftime("%b-%Y").upper(),
                                 "City": city, "State": st, "Driver / Operator Type": "None",
                                 "Highest Injury Severity Alleged": "Minor W/O Hospitalization" if inj else "No Injured Reported",
                                 "Any Air Bags Deployed?": "No Subject Vehicle, No Crash Partner"})
        pd.DataFrame({"County Name": list(cum), "Waymo RO Miles (Millions)": list(cum.values())}).to_csv(
            raw / "waymo_csv1_history" / f"csv1_{e:%Y%m}.csv", index=False)
    total = sum(cum.values())
    pd.DataFrame({"County Name": list(cum) + ["All Locations (mileage blended)"],
                  "Waymo RO Miles (Millions)": list(cum.values()) + [total]}).to_csv(raw / run_pipeline.CSV[1], index=False)
    c2 = pd.DataFrame(crashes)
    c2.to_csv(raw / run_pipeline.CSV[2], index=False)
    pd.DataFrame(sgo_rows).to_csv(raw / "SGO-2021-01_Incident_Reports_ADS_current.csv", index=False)
    rows = []
    for name, flag, bench in [("Police-reported", "Is Police-Reported", 5.0), ("Any-injury-reported", "Is Any-Injury-Reported", 3.0)]:
        for county, miles in list(cum.items()) + [("All Locations (mileage blended)", total)]:
            sub = c2 if county.startswith("All") else c2[c2.County == county]
            n = int(sub[flag].sum())
            rows.append({"Outcome": name, "Benchmark Comparison": name, "County Name": county, "Grouping Type": "All Crashes",
                         "Conflict Partner Type Group": "All Crashes", "Waymo Count": n, "Waymo IPMM": n / miles,
                         "Waymo IPMM CI Lower": 0, "Waymo IPMM CI Upper": 0, "Benchmark IPMM": bench,
                         "Benchmark IPMM CI Lower": bench * 0.97, "Benchmark IPMM CI Upper": bench * 1.03})
    pd.DataFrame(rows).to_csv(raw / run_pipeline.CSV[3], index=False)


def test_pipeline_runs(tmp_path, cfg):
    raw = tmp_path / "raw"
    _write_synthetic(raw, np.random.default_rng(0))
    cfg["simulation"]["n_boot"] = 2000
    s = run_pipeline.run(raw, tmp_path / "results", tmp_path / "figures", cfg)
    assert s["status"] == "complete"
    assert s["sgo"]["reconciliation"]["share_of_hub_found"] == 1.0
    assert s["sgo"]["reconciliation"]["injury_flag_agreement"] == 1.0
    assert 0 < s["headline"]["pct_of_human"] < 1
    for f in ["loss_cost_per_mile.png", "injury_frequency.png", "scenarios.png"]:
        assert (tmp_path / "figures" / f).exists()
    json.loads((tmp_path / "results" / "summary.json").read_text())
