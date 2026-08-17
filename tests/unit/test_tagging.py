from datetime import date
from marketpulse.events.tagging import tag_event_window
from marketpulse.events.seed_calendar import seed_macro_events
from marketpulse.db.engine import init_db


def test_event_tagging_hits_known_fomc_date(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path}/test_events.db")
    init_db()
    seed_macro_events()
    result = tag_event_window(date(2026, 1, 27), window_days=1)
    assert result["is_event_driven"] is True
    assert any("FOMC" in e["name"] for e in result["events"])


def test_event_tagging_misses_quiet_date(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path}/test_events2.db")
    init_db()
    seed_macro_events()
    result = tag_event_window(date(2026, 6, 15), window_days=1)
    assert result["is_event_driven"] is False
    assert result["explanation"] == "no scheduled catalyst — likely flow-driven"
