from collections.abc import Sequence

from sqlalchemy import bindparam, text
from sqlalchemy.orm import Session

EVALUATE_ALERTS_SQL = """
WITH pending AS (
    SELECT * FROM price_alerts
    WHERE is_active AND triggered_at IS NULL {only}
),
candidates AS (
    SELECT pa.id AS alert_id, cl.id AS listing_id, cl.min_price, cl.fetched_at
    FROM pending pa
    JOIN current_listings cl ON cl.event_id = pa.event_id
    JOIN events e ON e.id = cl.event_id
    WHERE e.starts_at + CASE WHEN e.time_tba THEN interval '1 day' ELSE interval '0' END > now()
      AND e.status <> 'cancelled'
      AND cl.currency = pa.currency AND cl.min_price <= pa.target_price
    UNION ALL
    SELECT pa.id, cl.id, cl.min_price, cl.fetched_at
    FROM pending pa
    JOIN showtimes s ON s.movie_id = pa.movie_id
    JOIN current_listings cl ON cl.showtime_id = s.id
    WHERE s.starts_at > now()
      AND cl.currency = pa.currency AND cl.min_price <= pa.target_price
),
best AS (
    SELECT DISTINCT ON (alert_id) alert_id, listing_id
    FROM candidates
    ORDER BY alert_id, min_price, fetched_at DESC, listing_id
)
UPDATE price_alerts pa
SET triggered_at = now(), triggered_listing_id = best.listing_id
FROM best
WHERE pa.id = best.alert_id
RETURNING pa.id
"""

ALL_ALERTS = text(EVALUATE_ALERTS_SQL.format(only=""))
SOME_ALERTS = text(EVALUATE_ALERTS_SQL.format(only="AND id IN :ids")).bindparams(bindparam("ids", expanding=True))


def evaluate_alerts(session: Session, alert_ids: Sequence[int] | None = None) -> list[int]:
    if alert_ids is not None and not alert_ids:
        return []
    statement = ALL_ALERTS if alert_ids is None else SOME_ALERTS.bindparams(ids=list(alert_ids))
    triggered = sorted(session.execute(statement).scalars())
    session.flush()
    return triggered
