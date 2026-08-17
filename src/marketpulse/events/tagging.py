from datetime import date, timedelta
from sqlalchemy import select
from marketpulse.db.engine import get_session
from marketpulse.db.models import MacroEvent


def tag_event_window(check_date: date, window_days: int = 1) -> dict:
    """
    Returns whether check_date falls within window_days of a known macro event.
    window_days=1 means: the event day itself, plus 1 day before/after (to catch pre-positioning
    and post-event drift, both of which are 'event-driven' in practice even if not the exact print day).
    """
    lower = check_date - timedelta(days=window_days)
    upper = check_date + timedelta(days=window_days)

    with get_session() as session:
        events = session.execute(
            select(MacroEvent).where(MacroEvent.date >= lower, MacroEvent.date <= upper)
        ).scalars().all()

    if not events:
        return {"date": str(check_date), "is_event_driven": False, "events": [], "explanation": "no scheduled catalyst — likely flow-driven"}

    return {
        "date": str(check_date),
        "is_event_driven": True,
        "events": [{"name": e.event_name, "date": str(e.date), "region": e.region} for e in events],
        "explanation": f"within {window_days} day(s) of: " + ", ".join(e.event_name for e in events),
    }
