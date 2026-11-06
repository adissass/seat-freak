# Database

Schema migrations are managed with Flask-Migrate/Alembic. After the first
SQLAlchemy models are added, run `flask --app backend db init` from the
repository root. Flask-Migrate creates `database/migrations/` for the generated
migration files.
