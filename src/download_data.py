"""Download the raw data into data/raw/:  uv run python src/download_data.py

NHTSA's web page blocks scripts, but the static data files download directly.
Waymo hub file names change with each release: update HUB_RELEASE and HISTORY
from the hub's download section and release notes (waymo.com/safety/impact).
"""
from __future__ import annotations

import sys
import urllib.request
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from robotaxi.config import DATA_RAW  # noqa: E402

NHTSA = "https://static.nhtsa.gov/odi/ffdd/sgo-2021-01"
WAYMO = "https://storage.googleapis.com/waymo-uploads/files/documents/safety"
HUB_RELEASE = "202009-202609-2022benchmark"
HISTORY = ["202407", "202409", "202412", "202503", "202506", "202509", "202512", "202603", "202606"]

FILES = {
    "SGO-2021-01_Incident_Reports_ADS_current.csv": f"{NHTSA}/SGO-2021-01_Incident_Reports_ADS.csv",
    "SGO-2021-01_Incident_Reports_ADS_archive_2021-2025.csv":
        f"{NHTSA}/Archive-2021-2025/SGO-2021-01_Incident_Reports_ADS.csv",
    "SGO_Data_Element_Definitions.pdf": f"{NHTSA}/SGO-2021-01_Data_Element_Definitions.pdf",
    "waymo_CSV1_RO_Miles_per_Location.csv": f"{WAYMO}/safety-impact-data/CSV1%20-%20RO%20Miles%20per%20Location%20{HUB_RELEASE}.csv",
    "waymo_CSV2_Crashes_with_SGO_ID_and_Group_Membership.csv":
        f"{WAYMO}/safety-impact-data/CSV2%20-%20Crashes%20with%20SGO%20ID%20and%20Group%20Membership%20{HUB_RELEASE}.csv",
    "waymo_CSV3_Collision_Counts_and_Comparison_to_Benchmarks.csv":
        f"{WAYMO}/safety-impact-data/CSV3%20-%20Collision%20Counts%20and%20Comparison%20to%20Benchmarks%20{HUB_RELEASE}.csv",
    "waymo_CSV4_Miles_and_Benchmark_Crashes_for_Dynamic_Benchmark.csv":
        f"{WAYMO}/safety-impact-data/CSV4%20-%20Miles%20and%20Benchmark%20Crashes%20for%20Dynamic%20Benchmark%20{HUB_RELEASE}.csv",
    "Waymo_Release_Notes_20261216.pdf": f"{WAYMO}/safety-impact-data/Waymo_Safety_Impact_Data_Hub_Release_Notes_20261216.pdf",
    "waymo_csv1_history/csv1_202406.csv": f"{WAYMO}/CSV1%20-%20RO%20Miles%20per%20Location%20202009-202406-2022benchmark.csv",
    **{f"waymo_csv1_history/csv1_{e}.csv":
       f"{WAYMO}/safety-impact-data/CSV1%20-%20RO%20Miles%20per%20Location%20202009-{e}-2022benchmark.csv" for e in HISTORY},
}


def main():
    for name, url in FILES.items():
        out = DATA_RAW / name
        out.parent.mkdir(parents=True, exist_ok=True)
        print("get", name)
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=120) as r:
            out.write_bytes(r.read())
    # The latest CSV1 is also the last point of the mileage history.
    (DATA_RAW / "waymo_csv1_history" / f"csv1_{HUB_RELEASE.split('-')[1]}.csv").write_bytes(
        (DATA_RAW / "waymo_CSV1_RO_Miles_per_Location.csv").read_bytes())
    print(f"done. Record the pull date ({date.today()}) in data/SOURCES.md")


if __name__ == "__main__":
    main()
