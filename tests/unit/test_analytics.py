import pandas as pd
import numpy as np
from marketpulse.analytics.spreads import yield_spread
from marketpulse.analytics.zscore import rolling_zscore, latest_zscore_with_confidence


def test_yield_spread_hand_computed():
    short = pd.Series([2.0, 2.1, 2.2])
    long = pd.Series([4.5, 4.4, 4.6])
    result = yield_spread(short, long)
    # Use approximate equality: 4.4 - 2.1 is not exactly 2.3 under IEEE 754 float arithmetic.
    np.testing.assert_allclose(result.tolist(), [2.5, 2.3, 2.4], rtol=0, atol=1e-9)


def test_zscore_confidence_extreme_flagged_high():
    # 60 stable points near 0, then one clear outlier
    values = [0.0] * 60 + [10.0]
    series = pd.Series(values)
    result = latest_zscore_with_confidence(series, window=252)
    assert result["confidence"] == "high"
    assert result["z_score"] > 2.0
