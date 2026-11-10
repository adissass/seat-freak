BEGIN;

CREATE TABLE IF NOT EXISTS movie (
    movie_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tmdb_id BIGINT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    runtime_minutes INTEGER NOT NULL CHECK (runtime_minutes > 0),
    runtime_is_synthetic BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS showtime (
    showtime_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    movie_id BIGINT NOT NULL REFERENCES movie(movie_id),
    auditorium TEXT NOT NULL,
    starts_at TIMESTAMPTZ NOT NULL,
    UNIQUE (auditorium, starts_at)
);

COMMIT;
