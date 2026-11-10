# Load test

Locust exercises the read-heavy endpoints against a database with ~10k events and ~100k price snapshots: event search (city with price sort, category with budget, upcoming pages), event detail, and cheapest for events and movies.

```bash
# 1. Build a separate load-test database
psql "postgresql://seatfreak:seatfreak@localhost:5433/postgres" -c "CREATE DATABASE seatfreak_load"
export DATABASE_URL=postgresql+psycopg://seatfreak:seatfreak@localhost:5433/seatfreak_load
backend/.venv/bin/alembic upgrade head
backend/.venv/bin/python -m database.seeds.seed
backend/.venv/bin/python -m database.seeds.bulk --events 10000
psql "postgresql://seatfreak:seatfreak@localhost:5433/seatfreak_load" -c "VACUUM ANALYZE"

# 2. Serve the API against it (4 worker processes)
backend/.venv/bin/uvicorn backend.main:app --port 8001 --workers 4

# 3. In another terminal, run Locust headless for 60 s with 50 users
backend/.venv/bin/pip install -r loadtest/requirements.txt
backend/.venv/bin/locust -f loadtest/locustfile.py --host http://127.0.0.1:8001 \
    --headless -u 50 -r 10 -t 60s --csv loadtest/results/run
```

Per-endpoint p50/p95/p99 latencies and failure counts are written to `loadtest/results/run_stats.csv`. Results are git-ignored.
