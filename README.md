# Google Calendar Assistant

Describe an event in plain English, review the structured result, and confirm before it is created in Google Calendar.

**Status:** early development. The app starts, but has no features yet.

## Documents

- [PROJECT_BRIEF.md](PROJECT_BRIEF.md): requirements, architecture, security
- [PLAN.md](PLAN.md): tasks and progress
- [CLAUDE.md](CLAUDE.md): development rules

## Configuration

```bash
cp .env.example .env
```

Fill in the empty values. `.env` is ignored by Git; keep secrets only there. To start the app today, only `POSTGRES_USER`, `POSTGRES_PASSWORD` and `POSTGRES_DB` are required.

For Google sign-in and AI parsing credentials, follow [docs/google-setup.md](docs/google-setup.md).

## Run

```bash
docker compose up --build
```

- App: http://localhost:3000
- Health check: http://localhost:3000/api/health
- Sign in with Google: http://localhost:3000/api/auth/login (use `localhost`, not `127.0.0.1`)

On first start, and after pulling new migrations, update the database from a second terminal:

```bash
docker compose exec backend alembic upgrade head
```

## Backend tests

Some tests need PostgreSQL running. They use a separate database named `<POSTGRES_DB>_test`, created automatically.

```bash
docker compose up -d postgres
cd backend && uv run pytest
```

Changes under `backend/app` and `frontend/src` reload automatically. After changing dependencies or configuration files, run the command again.

`docker compose down` stops the app and keeps the database. Adding `--volumes` deletes the database.
