"""Loss cost per mile = sum over crash types of frequency x claims per crash x severity x fault share.

Frequencies come in per million miles (PMM). Two crash outcomes are used:
  crash_pmm   - crashes that produce a property damage claim (base: police-reported crashes)
  injury_pmm  - crashes with an injury (each also produces a bodily injury claim)
"""
from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class Pricing:
    pd_mean: float
    bi_mean: float
    pd_claims_per_crash: float = 1.0
    bi_claims_per_injury_crash: float = 1.0
    at_fault_share: float = 0.5

    def loss_cost_per_mile(self, crash_pmm, injury_pmm):
        """Dollars per mile. Works on scalars or numpy arrays (for the bootstrap)."""
        per_mm = (np.asarray(crash_pmm) * self.pd_claims_per_crash * self.pd_mean
                  + np.asarray(injury_pmm) * self.bi_claims_per_injury_crash * self.bi_mean)
        return self.at_fault_share * per_mm / 1e6

    def components(self, crash_pmm, injury_pmm) -> dict:
        pd_part = self.at_fault_share * crash_pmm * self.pd_claims_per_crash * self.pd_mean / 1e6
        bi_part = self.at_fault_share * injury_pmm * self.bi_claims_per_injury_crash * self.bi_mean / 1e6
        return {"pd_per_mile": pd_part, "bi_per_mile": bi_part, "total_per_mile": pd_part + bi_part}


def pricing_from_config(cfg: dict, sevs: dict, who: str) -> Pricing:
    c, l = cfg["claims_per_crash"], cfg["liability"]
    share = l["at_fault_share_av"] if who == "av" else l["at_fault_share_human"]
    return Pricing(pd_mean=sevs["pd"].mean, bi_mean=sevs["bi"].mean,
                   pd_claims_per_crash=c["pd_claims_per_crash"],
                   bi_claims_per_injury_crash=c["bi_claims_per_injury_crash"],
                   at_fault_share=share)


def bootstrap_av_rates(n_all: int, n_injury: int, miles: float, n_boot: int,
                       rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """Parametric bootstrap of AV crash rates (PMM).

    Injury crashes and non-injury crashes are disjoint, so they are drawn as
    independent Poisson counts at their observed means.
    """
    mm = miles / 1e6
    n_pdo = max(n_all - n_injury, 0)
    inj = rng.poisson(n_injury, n_boot)
    pdo = rng.poisson(n_pdo, n_boot)
    return (inj + pdo) / mm, inj / mm


def sample_benchmark(rate, low, high, n_boot, rng) -> np.ndarray:
    """Human benchmark rates come with a 95% interval but no counts.

    Treat the rate as lognormal with the log-width of that interval.
    """
    if not (np.isfinite(low) and np.isfinite(high)) or low <= 0 or high <= low:
        return np.full(n_boot, float(rate))
    sd = (np.log(high) - np.log(low)) / (2 * 1.959964)
    return rate * np.exp(rng.normal(-sd ** 2 / 2, sd, n_boot))


def simulate_annual_losses(crash_pmm: float, injury_pmm: float, pricing: Pricing, sevs: dict,
                           fleet_miles: float, n_years: int, rng: np.random.Generator) -> dict:
    """Compound Poisson-lognormal annual liability loss for a fleet driving `fleet_miles` a year."""
    mm = fleet_miles / 1e6
    lam_pd = crash_pmm * mm * pricing.pd_claims_per_crash * pricing.at_fault_share
    lam_bi = injury_pmm * mm * pricing.bi_claims_per_injury_crash * pricing.at_fault_share
    pd_scale = pricing.pd_mean / sevs["pd"].mean   # lets scenarios rescale severity
    bi_scale = pricing.bi_mean / sevs["bi"].mean
    totals = np.zeros(n_years)
    for lam, dist, scale in [(lam_pd, sevs["pd"], pd_scale), (lam_bi, sevs["bi"], bi_scale)]:
        n = rng.poisson(lam, n_years)
        draws = dist.sample(rng, n.sum()) * scale
        idx = np.repeat(np.arange(n_years), n)
        totals += np.bincount(idx, weights=draws, minlength=n_years)
    var99 = np.quantile(totals, 0.99)
    return {"fleet_miles": fleet_miles, "mean": totals.mean(), "sd": totals.std(ddof=1),
            "var_99": var99, "tvar_99": totals[totals >= var99].mean(),
            "mean_per_mile": totals.mean() / fleet_miles, "var_99_per_mile": var99 / fleet_miles}


def scenario_table(av: dict, human: dict, base_av: Pricing, base_human: Pricing, cfg: dict,
                   all_crash: dict | None = None) -> pd.DataFrame:
    """Rerun the loss cost under the stress scenarios (plan step 8).

    av, human: {"crash_pmm": ..., "injury_pmm": ...}
    all_crash: optional {"av_pmm": ..., "human_pmm": ...} for the all-crashes PD basis.
    """
    s = cfg["scenarios"]
    human_lc = float(base_human.loss_cost_per_mile(human["crash_pmm"], human["injury_pmm"]))
    rows = []

    def add(name, lc, human_value=human_lc, note=""):
        rows.append({"scenario": name, "robotaxi_per_mile": float(lc), "human_per_mile": float(human_value),
                     "robotaxi_pct_of_human": float(lc) / float(human_value), "note": note})

    add("Base", base_av.loss_cost_per_mile(av["crash_pmm"], av["injury_pmm"]),
        note="crash involvement rates, same claim costs and fault share as humans")
    pd2 = replace(base_av, pd_mean=base_av.pd_mean * s["sensor_repair_multiplier"])
    add("Sensor repairs cost 2x", pd2.loss_cost_per_mile(av["crash_pmm"], av["injury_pmm"]),
        note="property damage severity doubled for robotaxi crashes")
    bi2 = replace(base_av, bi_mean=base_av.bi_mean * s["product_liability_bi_multiplier"])
    add("Injury claims become product liability (BI x2)", bi2.loss_cost_per_mile(av["crash_pmm"], av["injury_pmm"]),
        note="larger awards against a manufacturer defendant")
    both = replace(pd2, bi_mean=bi2.bi_mean)
    add("Both stresses", both.loss_cost_per_mile(av["crash_pmm"], av["injury_pmm"]))
    if all_crash:
        h_all = base_human.loss_cost_per_mile(all_crash["human_pmm"], human["injury_pmm"])
        a_all = base_av.loss_cost_per_mile(all_crash["av_pmm"], av["injury_pmm"])
        add("PD on all crashes, incl. unreported", a_all, h_all,
            note="human police-reported rate scaled to all crashes; robotaxi in-transport crashes at 1 mph+")
    hc = base_human.components(human["crash_pmm"], human["injury_pmm"])
    sr = hc["pd_per_mile"] * (1 - s["swiss_re_claim_reduction_pd"]) + hc["bi_per_mile"] * (1 - s["swiss_re_claim_reduction_bi"])
    add("Claims-based: Swiss Re 2026 claim reductions", sr,
        note="observed liability claims, which reflect who was at fault")
    return pd.DataFrame(rows)
