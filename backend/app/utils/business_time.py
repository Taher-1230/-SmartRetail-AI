from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

BUSINESS_ZONE = ZoneInfo("Asia/Kolkata")


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def business_date(timestamp: datetime | None = None) -> date:
    value = timestamp or utc_now()
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(BUSINESS_ZONE).date()


def business_range(start: date, end: date) -> tuple[datetime, datetime]:
    if start > end:
        raise ValueError("Start date must precede or equal end date.")
    first = datetime.combine(start, time.min, BUSINESS_ZONE)
    last = datetime.combine(end + timedelta(days=1), time.min, BUSINESS_ZONE)
    return first.astimezone(timezone.utc), last.astimezone(timezone.utc)
