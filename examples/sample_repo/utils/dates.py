from datetime import datetime


def parse_date(text: str) -> datetime:
    """Parse a YYYY-MM-DD date string."""
    return datetime.strptime(text, "%Y-%m-%d")


def days_between(start, end) -> int:
    """Whole days from start to end; accepts date strings or datetimes."""
    if isinstance(start, str):
        start = parse_date(start)
    if isinstance(end, str):
        end = parse_date(end)
    return (end - start).days


def format_due_date(date: datetime) -> str:
    """Format a due date for invoices, e.g. 05 Mar 2026."""
    return date.strftime("%d %b %Y")
