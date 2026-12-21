"""Severity assumptions: trended means and lognormal claim-size distributions.

No public data gives dollar amounts per robotaxi claim, so severities are
industry averages for human-driven personal auto, trended to the pricing date.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class Lognormal:
    mu: float
    sigma: float

    @classmethod
    def from_mean_cv(cls, mean: float, cv: float) -> "Lognormal":
        """Match the mean and coefficient of variation.

        sigma^2 = ln(1 + cv^2), mu = ln(mean) - sigma^2 / 2.
        """
        s2 = np.log1p(cv ** 2)
        return cls(mu=float(np.log(mean) - s2 / 2), sigma=float(np.sqrt(s2)))

    @property
    def mean(self) -> float:
        return float(np.exp(self.mu + self.sigma ** 2 / 2))

    @property
    def cv(self) -> float:
        return float(np.sqrt(np.expm1(self.sigma ** 2)))

    def quantile(self, q):
        from scipy import stats
        return stats.lognorm(s=self.sigma, scale=np.exp(self.mu)).ppf(q)

    def sample(self, rng: np.random.Generator, size) -> np.ndarray:
        return rng.lognormal(self.mu, self.sigma, size)


def trend_factor(base_midpoint: str, pricing_date: str, annual_trend: float) -> float:
    years = (pd.Timestamp(pricing_date) - pd.Timestamp(base_midpoint)).days / 365.25
    return float((1 + annual_trend) ** years)


def severity_assumptions(cfg: dict) -> dict:
    """Trended lognormal for property damage ('pd') and bodily injury ('bi')."""
    sev = cfg["severity"]
    tf = trend_factor(sev["base_period_midpoint"], cfg["study"]["pricing_date"], sev["annual_trend"])
    out = {"trend_factor": tf}
    for key, name in [("pd", "property_damage"), ("bi", "bodily_injury")]:
        out[key] = Lognormal.from_mean_cv(sev[name]["mean"] * tf, sev[name]["cv"])
    return out


def severity_table(sevs: dict) -> pd.DataFrame:
    rows = []
    for key, label in [("pd", "Property damage"), ("bi", "Bodily injury")]:
        d = sevs[key]
        rows.append({"coverage": label, "mean": d.mean, "cv": d.cv, "mu": d.mu, "sigma": d.sigma,
                     "median": float(d.quantile(0.5)), "p95": float(d.quantile(0.95)),
                     "p99": float(d.quantile(0.99))})
    return pd.DataFrame(rows)
