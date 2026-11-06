# Seat Freak

A ticket booking platform for movies, concerts, and sports events, developed for **CS4604: Database Management Systems** at Virginia Tech.

## Stack

- **Frontend:** React, TypeScript, Vite, Tailwind CSS, shadcn/ui
- **Backend:** Flask, SQLAlchemy, Flask-Migrate
- **Database:** PostgreSQL
- **API:** REST with JSON

## Run locally

### Requirements

Install Git, Node.js (LTS), Python 3.11+, and PostgreSQL.

### Get the code

```bash
git clone https://github.com/adissass/seat-freak.git
cd seat-freak
```

Run the remaining commands from the `seat-freak` repository root unless noted.

### Configure PostgreSQL

Create a local role and database if you have not already:

```bash
createuser --pwprompt seat_freak
createdb --owner=seat_freak seat_freak
```

Copy `.env.example` to `.env` and set `DATABASE_URL` to a SQLAlchemy URL. Use the password you chose for the PostgreSQL role:

```env
DATABASE_URL=postgresql+psycopg://seat_freak:<your-password>@localhost:5432/seat_freak
```

If the password contains URL-reserved characters such as `@`, encode them in the URL. Keep `.env` local; never commit passwords, API keys, or other secrets.

### Install dependencies

Create the backend environment and install its dependencies:

```bash
python3 -m venv .venv
./.venv/bin/python -m pip install -r backend/requirements.txt
```

Install the frontend dependencies:

```bash
npm --prefix frontend ci
```

### Start the app

In one terminal, start Flask:

```bash
./.venv/bin/python -m flask --app backend run --debug
```

In another terminal, start Vite:

```bash
npm --prefix frontend run dev
```

Open the URL printed by Vite. The Flask health endpoint is `http://127.0.0.1:5000/api/health` and should return `{"status":"ok"}`.

### Check the database connection

The health endpoint confirms Flask is running but does not query PostgreSQL. Open the Flask shell:

```bash
./.venv/bin/python -m flask --app backend shell
```

At the Python prompt, run:

```python
from sqlalchemy import text
from backend import db

db.session.execute(text("SELECT 1")).scalar_one()
```

It should return `1`. Type `exit()` to leave the shell.

## Project workflow

Work on an Issue from the GitHub Project board, assign it to yourself, and move it to **In Progress**. Start a branch from the latest `main`; do not push directly to `main`:

```bash
git switch main
git pull --ff-only
git switch -c feature/issue-4-event-search
```

Use `feature/`, `fix/`, `docs/`, or `chore/` prefixes and include the Issue number when applicable. Use commit prefixes such as `feat:`, `fix:`, `docs:`, `chore:`, `refactor:`, and `test:`. Open a focused pull request to `main`, reference its Issue (for example, `Closes #4`), explain how it was checked, and request at least one teammate review. Move the Issue to **Done** after the change is reviewed and merged.

## Repository layout

```text
frontend/              React + TypeScript app
backend/               Flask app and SQLAlchemy setup
database/migrations/   Flask-Migrate/Alembic migrations
database/seeds/        Reproducible sample data
docs/design/           Approved database design documents
.github/               GitHub templates and workflows
.env.example           Local configuration template
```

PostgreSQL is the project database. Keep schema changes reproducible in migrations, seed scripts in `database/seeds/`, and document changes to the agreed design. See [Issue #2](https://github.com/adissass/seat-freak/issues/2) for the initial database implementation. The current app is a starter scaffold; booking features and database models are not implemented yet.

## Links

- [GitHub Issues](https://github.com/adissass/seat-freak/issues) · [Pull requests](https://github.com/adissass/seat-freak/pulls)
- [React](https://react.dev/) · [Flask](https://flask.palletsprojects.com/) · [PostgreSQL](https://www.postgresql.org/docs/)
