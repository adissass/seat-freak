# Database

- `migrations/`: Alembic migrations (config in `/alembic.ini`). Apply with `backend/.venv/bin/alembic upgrade head`. After changing models, run `alembic revision --autogenerate -m "..."`, review the result, and run `alembic check`.
- `seeds/seed.py`: demo data (`python -m backend.cli seed [--reset]`).
- `schema.sql`: plain SQL export of the current schema plus the `sources` reference rows, regenerated with `python -m backend.cli export-schema --docker seatfreak-db`.

See [`docs/schema.md`](../docs/schema.md) for the ER diagram and design notes.
