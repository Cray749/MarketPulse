from abc import ABC, abstractmethod
from datetime import date
import pandas as pd


class Fetcher(ABC):
    """Every fetcher returns a DataFrame with exactly columns: date, value."""

    @abstractmethod
    def fetch(self, ticker: str, start: date, end: date) -> pd.DataFrame:
        ...
