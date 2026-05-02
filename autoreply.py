from __future__ import annotations

import re
from datetime import datetime


AUTO_REPLY_PATTERNS = [
    r"i('m| am) (currently )?unavailable",
    r"will (get back|reply|respond) (to you )?soon",
    r"thank you for (contacting|reaching out|messaging)",
    r"out of (office|town)",
    r"(busy|in a meeting) right now",
    r"our team will respond shortly",
    r"dhanyavaad",
]


def _looks_short_and_instant(body: str, received_at: datetime | None, sent_at: datetime | None) -> bool:
    if not received_at or not sent_at:
        return False
    delta = (received_at - sent_at).total_seconds()
    if delta < 0:
        return False
    words = len(body.split())
    return delta <= 30 and words <= 6 and "?" not in body


def is_auto_reply(body: str, received_at: datetime | None = None, sent_at: datetime | None = None) -> bool:
    normalized = body.lower().strip()
    if _looks_short_and_instant(normalized, received_at, sent_at):
        return True
    return any(re.search(pattern, normalized) for pattern in AUTO_REPLY_PATTERNS)
