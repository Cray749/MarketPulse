import pandas as pd
from datetime import date, timedelta
from marketpulse.etl.clean import flag_stale, remove_outliers_mad


def test_flag_stale_detects_gap():
    dates = [date(2026, 1, 1) + timedelta(days=i) for i in [0, 1, 2, 10]]  # 8-day gap before last row
    df = pd.DataFrame({"date": dates, "value": [4.1, 4.15, 4.12, 4.20]})
    result = flag_stale(df, max_gap_days=5)
    assert result["is_stale"].tolist() == [False, False, False, True]


def test_remove_outliers_flags_fat_finger():
    values = [4.1, 4.12, 4.15, 4.11, 41.5, 4.13, 4.14] * 4  # one fat-fingered 10x value, repeated pattern for rolling window
    df = pd.DataFrame({"date": pd.date_range("2026-01-01", periods=len(values)), "value": values})
    result = remove_outliers_mad(df, threshold=8.0)
    assert result["is_outlier"].sum() >= 1
