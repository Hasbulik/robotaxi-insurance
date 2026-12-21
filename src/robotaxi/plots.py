"""Static charts for the README and report. Two series: robotaxi (blue) and human benchmark (orange)."""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

AV = "#257de0"
HUMAN = "#f47230"
TEXT = "#191919"
MUTED = "#666666"
GRID = "#e6e6e6"


def _style(ax):
    for s in ["top", "right", "left"]:
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(colors=MUTED, length=0)
    ax.xaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def interval_chart(df: pd.DataFrame, value: str, low: str, high: str, xlabel: str, title: str,
                   path, fmt=lambda v: f"{v:.2f}", row_height: float = 0.62, width: float = 7.5):
    """Dot-and-interval chart: one row per market, robotaxi and human side by side.

    df columns: market, who ('Robotaxi' / 'Human benchmark'), value, low, high.
    """
    markets = list(dict.fromkeys(df["market"]))
    fig, ax = plt.subplots(figsize=(width, row_height * len(markets) + 1.5), dpi=200)
    y = np.arange(len(markets))[::-1]
    for who, color, dy in [("Robotaxi", AV, 0.15), ("Human benchmark", HUMAN, -0.15)]:
        d = df[df["who"] == who].set_index("market").reindex(markets)
        ax.hlines(y + dy, d[low], d[high], color=color, linewidth=2, alpha=0.9)
        ax.scatter(d[value], y + dy, s=42, color=color, edgecolor="white", linewidth=1.5, zorder=3, label=who)
        for yi, v, h in zip(y + dy, d[value], d[high]):
            if np.isfinite(v):
                ax.text(h if np.isfinite(h) else v, yi, "  " + fmt(v), va="center", fontsize=7.5, color=TEXT)
    ax.set_yticks(y, markets, color=TEXT, fontsize=9)
    ax.set_xlabel(xlabel, color=MUTED, fontsize=9)
    ax.set_xlim(0, np.nanmax(df[[value, high]].to_numpy(dtype=float)) * 1.18)
    ax.set_ylim(-0.6, len(markets) - 0.4)
    ax.set_title(title, loc="left", color=TEXT, fontsize=11, fontweight="bold", pad=22)
    _style(ax)
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1.0), ncol=2, frameon=False, fontsize=8,
              labelcolor=TEXT, handletextpad=0.3, borderaxespad=0.2)
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)


def scenario_chart(scen: pd.DataFrame, path):
    """Horizontal bars: robotaxi loss cost as % of human, per scenario, with a 100% reference line."""
    fig, ax = plt.subplots(figsize=(7.5, 0.5 * len(scen) + 1.3), dpi=200)
    y = np.arange(len(scen))[::-1]
    pct = scen["robotaxi_pct_of_human"].values * 100
    ax.barh(y, pct, height=0.55, color=AV)
    for yi, v in zip(y, pct):
        ax.text(v, yi, f"  {v:.0f}%", va="center", fontsize=8, color=TEXT)
    ax.axvline(100, color=MUTED, linewidth=1, linestyle="--")
    ax.text(100, y.max() + 0.55, " human driver = 100%", color=MUTED, fontsize=7.5, va="bottom")
    ax.set_yticks(y, scen["scenario"], color=TEXT, fontsize=8.5)
    ax.set_xlabel("Robotaxi liability loss cost as % of human benchmark", color=MUTED, fontsize=9)
    ax.set_xlim(0, max(110, pct.max() * 1.15))
    ax.set_title("Scenario tests (all markets)", loc="left", color=TEXT, fontsize=11, fontweight="bold")
    _style(ax)
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
