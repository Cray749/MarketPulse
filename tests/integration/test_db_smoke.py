from datetime import date
import pandas as pd
from marketpulse.db.repository import get_or_create_instrument, upsert_raw_prices, get_raw_prices


def test_db_roundtrip(isolated_db):
    inst_id = get_or_create_instrument("US10Y", "US 10Y Treasury Yield", "yield", "FRED", "DGS10")
    df = pd.DataFrame({"date": [date(2026, 1, 2)], "value": [4.15]})
    upsert_raw_prices(inst_id, df)
    result = get_raw_prices("US10Y")
    assert len(result) == 1
    assert result.iloc[0]["value"] == 4.15
