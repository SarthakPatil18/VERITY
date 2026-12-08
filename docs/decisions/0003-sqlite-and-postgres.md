# 0003 — SQLite locally, PostgreSQL by URL

Local research and tests use SQLite. The ORM and Alembic migration are the same ones a PostgreSQL `VERITY_DATABASE_URL` uses. Large frames and model binaries are files under the artifact directory so the database stays a metadata and provenance store.

Startup may call `create_all` for a scratch database. `alembic upgrade head` is the migration path and is tested against the metadata table set.
