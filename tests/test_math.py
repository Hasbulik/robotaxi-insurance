import numpy as np
import pandas as pd
import pytest

from robotaxi import credibility, frequency, losscost, severity


def test_full_credibility_is_1082():
    assert round(credibility.full_credibility_standard(0.90, 0.05)) == 1082


def test_partial_credibility_square_root_rule():
    assert credibility.partial_credibility(270.5, 1082) == pytest.approx(0.5)
    assert credibility.partial_credibility(5000, 1082) == 1.0


def test_miles_needed():
    # 100 claims in 50M miles -> 2 per M; 1082 claims need 541M miles, 491M more.
    m = credibility.miles_to_full_credibility(100, 50e6, 1082)
    assert m["miles_needed"] == pytest.approx(541e6)
    assert m["additional_miles"] == pytest.approx(491e6)


def test_gamma_poisson_is_credibility_weighted():
    post = credibility.gamma_poisson_update(prior_rate_pmm=4.0, prior_weight_mm=5, n_claims=10, miles_mm=20)
    z = 20 / 25
    assert post["posterior_mean"] == pytest.approx(z * 0.5 + (1 - z) * 4.0)
    assert post["post_low"] < post["posterior_mean"] < post["post_high"]


def test_garwood_interval_known_values():
    # Exact 95% interval for 0 events is (0, 3.689); for 10 events (4.795, 18.390).
    lo, hi = frequency.poisson_ci([0, 10], [1, 1])
    assert lo[0] == 0 and hi[0] == pytest.approx(3.689, abs=1e-3)
    assert lo[1] == pytest.approx(4.795, abs=1e-3) and hi[1] == pytest.approx(18.390, abs=1e-3)


def test_lognormal_matches_mean_and_cv():
    d = severity.Lognormal.from_mean_cv(25000, 2.5)
    assert d.mean == pytest.approx(25000) and d.cv == pytest.approx(2.5)
    s = d.sample(np.random.default_rng(0), 2_000_000)
    assert s.mean() == pytest.approx(25000, rel=0.03)


def test_trend_factor():
    assert severity.trend_factor("2023-10-01", "2024-09-30", 0.05) == pytest.approx(1.05, abs=1e-3)


def test_loss_cost_hand_calc():
    p = losscost.Pricing(pd_mean=6000, bi_mean=30000, at_fault_share=0.5)
    # 2 crashes PMM x $6,000 + 0.5 injury PMM x $30,000 = $27,000 per M miles; x 0.5 = $0.0135/mile
    assert p.loss_cost_per_mile(2.0, 0.5) == pytest.approx(0.0135)


def test_glm_recovers_rates():
    rng = np.random.default_rng(1)
    rows = []
    for market, rate in [("A", 2.0), ("B", 4.0)]:
        for k in range(12):
            miles = 5e6
            year = 2023 + k / 4
            lam = rate * 0.9 ** (year - 2024.4) * miles / 1e6
            rows.append({"market": market, "year": year, "miles": miles, "crashes": rng.poisson(lam)})
    out = frequency.fit_glm(pd.DataFrame(rows))
    t = out["tidy"].set_index("term")
    assert t.loc["C(market)[T.B]", "rate_ratio"] == pytest.approx(2.0, rel=0.2)
    assert t.loc["year_c", "rate_ratio"] == pytest.approx(0.9, abs=0.08)
    assert out["lr_tests"]["C(market)"]["p_value"] < 0.001


def test_bootstrap_centered():
    rng = np.random.default_rng(2)
    a, i = losscost.bootstrap_av_rates(200, 40, 100e6, 20000, rng)
    assert a.mean() == pytest.approx(2.0, rel=0.02) and i.mean() == pytest.approx(0.4, rel=0.03)
    assert (i <= a).all()


def test_miles_by_period_differences_cumulative(cfg):
    from robotaxi import waymo_hub
    h = pd.DataFrame({"market": ["Phoenix"] * 3, "data_through": pd.to_datetime(["2024-06-30", "2024-09-30", "2024-12-31"]),
                      "cum_miles": [10e6, 14e6, 20e6]})
    p = waymo_hub.miles_by_period(h)
    assert p["miles"].tolist() == [10e6, 4e6, 6e6]
    assert p["launch_period"].tolist() == [True, False, False]
    assert p.loc[1, "period_start"] == pd.Timestamp("2024-07-01")


def test_miles_going_down_is_an_error():
    from robotaxi import waymo_hub
    h = pd.DataFrame({"market": ["X", "X"], "data_through": pd.to_datetime(["2024-06-30", "2024-09-30"]),
                      "cum_miles": [10e6, 9e6]})
    with pytest.raises(ValueError):
        waymo_hub.miles_by_period(h)
