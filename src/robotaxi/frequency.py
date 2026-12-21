"""Poisson frequency: rates per million miles, exact intervals and a GLM."""
from __future__ import annotations

import numpy as np
import pandas as pd
import statsmodels.api as sm
import statsmodels.formula.api as smf
from scipy import stats


def poisson_ci(count, exposure, level: float = 0.95):
    """Exact (Garwood) interval for a Poisson rate = count / exposure.

    Lower = chi2(a/2, 2n)/2, upper = chi2(1-a/2, 2n+2)/2, divided by exposure.
    """
    count = np.asarray(count, dtype=float)
    exposure = np.asarray(exposure, dtype=float)
    a = 1 - level
    lo = np.where(count > 0, stats.chi2.ppf(a / 2, 2 * count) / 2, 0.0)
    hi = stats.chi2.ppf(1 - a / 2, 2 * count + 2) / 2
    return lo / exposure, hi / exposure


def rate_table(counts: pd.DataFrame, by: list[str], count_col: str = "crashes",
               miles_col: str = "miles", level: float = 0.95) -> pd.DataFrame:
    """Crashes per million miles with exact intervals, grouped by `by`."""
    g = counts.groupby(by, as_index=False)[[count_col, miles_col]].sum()
    mm = g[miles_col] / 1e6
    g["per_million_miles"] = g[count_col] / mm
    lo, hi = poisson_ci(g[count_col], mm, level)
    g["ci_low"], g["ci_high"] = lo, hi
    return g


def fit_glm(panel: pd.DataFrame, formula: str = "crashes ~ C(market) + year_c") -> dict:
    """Poisson GLM with log(miles) offset.

    `panel` needs columns crashes, miles, market and year (decimal year of the period midpoint).
    `year_c` is year centered, so exp(coef) is the yearly rate multiplier.
    Returns the fitted model, a tidy coefficient table and an overdispersion check.
    """
    d = panel.copy()
    d = d[d["miles"] > 0]
    if d["crashes"].sum() == 0:
        raise ValueError("no incidents fall inside the mileage periods; check dates and market names")
    d["year_c"] = d["year"] - d["year"].mean()
    off = np.log(d["miles"] / 1e6)
    model = smf.glm(formula, data=d, family=sm.families.Poisson(), offset=off).fit()
    dispersion = float(model.pearson_chi2 / model.df_resid) if model.df_resid > 0 else np.nan
    # If the data are overdispersed, refit with a scale (quasi-Poisson) so the intervals widen.
    if np.isfinite(dispersion) and dispersion > 1.2:
        model_q = smf.glm(formula, data=d, family=sm.families.Poisson(), offset=off).fit(scale="X2")
    else:
        model_q = model
    ci = model_q.conf_int()
    tidy = pd.DataFrame({
        "term": model_q.params.index,
        "coef": model_q.params.values,
        "rate_ratio": np.exp(model_q.params.values),
        "rr_low": np.exp(ci[0].values),
        "rr_high": np.exp(ci[1].values),
        "p_value": model_q.pvalues.values,
    })
    # Likelihood-ratio tests: does market matter? does year matter?
    tests = {}
    for term in ["C(market)", "year_c"]:
        if term in formula:
            reduced = formula.replace(f" + {term}", "").replace(f"{term} + ", "").replace(f"~ {term}", "~ 1")
            r = smf.glm(reduced, data=d, family=sm.families.Poisson(), offset=off).fit()
            lr = 2 * (model.llf - r.llf)
            df_diff = model.df_model - r.df_model
            tests[term] = {"lr_stat": lr, "df": df_diff, "p_value": float(stats.chi2.sf(lr, df_diff))}
    return {"model": model_q, "tidy": tidy, "dispersion": dispersion, "lr_tests": tests,
            "n_cells": len(d)}
