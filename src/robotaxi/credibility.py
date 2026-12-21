"""Limited-fluctuation credibility and Gamma-Poisson (Bayesian) updating."""
from __future__ import annotations

import numpy as np
from scipy import stats


def full_credibility_standard(p: float = 0.90, k: float = 0.05) -> float:
    """Expected claims needed so the observed frequency is within +/-k of the truth with probability p.

    n_F = (z_{(1+p)/2} / k)^2. With p = 90%, k = 5% this is 1,082.
    """
    z = stats.norm.ppf((1 + p) / 2)
    return float((z / k) ** 2)


def pure_premium_standard(n_freq: float, severity_cv: float) -> float:
    """Full-credibility standard for pure premium: n_F * (1 + CV_severity^2)."""
    return float(n_freq * (1 + severity_cv ** 2))


def partial_credibility(n_claims, n_full: float):
    """Square-root rule: Z = min(1, sqrt(n / n_F))."""
    return np.minimum(1.0, np.sqrt(np.asarray(n_claims, dtype=float) / n_full))


def miles_to_full_credibility(n_claims: float, miles: float, n_full: float) -> dict:
    """Miles needed for full credibility at the observed rate, and how many more that is."""
    if n_claims <= 0:
        return {"miles_needed": np.inf, "additional_miles": np.inf, "z": 0.0}
    rate = n_claims / miles
    needed = n_full / rate
    return {"miles_needed": needed, "additional_miles": max(0.0, needed - miles),
            "z": float(partial_credibility(n_claims, n_full))}


def gamma_poisson_update(prior_rate_pmm: float, prior_weight_mm: float,
                         n_claims: float, miles_mm: float, level: float = 0.95) -> dict:
    """Gamma(alpha, beta) prior on the rate per million miles, Poisson counts.

    Prior: alpha = rate * weight, beta = weight (worth `weight` million miles of data).
    Posterior: alpha + n, beta + miles. Posterior mean = Z * observed + (1 - Z) * prior,
    with Z = miles / (miles + weight): Buhlmann credibility in closed form.
    """
    a0, b0 = prior_rate_pmm * prior_weight_mm, prior_weight_mm
    a1, b1 = a0 + n_claims, b0 + miles_mm
    post = stats.gamma(a=a1, scale=1 / b1)
    alpha = 1 - level
    return {
        "prior_mean": prior_rate_pmm,
        "observed": n_claims / miles_mm if miles_mm > 0 else np.nan,
        "posterior_mean": a1 / b1,
        "post_low": float(post.ppf(alpha / 2)),
        "post_high": float(post.ppf(1 - alpha / 2)),
        "z": miles_mm / (miles_mm + prior_weight_mm),
    }
