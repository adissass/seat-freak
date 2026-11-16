# Seed data

`seed.py` loads a deterministic demo dataset: users, real Blacksburg/Roanoke venues and theaters with fictional events, 20 real movies from the TMDB snapshot in `tmdb_movies.json` (contributed by Nate Obcemea), price history, showtimes, watchlists, alerts and orders. Dates are relative to today, so the demo stays current.

```bash
backend/.venv/bin/python -m backend.cli seed           # refuses to run if users already exist
backend/.venv/bin/python -m backend.cli seed --reset   # truncate everything (except sources) and reseed
```

All seeded prices use source `seed`. They are estimates, not real prices. Movie prices are set per theater and format, with matinee pricing before 16:00. Keep seed data free of real credentials and personal information.
