# Data sources

Raw files live in `data/raw/` and are not committed. Recreate them with
`uv run python src/download_data.py`. All files below were pulled on **2026-12-21**.

## NHTSA Standing General Order (SGO) crash reports

Page: https://www.nhtsa.gov/laws-regulations/standing-general-order-crash-reporting
(the page blocks scripts; the data files below download directly).

| Saved as | URL | Contents |
|---|---|---|
| `SGO-2021-01_Incident_Reports_ADS_archive_2021-2025.csv` | https://static.nhtsa.gov/odi/ffdd/sgo-2021-01/Archive-2021-2025/SGO-2021-01_Incident_Reports_ADS.csv | ADS reports under the order before the third amendment: 2,295 rows, 137 columns, incidents Jul 2021 to Jun 2025 |
| `SGO-2021-01_Incident_Reports_ADS_current.csv` | https://static.nhtsa.gov/odi/ffdd/sgo-2021-01/SGO-2021-01_Incident_Reports_ADS.csv | ADS reports under the third amendment (effective 16 Jun 2025): 2,008 rows, 116 columns, incidents Apr 2025 to Nov 2026 |
| `SGO_Data_Element_Definitions.pdf` | https://static.nhtsa.gov/odi/ffdd/sgo-2021-01/SGO-2021-01_Data_Element_Definitions.pdf | Field definitions and change log |

## Waymo Safety Impact hub (release of 2026-12-16, data through September 2026)

Page: https://waymo.com/safety/impact/ (download section). Files are hosted on
`storage.googleapis.com/waymo-uploads/files/documents/safety/safety-impact-data/`.

| Saved as | Hub file | Contents |
|---|---|---|
| `waymo_CSV1_RO_Miles_per_Location.csv` | CSV1 - RO Miles per Location 202009-202609-2022benchmark.csv | Cumulative rider-only miles by county and service area (339.1M in total) |
| `waymo_CSV2_Crashes_with_SGO_ID_and_Group_Membership.csv` | CSV2 - Crashes with SGO ID and Group Membership ... | 2,269 crashes with SGO report ID, month, county and outcome flags |
| `waymo_CSV3_Collision_Counts_and_Comparison_to_Benchmarks.csv` | CSV3 - Collision Counts and Comparison to Benchmarks ... | Waymo counts and rates vs human benchmarks, by outcome, location and crash type |
| `waymo_CSV4_Miles_and_Benchmark_Crashes_for_Dynamic_Benchmark.csv` | CSV4 - Miles and Benchmark Crashes for Dynamic Benchmark ... | Human crashes and miles by S2 map cell |
| `Waymo_Release_Notes_20261216.pdf` | Waymo_Safety_Impact_Data_Hub_Release_Notes_20261216.pdf | Release notes, methods changes and links to past releases |
| `waymo_csv1_history/csv1_YYYYMM.csv` | CSV1 from releases with data through 2024-06, 2024-07, 2024-09, 2024-12, 2025-03, 2025-06, 2025-09, 2025-12, 2026-03, 2026-06 and 2026-09 | Cumulative miles at each release, differenced into miles per period for the GLM |

## Assumptions taken from published figures (not data)

All are in `config/assumptions.yaml`. Check each one against its source before you publish.

- Verisk, *2024 Personal Auto Executive Insights* (Sep 2024): bodily injury severity $25,118 and
  property damage severity $5,844, rolling four quarters Q2 2023 to Q1 2024.
- Insurance Research Council (Jul 2023): BI and PD claim severity grew more than 4.5% a year after 2020.
- Swiss Re and Waymo (Dec 2026), 220.7M rider-only miles: 93.7% fewer property damage and 95.2%
  fewer bodily injury liability claims than human drivers in the same ZIP codes.
- IIHS (2026), quoted in the project plan: Waymo 1.28 police-reportable crashes per million miles
  vs 4.06 for human drivers. Not used in the model; Waymo's own location-matched benchmark is used instead.
