"""Clean NHTSA Standing General Order (SGO) incident reports for ADS vehicles.

Steps (project plan, step 2):
1. keep the latest version of each report,
2. collapse reports that describe the same incident (two companies can both report one crash),
3. keep fully driverless incidents only,
4. tag each incident by severity.

NHTSA has renamed columns between releases, so every column is looked up from a
list of known names. If none matches, the error lists the columns that exist.
"""
from __future__ import annotations

import re

import pandas as pd

COLUMNS: dict[str, list[str]] = {
    "report_id": ["Report ID"],
    "version": ["Report Version"],
    "reporting_entity": ["Reporting Entity"],
    "operating_entity": ["Operating Entity"],
    "make": ["Make"],
    "same_incident_id": ["Same Incident ID"],
    "incident_date": ["Incident Date"],
    "report_year": ["Report Year"],
    "report_month": ["Report Month"],
    "city": ["City"],
    "state": ["State"],
    "driver_type": ["Driver / Operator Type", "Driver/Operator Type", "Driver / Operator Type "],
    "engaged": ["Automation System Engaged?", "ADS Engaged?", "Automation System Engaged"],
    "injury": ["Highest Injury Severity Alleged", "Highest Injury Severity"],
    "sv_airbag": ["SV Any Air Bags Deployed?", "SV Any Air Bags Deployed"],
    "cp_airbag": ["CP Any Air Bags Deployed?", "CP Any Air Bags Deployed"],
    "any_airbag": ["Any Air Bags Deployed?"],          # third amendment (from June 2025)
    "engagement_status": ["Engagement Status"],       # third amendment (from June 2025)
    "crash_with": ["Crash With"],
    "submission_date": ["Report Submission Date"],
}
REQUIRED = ["report_id", "version", "city", "state", "driver_type", "injury"]

SEVERITY_ORDER = ["pdo", "injury", "serious_fatal"]


def _norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def standardize_columns(raw: pd.DataFrame) -> pd.DataFrame:
    """Rename raw NHTSA columns to short internal names; keep only known columns."""
    lookup = {_norm(c): c for c in raw.columns}
    rename = {}
    for key, candidates in COLUMNS.items():
        for cand in candidates:
            if _norm(cand) in lookup:
                rename[lookup[_norm(cand)]] = key
                break
    missing = [k for k in REQUIRED if k not in rename.values()]
    if missing:
        raise KeyError(
            f"SGO file is missing required fields {missing}. "
            f"Columns found: {list(raw.columns)}. Add the new name to sgo.COLUMNS."
        )
    out = raw[list(rename)].rename(columns=rename).copy()
    return out


def parse_incident_date(df: pd.DataFrame) -> pd.Series:
    """Incident date. NHTSA publishes it as 'MMM-YYYY' (day withheld) or a full date."""
    if "incident_date" in df:
        s = df["incident_date"].astype(str).str.strip()
        d = pd.to_datetime(s, format="%b-%Y", errors="coerce")
        d = d.fillna(pd.to_datetime(s, errors="coerce", format="mixed"))
    else:
        d = pd.Series(pd.NaT, index=df.index)
    if "report_year" in df and "report_month" in df:
        fallback = pd.to_datetime(
            df["report_year"].astype("Int64").astype(str) + "-"
            + df["report_month"].astype("Int64").astype(str) + "-01",
            errors="coerce",
        )
        d = d.fillna(fallback)
    return d


def latest_versions(df: pd.DataFrame) -> pd.DataFrame:
    """Keep the highest version of each report ID."""
    df = df.copy()
    df["version"] = pd.to_numeric(df["version"], errors="coerce").fillna(0)
    df = df.sort_values(["report_id", "version"])
    return df.drop_duplicates("report_id", keep="last")


def collapse_same_incident(df: pd.DataFrame) -> pd.DataFrame:
    """Two reporting entities can file on one crash; 'Same Incident ID' links them.

    Keep one row per incident, preferring the report filed by the operator.
    """
    if "same_incident_id" not in df:
        return df
    df = df.copy()
    sid = df["same_incident_id"].astype(str).str.strip()
    has_link = df["same_incident_id"].notna() & ~sid.isin(["", "nan", "None"])
    df["_key"] = df["report_id"].astype(str)
    df.loc[has_link, "_key"] = "SAME:" + sid[has_link]
    if "operating_entity" in df and "reporting_entity" in df:
        df["_is_operator"] = (
            df["reporting_entity"].astype(str).str.upper()
            == df["operating_entity"].astype(str).str.upper()
        )
    else:
        df["_is_operator"] = False
    df = df.sort_values(["_key", "_is_operator", "version"])
    out = df.drop_duplicates("_key", keep="last")
    return out.drop(columns=["_key", "_is_operator"])


