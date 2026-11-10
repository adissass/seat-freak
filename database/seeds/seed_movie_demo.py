import json
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlalchemy import create_engine, text

snapshot = Path(__file__).with_name("tmdb_movies.json")
movies = json.loads(snapshot.read_text())["results"][:20]

if len(movies) != 20:
    raise ValueError("Expected twenty movies.")

engine = create_engine(
    "postgresql+psycopg://postgres:movie_demo_local@localhost:55432/movie_demo"
)

runtimes = [100, 110, 120, 130, 140] * 4
first_day = datetime(2026, 11, 15, tzinfo=ZoneInfo("America/New_York"))

with engine.begin() as connection:
    for index, movie in enumerate(movies):
        movie_id = connection.execute(
            text("""
                INSERT INTO movie (tmdb_id, title, runtime_minutes)
                VALUES (:tmdb_id, :title, :runtime)
                ON CONFLICT (tmdb_id) DO UPDATE
                SET title = EXCLUDED.title,
                    runtime_minutes = EXCLUDED.runtime_minutes
                RETURNING movie_id
            """),
            {
                "tmdb_id": movie["id"],
                "title": movie["title"],
                "runtime": runtimes[index],
            },
        ).scalar_one()

        for hour in (14, 19):
            starts_at = (first_day + timedelta(days=index)).replace(hour=hour)
            connection.execute(
                text("""
                    INSERT INTO showtime (movie_id, auditorium, starts_at)
                    VALUES (:movie_id, :auditorium, :starts_at)
                    ON CONFLICT (auditorium, starts_at) DO UPDATE
                    SET movie_id = EXCLUDED.movie_id
                """),
                {
                    "movie_id": movie_id,
                    "auditorium": "Demo Cinema - Screen 1",
                    "starts_at": starts_at,
                },
            )

print("Seeded 20 movies and 40 showtimes.")
