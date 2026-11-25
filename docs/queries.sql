-- Seat Freak: showcase queries
-- Run against a seeded database:  psql "$DATABASE_URL_PSQL" -f docs/queries.sql
-- current_listings is a view holding the latest snapshot per (event or showtime, source).
-- available_listings narrows it to sellers still selling (see docs/schema.md, "Seller availability").
-- Actionable queries (what can be bought or alerted on now) read available_listings;
-- historical queries read ticket_listings or current_listings and include sellers that stopped selling.


-- 1. Cheapest upcoming event in each top-level category over the next 7 days. (actionable)
WITH event_prices AS (
    SELECT e.id, e.name, e.starts_at, v.city,
           COALESCE(parent.name, c.name) AS category,
           best.cheapest
    FROM events e
    JOIN venues v ON v.id = e.venue_id
    JOIN categories c ON c.id = e.category_id
    LEFT JOIN categories parent ON parent.id = c.parent_id
    CROSS JOIN LATERAL (
        SELECT MIN(cl.min_price) AS cheapest FROM available_listings cl WHERE cl.event_id = e.id
    ) best
    WHERE e.starts_at BETWEEN now() AND now() + interval '7 days'
      AND e.status <> 'cancelled'
      AND best.cheapest IS NOT NULL
)
SELECT DISTINCT ON (category) category, name, city, starts_at, cheapest
FROM event_prices
ORDER BY category, cheapest, starts_at;


-- 2. Biggest price drops: first vs. latest snapshot per event and source. (historical)
SELECT e.name, h.source_code, h.first_price, h.latest_price,
       h.first_price - h.latest_price AS dropped_by,
       ROUND(100.0 * (h.first_price - h.latest_price) / h.first_price, 1) AS pct_drop,
       h.snapshots
FROM (
    SELECT DISTINCT event_id, source_code,
           FIRST_VALUE(min_price) OVER w AS first_price,
           LAST_VALUE(min_price)  OVER w AS latest_price,
           COUNT(*)               OVER w AS snapshots
    FROM ticket_listings
    WHERE event_id IS NOT NULL
    WINDOW w AS (PARTITION BY event_id, source_code ORDER BY fetched_at
                 ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING)
) h
JOIN events e ON e.id = h.event_id
WHERE h.latest_price < h.first_price
ORDER BY pct_drop DESC
LIMIT 10;


-- 3. Daily price trend for one event (lowest price seen each day, with day-over-day change). (historical)
SELECT day, low, low - LAG(low) OVER (ORDER BY day) AS change
FROM (
    SELECT date_trunc('day', fetched_at)::date AS day, MIN(min_price) AS low
    FROM ticket_listings
    WHERE event_id = (SELECT id FROM events ORDER BY starts_at LIMIT 1 OFFSET 1)
    GROUP BY 1
) daily
ORDER BY day;


-- 4. Most-saved upcoming events, with how many savers also set a price alert.
SELECT e.name, e.starts_at,
       COUNT(DISTINCT s.user_id) AS saves,
       COUNT(DISTINCT pa.user_id) AS alerting_users
FROM events e
JOIN saved_items s ON s.event_id = e.id
LEFT JOIN price_alerts pa ON pa.event_id = e.id AND pa.user_id = s.user_id
WHERE e.starts_at > now()
GROUP BY e.id
ORDER BY saves DESC, e.starts_at
LIMIT 10;


-- 5. Side-by-side latest stored price per source for events listed by more than one source.
--    (historical: includes sellers that stopped selling; query 1 shows actionable prices)
SELECT e.name,
       MIN(cl.min_price) FILTER (WHERE cl.source_code = 'ticketmaster') AS ticketmaster,
       MIN(cl.min_price) FILTER (WHERE cl.source_code = 'seatgeek')     AS seatgeek,
       MIN(cl.min_price) FILTER (WHERE cl.source_code = 'seed')         AS seed_estimate,
       MIN(cl.min_price) AS best_price
FROM events e
JOIN current_listings cl ON cl.event_id = e.id
GROUP BY e.id
HAVING COUNT(DISTINCT cl.source_code) > 1
ORDER BY e.starts_at;


-- 6. Canonical events that were merged from several external sources (cross-source matching).
SELECT e.id, e.name, v.name AS venue,
       STRING_AGG(es.source_code || ':' || es.external_id, ', ' ORDER BY es.source_code) AS source_ids
