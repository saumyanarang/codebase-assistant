# Codebase Assistant

Connect a GitHub repository, ask questions about its code in natural language,
and get answers with exact file and line citations. Python repositories only
for now.

## Status

Stage 1 (backend foundation and GitHub login) is in progress. The API runs
and connects to the database, but only has health checks so far.

- [x] 1. Repository setup
- [x] 2. FastAPI skeleton
- [x] 3. Managed PostgreSQL
- [x] 4. SQLAlchemy integration
- [x] 5. Alembic migrations
- [ ] 6. API in Docker (postponed until after Stage 1)
- [ ] 7. GitHub App registration
- [ ] 8. GitHub login
- [ ] 9. Sessions and logout
- [ ] 10. Repository list
- [ ] 11. Final review

## Configuration

Copy the template, then put real values in `.env`:

```sh
cp .env.example .env
```

The database is hosted on [Neon](https://neon.com). Create one project with two
databases, `codebase_assistant` and `codebase_assistant_test`, and use their
direct connection details.

Each variable is explained in [.env.example](.env.example). Git ignores `.env`;
never commit real credentials.

## Development

The API runs directly on your machine in a virtual environment. Docker Compose
is still part of the intended architecture, but is postponed to save disk space.

You need [uv](https://docs.astral.sh/uv/). Run these from `backend/`:

```sh
uv sync                                        # install Python and dependencies
uv run uvicorn app.main:create_app --factory --reload   # start the API
uv run pytest                                  # run the tests
uv run ruff check .                            # find likely mistakes
uv run ruff format .                           # format the code
```

With the API running, open <http://localhost:8000/health> or the interactive
docs at <http://localhost:8000/docs>. `/health` shows that the process is
running; `/health/ready` also checks the database, and returns 503 if it is down.

### Database migrations

Tables are only ever changed through [Alembic](https://alembic.sqlalchemy.org)
migrations in `backend/migrations/versions/`. These commands use `DATABASE_URL`:

```sh
uv run alembic upgrade head        # apply all new migrations
uv run alembic current             # show which migration the database is on
uv run alembic check               # report models that have no migration yet
uv run alembic upgrade head --sql  # print the SQL without running it
uv run alembic revision --autogenerate -m "describe the change"
```

Always read a generated migration before applying it. Do not run
`alembic downgrade` against a database you care about: it drops tables and the
data in them. The tests check rollbacks on the test database instead.

### Database tests

Database tests connect to `TEST_DATABASE_URL`, so they need network access. They
refuse to run if it points to the same database as `DATABASE_URL`.

Tests run in four parallel processes. Each creates a temporary schema (a private
set of tables), migrates it, and drops it afterwards. If a run is killed, an
unused schema named `test_...` can be left behind; it is safe to delete.

Architecture, coding standards and workflow are in [CLAUDE.md](CLAUDE.md).
