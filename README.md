# Pricing robotaxi liability insurance

**Question.** What is a fair liability cost per mile for a driverless taxi, compared with a human
driver in the same cities, and how confident can anyone be in that number?

**Answer (data through September 2026).** On 339 million driverless (rider-only) Waymo miles, the
expected liability loss cost is about **1.4¢ per mile, against 8.0¢ for human drivers on the same
streets: 17% of the human cost** (95% band 15% to 19%, from crash-count uncertainty alone). Doubling
robotaxi repair costs and injury awards together raises that to 35%. Real liability claims data
(Swiss Re's 2026 study) point lower still, near 5%. Only Waymo publishes the mileage needed to rate it,
and even its experience is only partly credible: 444 police-reported crashes give Z = 0.64 against
the 1,082-claim standard.

![Loss cost per mile](figures/loss_cost_per_mile.png)

## Data

| Source | What it gives | Pulled |
|---|---|---|
| NHTSA Standing General Order, ADS incident reports (archive 2021 to June 2025, and current file) | 4,303 report rows from every ADS operator | 2026-12-21 |
| Waymo Safety Impact hub, release of 2026-12-16 (CSV1 to CSV4) | Rider-only miles by county; 2,269 crashes with their SGO report IDs and outcome flags; human benchmark rates by outcome and location | 2026-12-21 |
| Waymo hub CSV1 from the 11 earlier releases (June 2024 to June 2026) | Cumulative miles at each release, differenced into miles per quarter | 2026-12-21 |

Details and URLs: [`data/SOURCES.md`](data/SOURCES.md). Raw files are not committed. To reproduce:

```bash
uv sync
uv run python src/download_data.py
uv run python src/run_pipeline.py
uv run pytest
```

## Method, step by step

1. **Clean the NHTSA reports** ([`src/robotaxi/sgo.py`](src/robotaxi/sgo.py)). Keep the highest
   version of each report, collapse reports that share a Same Incident ID, keep incidents with no
   in-vehicle operator, drop reports where the ADS was verified not engaged, and tag severity
   (property damage only, injury, serious or fatal) and airbag deployment. The 2025 amendment
   renamed fields (one combined airbag field, new injury labels), so every column is looked up from
   a list of known names. 4,303 rows become 2,425 driverless Waymo incidents
   ([audit](results/sgo_cleaning_audit.csv)).
2. **Check the cleaning against Waymo's own crash list.** My cleaned set contains 2,258 of the
   2,263 crashes Waymo lists for the same period (99.8%), and the injury flag agrees on 98.8% of
   them. Most disagreements are crashes Waymo flags as injuries after reading the narrative, where
   the NHTSA field says no injury ([reconciliation](results/sgo_vs_hub_reconciliation.csv)).
3. **Frequency.** Crashes are Poisson with miles as the exposure. Rates per million miles with exact
   (Garwood) 95% intervals, by market and outcome ([table](results/frequency_by_market.csv)):

   | All markets | Waymo crashes | Waymo per M miles | Human per M miles | Waymo as % of human |
   |---|---:|---:|---:|---:|
   | Police-reported | 444 | 1.31 (1.19 to 1.44) | 6.18 | 21% |
   | Any injury | 215 | 0.63 (0.55 to 0.73) | 4.00 | 16% |
   | Airbag deployment, any vehicle | 100 | 0.29 (0.24 to 0.36) | 1.77 | 17% |
   | Serious injury or worse | 4 | 0.012 (0.003 to 0.030) | 0.23 | 5% |

   The human rates are Waymo's *dynamic* benchmarks: human crash rates re-weighted to the streets
   where Waymo drives, so the comparison is like for like by location.
4. **Poisson GLM** ([`src/robotaxi/frequency.py`](src/robotaxi/frequency.py)). Crash counts by
   market and quarter, `log(miles)` offset, market and year as predictors, 43 market-quarters from
   July 2024. Dispersion is about 1, so a plain Poisson fits.
   * *Is the rate improving?* Crashes at 1 mph or more fall about **28% a year** (rate ratio 0.72,
     95% CI 0.65 to 0.80), and that holds however many recent quarters are dropped. The
     police-reported rate seems to fall faster (34% a year), but that is mostly a **reporting lag**:
     police reports for recent crashes are not in yet. With the latest quarter removed the decline
     is 25%; with two removed it is 14% and no longer significant
     ([lag check](results/glm_trend_lag_check.csv)). The base price does not assume the
     improvement continues.
   * *Do rates differ by city?* Waymo's police-reported rate does not differ significantly by
     market (likelihood-ratio p = 0.35); injury rates do (p = 0.01, Phoenix lowest). The big
     differences in the robotaxi-to-human ratio by city come mostly from the human side: the human
     injury rate in San Francisco is three times Phoenix's.
5. **Severity** ([`src/robotaxi/severity.py`](src/robotaxi/severity.py)). No public data give dollar
   amounts per robotaxi claim, so these are **assumptions**: Verisk's US personal auto average
   severities (bodily injury $25,118, property damage $5,844, year to Q1 2024), trended at 4.5% a
   year (the Insurance Research Council's 2002 to 2022 average) to a mid-2027 pricing date ($29,623 and $6,892), each fitted as a lognormal with an assumed
   coefficient of variation (2.5 for BI, 1.0 for PD).
6. **Loss cost per mile** = at-fault share × (police-reported crash rate × PD severity + injury
   crash rate × BI severity). Both drivers get the same 50% at-fault share in the base case,
   because crash reports say who was involved, not who was at fault. Uncertainty bands come from a
   parametric bootstrap of the crash counts (10,000 draws) and the human benchmark intervals.
7. **Credibility** ([`src/robotaxi/credibility.py`](src/robotaxi/credibility.py)). Limited
   fluctuation, 1,082 claims for full credibility (90% probability of being within 5%):

   | Basis (all markets) | Claims | Z | Miles needed | More miles needed |
   |---|---:|---:|---:|---:|
   | Police-reported crashes | 444 | 0.64 | 826M | 487M |
   | Injury crashes | 215 | 0.45 | 1.7B | 1.4B |
   | Injury crashes, pure-premium standard (1,082 × (1 + 2.5²) = 7,844) | 215 | 0.17 | 12.4B | 12.0B |

   No single city is fully credible; Phoenix, the largest, has Z = 0.39 on police-reported crashes.
   Other operators report driverless crashes (Cruise 122, Zoox 74, Tesla 62) but publish no
   mileage, so **no frequency can be computed for them at all**
   ([table](results/driverless_incidents_by_operator.csv)). The optional Gamma-Poisson extension
   shows how the answer for a new city depends on the starting point. For Miami's 4 million miles,
   the injury rate is 2.5 per M miles starting from the local human rate, and 0.5 starting from
   Waymo's fleet-wide rate ([table](results/gamma_poisson.csv)).
8. **Scenarios** ([table](results/scenarios.csv)):

   ![Scenarios](figures/scenarios.png)

   The all-crashes row scales the human police-reported rate by NHTSA's estimate of unreported
   crashes (×2.09, from hub CSV4). It compares that with every robotaxi crash at 1 mph or more,
   because unreported fender-benders still produce property damage claims. The Swiss Re row
   applies the claim reductions from real liability claims (93.7% fewer PD claims, 95.2% fewer BI
   claims), which also capture that robotaxis are at fault less often.
9. **Tail.** A compound Poisson-lognormal simulation of a fleet driving 100 million miles a year
   ([table](results/fleet_tail_simulation.csv)): robotaxi expected annual liability loss $1.4M,
   1-in-100-year loss $2.9M (2.1 times the mean); human-driven equivalent $8.0M and $11.4M (1.4 times).
   Fewer claims mean the robotaxi book is cheaper but *relatively* more volatile, so its risk
   loading should be a larger share of its expected loss.

## Limitations

* **Only Waymo can be rated.** It is the only operator that publishes driverless mileage.
* **Easier conditions.** Robotaxis drive geofenced urban streets, mostly in good weather. Freeway
  driving began only in October 2025, and 14 of the 2,269 crashes were on freeways. The dynamic benchmark adjusts for *where* they drive, not
  for weather, time of day or trip mix.
* **Severity rests on assumptions.** Human personal auto averages may not fit robotaxi claims:
  sensor repairs, commercial fleet claims handling and product liability awards could all differ.
  The scenarios show how much that matters.
* **Fault is unknown.** The base case treats robotaxis as at fault as often as humans, which
  probably overstates their cost; the Swiss Re claims data suggest so.
* **Recent data are incomplete.** Police reports and injury details arrive late, so the latest
  quarter understates crash rates. The mileage series also changes definition in December 2025,
  from "ops depot" to county.
* **The human benchmark is Waymo's.** It comes from Waymo's peer-reviewed method (Kusano et al.
  2025; Scanlon et al.) on 2022 state crash data. I could only reproduce it approximately from CSV4.

## Repository

```
config/assumptions.yaml   every assumption, with its source (checked 2026-12-21)
data/SOURCES.md           where each file came from and when it was pulled
src/robotaxi/             sgo.py, waymo_hub.py, frequency.py, severity.py, losscost.py, credibility.py, plots.py
src/run_pipeline.py       runs steps 1 to 9; writes results/ and figures/
src/download_data.py      downloads the NHTSA and Waymo files
src/build_report.py       builds report.pdf from results/summary.json
notebooks/                01 to 04: a readable walk-through of the results
tests/                    unit tests (credibility constant, Garwood interval, GLM recovery, cleaning rules) and an end-to-end run on synthetic files
report.pdf                one-page plain-English write-up
```

**Resume bullet:** Modeled robotaxi crash frequency with a Poisson GLM on 339 million driverless
miles; estimated liability loss cost per mile at 17% of the human-driver benchmark (35% under
combined severity stresses), and showed that 1.4 billion more miles are needed for fully credible
injury experience.
