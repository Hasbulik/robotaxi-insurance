"""Paths and the assumptions file."""
from __future__ import annotations

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
DATA_RAW = ROOT / "data" / "raw"
RESULTS = ROOT / "results"
FIGURES = ROOT / "figures"
ASSUMPTIONS = ROOT / "config" / "assumptions.yaml"


def load_assumptions(path: Path | str = ASSUMPTIONS) -> dict:
    with open(path) as f:
        return yaml.safe_load(f)