def is_driverless(driver_type: pd.Series) -> pd.Series:
    """True when nobody was in the driver's seat (no in-vehicle operator)."""
    t = driver_type.astype(str).str.lower().str.strip()
    in_vehicle = t.str.contains("in-vehicle") | t.str.contains("in vehicle") | t.str.contains("onboard")
    unknown = t.isin(["", "nan", "unknown", "none reported"])
    no_driver = t.str.startswith("none") | t.str.contains("remote") | t.str.contains("no driver")
    return no_driver & ~in_vehicle & ~unknown


def tag_severity(df: pd.DataFrame) -> pd.DataFrame:
    """Add `severity` (pdo / injury / serious_fatal), `injury_unknown` and `airbag` flags."""
    df = df.copy()
    inj = df["injury"].astype(str).str.lower()
    serious = inj.str.contains("fatal") | inj.str.contains("serious")
    injury = inj.str.contains("minor") | inj.str.contains("moderate")
    df["severity"] = "pdo"
    df.loc[injury, "severity"] = "injury"
    df.loc[serious, "severity"] = "serious_fatal"
    df["injury_unknown"] = inj.str.contains("unknown") | inj.isin(["", "nan"])

    def yes(col: str) -> pd.Series:
        if col not in df:
            return pd.Series(False, index=df.index)
        return df[col].astype(str).str.strip().str.lower().str.contains(r"\byes\b")

    df["airbag"] = yes("sv_airbag") | yes("cp_airbag") | yes("any_airbag")
    df["any_injury"] = df["severity"] != "pdo"
    return df


def assign_market(df: pd.DataFrame, markets_cfg: dict) -> pd.DataFrame:
    df = df.copy()
    city = df["city"].astype(str).str.upper().str.strip()
    state = df["state"].astype(str).str.upper().str.strip()
    market = state.map(markets_cfg.get("state_default", {}))
    for st, overrides in (markets_cfg.get("city_overrides") or {}).items():
        for c, m in overrides.items():
            market[(state == st) & (city == c.upper())] = m
    df["market"] = market
    return df


def clean_sgo(raw: pd.DataFrame, markets_cfg: dict, operator: str | None = "waymo") -> tuple[pd.DataFrame, pd.DataFrame]:
    """Full cleaning pipeline. Returns (incidents, audit) where audit counts rows at each step."""
    audit = [("raw rows", len(raw))]
    df = standardize_columns(raw)
    df = latest_versions(df)
    audit.append(("latest version of each report", len(df)))
    df = collapse_same_incident(df)
    audit.append(("one row per incident", len(df)))
    if operator:
        ent = df.get("operating_entity", df.get("reporting_entity", pd.Series("", index=df.index)))
        ent = ent.fillna(df.get("reporting_entity", "")).astype(str)
        mask = ent.str.lower().str.contains(operator.lower())
        if "make" in df:
            mask |= df["make"].astype(str).str.lower().str.contains(operator.lower())
        df = df[mask]
        audit.append((f"operator contains '{operator}'", len(df)))
    df = df[is_driverless(df["driver_type"])]
    audit.append(("fully driverless (no in-vehicle operator)", len(df)))
    if "engagement_status" in df:
        not_engaged = df["engagement_status"].astype(str).str.lower().str.contains("not engaged")
        df = df[~not_engaged]
        audit.append(("drop 'Verified Not Engaged' (ADS off, e.g. parked)", len(df)))
    df = tag_severity(df)
    df = assign_market(df, markets_cfg)
    df["incident_month"] = parse_incident_date(df)
    return df.reset_index(drop=True), pd.DataFrame(audit, columns=["step", "rows"])


def read_sgo_files(paths) -> pd.DataFrame:
    """Read and stack one or more SGO ADS CSV files (the 2025 amendment split the archive)."""
    # keep_default_na=False: NHTSA writes "None" (no driver) and pandas would read it as missing.
    frames = [pd.read_csv(p, dtype=str, encoding_errors="replace", low_memory=False,
                          keep_default_na=False, na_values=[""]) for p in paths]
    return pd.concat(frames, ignore_index=True, sort=False)