FROM events e
JOIN venues v ON v.id = e.venue_id
JOIN event_sources es ON es.event_id = e.id
GROUP BY e.id, v.name
HAVING COUNT(*) > 1;


-- 7. (actionable) Cheapest showtime per movie in the next 7 days, nearest theater to downtown Blacksburg
--    breaking price ties, then the soonest start.
WITH origin AS (SELECT radians(37.2296) AS lat, radians(-80.4139) AS lon),
options AS (
    SELECT m.title, t.name AS theater, s.format, s.starts_at, cl.min_price, cl.source_code,
           ROUND((2 * 3958.8 * asin(sqrt(
               power(sin((radians(t.latitude) - o.lat) / 2), 2)
               + cos(o.lat) * cos(radians(t.latitude)) * power(sin((radians(t.longitude) - o.lon) / 2), 2)
           )))::numeric, 1) AS miles
    FROM showtimes s
    JOIN movies m ON m.id = s.movie_id
    JOIN theaters t ON t.id = s.theater_id
    JOIN available_listings cl ON cl.showtime_id = s.id
    CROSS JOIN origin o
    WHERE s.starts_at BETWEEN now() AND now() + interval '7 days'
)
SELECT DISTINCT ON (title) title, theater, format, starts_at, min_price, source_code, miles
FROM options
ORDER BY title, min_price, miles, starts_at;


-- 8. Seed movie pricing grid: average estimated price by theater and format, matinee vs. evening. (historical)
SELECT t.name AS theater, s.format,
       ROUND(AVG(cl.min_price) FILTER (WHERE (s.starts_at AT TIME ZONE 'America/New_York')::time < '16:00'), 2) AS matinee,
       ROUND(AVG(cl.min_price) FILTER (WHERE (s.starts_at AT TIME ZONE 'America/New_York')::time >= '16:00'), 2) AS evening
FROM showtimes s
JOIN theaters t ON t.id = s.theater_id
JOIN current_listings cl ON cl.showtime_id = s.id AND cl.source_code = 'seed'
GROUP BY t.name, s.format
ORDER BY t.name, s.format;


-- 9. Spending per user on confirmed simulated orders (users with no orders show zero).
SELECT u.display_name,
       COUNT(o.id) AS orders,
       COALESCE(SUM(o.quantity), 0) AS tickets,
       COALESCE(SUM(o.quantity * o.unit_price), 0) AS total_spent
FROM users u
LEFT JOIN orders o ON o.user_id = u.id AND o.status = 'confirmed'
GROUP BY u.id
ORDER BY total_spent DESC;


-- 10. Active alerts that have not fired yet, and how far the best available price is from the target. (actionable)
SELECT u.display_name, COALESCE(e.name, m.title) AS item, pa.target_price,
       best.price AS current_best, best.price - pa.target_price AS gap
FROM price_alerts pa
JOIN users u ON u.id = pa.user_id
LEFT JOIN events e ON e.id = pa.event_id
LEFT JOIN movies m ON m.id = pa.movie_id
CROSS JOIN LATERAL (
    SELECT MIN(cl.min_price) AS price
    FROM available_listings cl
    LEFT JOIN showtimes s ON s.id = cl.showtime_id
    WHERE cl.event_id = pa.event_id
       OR (s.movie_id = pa.movie_id AND s.starts_at > now())
) best
WHERE pa.is_active AND pa.triggered_at IS NULL
ORDER BY gap NULLS LAST;


-- 11. Category tree with upcoming event counts (recursive CTE).
WITH RECURSIVE tree AS (
    SELECT id, name, parent_id, name::text AS path, 0 AS depth
    FROM categories WHERE parent_id IS NULL
    UNION ALL
    SELECT c.id, c.name, c.parent_id, tree.path || ' > ' || c.name, tree.depth + 1
    FROM categories c JOIN tree ON c.parent_id = tree.id
)
SELECT repeat('  ', t.depth) || t.name AS category,
       (SELECT COUNT(*) FROM events e
        JOIN categories c ON c.id = e.category_id
        WHERE (c.id = t.id OR c.parent_id = t.id) AND e.starts_at > now()) AS upcoming_events
FROM tree t
ORDER BY t.path;


-- 12. Cache freshness: which sources are due for a refresh (events older than 6 hours).
SELECT source_code,
       COUNT(*) AS tracked_events,
       COUNT(*) FILTER (WHERE fetched_at < now() - interval '6 hours') AS stale,
       MAX(fetched_at) AS last_fetch
FROM event_sources
GROUP BY source_code
ORDER BY source_code;
