import numpy as np
import pandas as pd
from sklearn.decomposition import PCA
from marketpulse.logging_setup import get_logger

log = get_logger(__name__)


def decompose_curve(curve_df: pd.DataFrame, n_components: int = 3) -> dict:
    """
    curve_df: wide DataFrame, columns = tenors (e.g. US2Y, US5Y, US10Y, US30Y), index = date.
    Returns loadings + explained variance + the latest day's factor scores.

    Standard rates-desk convention:
      PC1 ~ level     (all tenors move together, same sign)
      PC2 ~ slope     (short end and long end move opposite signs)
      PC3 ~ curvature (belly moves opposite to both wings)
    We verify sign convention below rather than assuming sklearn's arbitrary sign.
    """
    clean = curve_df.dropna()
    if len(clean) < 30:
        raise ValueError(f"Insufficient history for PCA: {len(clean)} rows, need >= 30")

    changes = clean.diff().dropna()   # PCA on daily changes, not levels — levels are non-stationary
    pca = PCA(n_components=n_components)
    scores = pca.fit_transform(changes.values)
    loadings = pca.components_   # shape: (n_components, n_tenors)

    # Enforce sign convention: PC1 loadings should be predominantly positive (a "level" factor
    # means all tenors move the same direction). If sklearn returned the flipped sign, flip it back.
    if np.mean(loadings[0]) < 0:
        loadings[0] *= -1
        scores[:, 0] *= -1

    # PC2 (slope): by convention, short end and long end should have opposite sign.
    # If the short-tenor loading and long-tenor loading share a sign, flip PC2.
    if np.sign(loadings[1][0]) == np.sign(loadings[1][-1]):
        loadings[1] *= -1
        scores[:, 1] *= -1

    tenor_names = list(clean.columns)
    result = {
        "tenors": tenor_names,
        "explained_variance_ratio": pca.explained_variance_ratio_.tolist(),
        "loadings": {
            "level": dict(zip(tenor_names, loadings[0].tolist())),
            "slope": dict(zip(tenor_names, loadings[1].tolist())),
            "curvature": dict(zip(tenor_names, loadings[2].tolist())) if n_components >= 3 else None,
        },
        "latest_factor_scores": {
            "date": str(changes.index[-1].date()) if hasattr(changes.index[-1], "date") else str(changes.index[-1]),
            "level": float(scores[-1, 0]),
            "slope": float(scores[-1, 1]),
            "curvature": float(scores[-1, 2]) if n_components >= 3 else None,
        },
    }
    log.info("pca_decomposition_complete",
              variance_explained=round(sum(pca.explained_variance_ratio_[:3]), 3))
    return result
