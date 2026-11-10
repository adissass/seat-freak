# Backend

FastAPI app. Run it from the repository root:

```bash
backend/.venv/bin/uvicorn backend.main:app --reload
```

- `api/` route handlers, `schemas/` request/response models, `models/` SQLAlchemy tables
- `clients/` one client per external API behind the protocols in `clients/__init__.py`; `clients/base.py` handles throttling, retry with backoff on 429/5xx, and missing-credential detection
- `sync/` the sync job (`runner.py`), upserts (`events.py`, `movies.py`) and the cross-source matching rules (`matching.py`)
- `cli.py` `sync`, `seed` and `export-schema` commands (`python -m backend.cli --help`)

See the root README for setup and [`docs/schema.md`](../docs/schema.md) for the data model.
