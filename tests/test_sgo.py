import pandas as pd
import pytest

from robotaxi import sgo


def _raw(rows):
    base = {"Report ID": "", "Report Version": 1, "Reporting Entity": "Waymo LLC", "Operating Entity": "Waymo LLC",
            "Make": "Jaguar", "Same Incident ID": "", "Incident Date": "MAR-2024", "City": "PHOENIX", "State": "AZ",
            "Driver / Operator Type": "None", "Highest Injury Severity Alleged": "No Injuries Reported",
            "SV Any Air Bags Deployed?": "No", "CP Any Air Bags Deployed?": "No"}
    return pd.DataFrame([{**base, **r} for r in rows])


def test_keeps_latest_version(cfg):
    raw = _raw([{"Report ID": "A", "Report Version": 1, "Highest Injury Severity Alleged": "No Injuries Reported"},
                {"Report ID": "A", "Report Version": 3, "Highest Injury Severity Alleged": "Minor"},
                {"Report ID": "A", "Report Version": 2}])
    out, _ = sgo.clean_sgo(raw, cfg["markets"])
    assert len(out) == 1
    assert out.loc[0, "severity"] == "injury"


def test_version_compared_as_number_not_text(cfg):
    raw = _raw([{"Report ID": "A", "Report Version": "9"}, {"Report ID": "A", "Report Version": "10",
                                                            "Highest Injury Severity Alleged": "Serious"}])
    out, _ = sgo.clean_sgo(raw, cfg["markets"])
    assert out.loc[0, "severity"] == "serious_fatal"


def test_same_incident_collapsed_preferring_operator(cfg):
    raw = _raw([{"Report ID": "A", "Same Incident ID": "X1", "Reporting Entity": "Jaguar Land Rover"},
                {"Report ID": "B", "Same Incident ID": "X1", "Highest Injury Severity Alleged": "Minor"},
                {"Report ID": "C"}])
    out, audit = sgo.clean_sgo(raw, cfg["markets"])
    assert len(out) == 2
    assert "B" in set(out["report_id"]) and "A" not in set(out["report_id"])


def test_driverless_filter():
    t = pd.Series(["None", "Remote (Commercial / Test)", "In-Vehicle (Commercial / Test)", "Unknown", None,
                   "In-Vehicle and Remote (Commercial / Test)"])
    assert sgo.is_driverless(t).tolist() == [True, True, False, False, False, False]


def test_operator_filter_and_airbag(cfg):
    raw = _raw([{"Report ID": "A", "SV Any Air Bags Deployed?": "Yes"},
                {"Report ID": "B", "Reporting Entity": "Zoox", "Operating Entity": "Zoox", "Make": "Zoox"}])
    out, _ = sgo.clean_sgo(raw, cfg["markets"], operator="waymo")
    assert list(out["report_id"]) == ["A"] and bool(out.loc[0, "airbag"])


def test_markets(cfg):
    raw = _raw([{"Report ID": "1", "City": "Santa Monica", "State": "CA"},
                {"Report ID": "2", "City": "Daly City", "State": "CA"},
                {"Report ID": "3", "City": "Tempe", "State": "AZ"},
                {"Report ID": "4", "City": "Seattle", "State": "WA"}])
    out, _ = sgo.clean_sgo(raw, cfg["markets"])
    m = dict(zip(out["report_id"], out["market"]))
    assert m["1"] == "Los Angeles" and m["2"] == "SF Bay Area" and m["3"] == "Phoenix"
    assert pd.isna(m["4"])


def test_missing_column_error_lists_columns(cfg):
    with pytest.raises(KeyError, match="Columns found"):
        sgo.clean_sgo(pd.DataFrame({"foo": [1]}), cfg["markets"])


def test_incident_date_formats():
    df = pd.DataFrame({"incident_date": ["MAR-2024", "2024-05-17", "bad"]})
    d = sgo.parse_incident_date(df)
    assert d[0] == pd.Timestamp("2024-03-01") and d[1] == pd.Timestamp("2024-05-17") and pd.isna(d[2])


def test_reading_csv_keeps_none_driver_type(tmp_path, cfg):
    p = tmp_path / "x.csv"
    _raw([{"Report ID": "A"}]).to_csv(p, index=False)
    out, _ = sgo.clean_sgo(sgo.read_sgo_files([p]), cfg["markets"])
    assert len(out) == 1


def test_third_amendment_fields(cfg):
    raw = _raw([{"Report ID": "A", "Highest Injury Severity Alleged": "Minor W/ Hospitalization",
                 "Any Air Bags Deployed?": "Yes Crash Partner, No Subject Vehicle", "Engagement Status": "Verified Engaged"},
                {"Report ID": "B", "Highest Injury Severity Alleged": "Property Damage. No Injured Reported",
                 "Any Air Bags Deployed?": "No Subject Vehicle, No Crash Partner", "Engagement Status": "Verified Engaged"},
                {"Report ID": "C", "Engagement Status": "Verified Not Engaged"}])
    out, _ = sgo.clean_sgo(raw, cfg["markets"])
    out = out.set_index("report_id")
    assert list(out.index) == ["A", "B"]
    assert out.loc["A", "severity"] == "injury" and bool(out.loc["A", "airbag"])
    assert out.loc["B", "severity"] == "pdo" and not bool(out.loc["B", "airbag"])
