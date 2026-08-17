from datetime import date
from marketpulse.db.engine import get_session
from marketpulse.db.models import MacroEvent

# Seed with known 2026 scheduled events — update periodically; these are public, published schedules.
KNOWN_EVENTS_2026 = [
    (date(2026, 1, 27), "FOMC Meeting", "US"),
    (date(2026, 1, 28), "FOMC Rate Decision", "US"),
    (date(2026, 3, 17), "FOMC Meeting", "US"),
    (date(2026, 3, 18), "FOMC Rate Decision", "US"),
    (date(2026, 1, 13), "US CPI Release", "US"),
    (date(2026, 2, 11), "US CPI Release", "US"),
    (date(2026, 2, 6), "RBI Monetary Policy", "IN"),
    (date(2026, 4, 8), "RBI Monetary Policy", "IN"),
    # Extend this list from federalreserve.gov/monetarypolicy and rbi.org.in calendars.
]


def seed_macro_events() -> int:
    with get_session() as session:
        existing_dates = {row[0] for row in session.query(MacroEvent.date).all()}
        added = 0
        for event_date, name, region in KNOWN_EVENTS_2026:
            if event_date not in existing_dates:
                session.add(MacroEvent(date=event_date, event_name=name, region=region))
                added += 1
        return added
