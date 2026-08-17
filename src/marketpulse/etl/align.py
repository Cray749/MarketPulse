import pandas as pd


def align_to_business_days(frames: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """
    frames: {instrument_code: df with columns [date, value]}
    Returns a single wide DataFrame indexed by date, forward-filled up to 3 days
    to bridge single-market holidays without smearing real multi-day gaps.
    """
    wide = None
    for code, df in frames.items():
        s = df.set_index(pd.to_datetime(df["date"]))["value"].rename(code)
        wide = s.to_frame() if wide is None else wide.join(s, how="outer")

    wide = wide.sort_index()
    wide = wide.ffill(limit=3)
    return wide
