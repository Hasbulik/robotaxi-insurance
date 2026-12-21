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

All are in `config/assumptions.yaml`. Each was checked against its original source on 2026-12-21.

- **Verisk**, *2024 Executive Insights: Personal Auto*, 1st edition (Sep 2024), page 6, "Coverage
  Analysis":
  - Liability bodily injury severity: $21,918 for the five years Q2 2019 to Q1 2024, $23,567 for
    Q2 2022 to Q1 2023, and **$25,118 for Q2 2023 to Q1 2024**.
  - Liability property damage severity: $4,694, $5,279 and **$5,844** for the same three periods.
  - The last four quarters are preliminary, and liability losses include allocated loss adjustment
    expense (ALAE).
  - https://core.verisk.com/-/media/Executive-Insights/Personal_Auto/2024_PA_Exec_Insights_1st_ed-20240926.pdf
- **Insurance Research Council**, news release of 18 July 2023 on *Trends in Personal Auto Insurance
  Claims 2002–2022*: "both physical damage (PD) and bodily injury (BI) claims growing more than 4½
  percent annualized" over the **2002 to 2022** study period.
  - This is a long-run average. Verisk's latest year-on-year change was faster (BI +6.6%, PD +10.7%).
  - https://insurance-research.org/sites/default/files/2025-03/IRC%20News%20Release%20Trends%20in%20Personal%20Auto%20Insurance%20July%2018.pdf
- **Swiss Re**, *220 million autonomous miles: What insurance claims data shows about Waymo's safety*
  (10 Dec 2026):
  - 220.7M fully autonomous miles, 1 Jan 2019 to 31 Mar 2026, in Atlanta, Austin, Los Angeles,
    Phoenix and the SF Bay Area.
  - **93.7% (15.9x) fewer property damage** and **95.2% (20.8x) fewer bodily injury** liability claims
    than the overall human driving population in the same ZIP codes.
  - https://www.swissre.com/reinsurance/insights/waymo-safety.html and https://waymo.com/blog/2026/12/swissre220milestudy/
- IIHS (2026), quoted in the project plan: Waymo 1.28 police-reportable crashes per million miles
  vs 4.06 for human drivers. Not used in the model; Waymo's own location-matched benchmark is used instead.
