# Codebase Assistant

Connect a GitHub repository, ask questions about its code in natural language,
and get answers with exact file and line citations. Made for Python repositories;
their documentation, main configuration files and JavaScript or TypeScript are read too.

**Live:** <https://saumya-codebase-assistant.vercel.app> ·
[Try the demo](https://saumya-codebase-assistant.vercel.app/demo), no account needed.

## How it works

```mermaid
flowchart LR
    B[Browser] --> N[Next.js on Vercel]
    N -->|/api| F[FastAPI on Vercel]
    F --> P[(PostgreSQL + pgvector<br/>on Neon)]
    F -->|embed the question| V[Voyage AI]
    F -->|write the answer| G[Groq]
    W[Indexing worker] -->|take a job, save chunks| P
    W -->|download code, read-only| H[GitHub]
    W -->|embed the code| V
```

- **Indexing:** a worker splits Python at functions and classes with Tree-sitter, and
  documents at headings, then stores every piece with its embedding. PostgreSQL is also
  the job queue: leases and retries recover from a worker that dies.
- **Retrieval:** vector search and keyword search run in one SQL statement, and their
  rankings are combined (reciprocal rank fusion). Questions about the whole repository
  get the README, entry points and the beginning of files from every folder instead.
- **Checked citations:** the model must cite lines for every paragraph. The server removes
  any citation outside the code that was retrieved, and any paragraph left without one.
  Without evidence, the answer says so.
- **Security:** sign-in by GitHub App with PKCE, encrypted GitHub tokens, and repository
  access checked inside the search query itself. Indexed code is never run, and values
  that look like secrets are removed before it is stored.

| | |
|---|---|
| **Backend** | Python, FastAPI, SQLAlchemy, Alembic, Pydantic, pytest |
| **Search and AI** | PostgreSQL full-text search, pgvector, Tree-sitter, Voyage AI, Groq |
| **Frontend** | Next.js, React, TypeScript, Tailwind CSS, Vitest |
| **Hosting** | Vercel, Neon |

### Known limits

- The citation check proves that the cited lines were retrieved, not that every word of
  the answer follows from them. Retrieval quality has not been measured yet.
- Only Python is split by definition. JavaScript and TypeScript are split by size.
- Vector search is exact, without an approximate index, which suits repositories of this
  size.
- The worker runs on the owner's machine, so indexing is not available to visitors.

## Status

Sign in with GitHub, connect and index repositories, and ask questions about the code
in the browser. The demo at `/demo` needs no account: it shows saved answers, and visitors
can ask a few live questions about this repository.
It is [deployed](#deployment) on Vercel; indexing runs on your own machine.

- [x] FastAPI backend, PostgreSQL, SQLAlchemy and Alembic
- [x] GitHub login, sessions and repository access
- [x] Codebase indexing
- [x] Questions and answers with citations
- [ ] Retrieval evaluation
- [x] Frontend
- [ ] API in Docker

## Configuration

Copy the template, then put real values in `.env`:

```sh
cp .env.example .env
```

The database is hosted on [Neon](https://neon.com). Create one project with two
databases, `codebase_assistant` and `codebase_assistant_test`, and use their
direct connection details.

### GitHub App

Users sign in through a [GitHub App](https://github.com/settings/apps/new), which
can be limited to reading. Create one with these settings:

| Setting | Value |
|---|---|
| Callback URL | `http://localhost:8000/auth/github/callback` |
| Expire user authorization tokens | on |
| Webhook, Active | off |
| Repository permissions, Contents | Read-only |

Then generate a client secret on the app's page, and set `GITHUB_CLIENT_ID`,
`GITHUB_CLIENT_SECRET` and `TOKEN_ENCRYPTION_KEY` in `.env`. Finally, use
"Install App" on the same page to choose the repositories it may read.

To sign in, open the [frontend](#frontend).

### All variables

Each variable is explained in [.env.example](.env.example). Git ignores `.env`;
never commit real credentials.

## Deployment

The live site runs as two Vercel projects from this repository, using the existing Neon database.
Pushing to GitHub does not deploy: that is a separate step with the Vercel CLI.
The worker is not deployed: run it on your own machine with `--once` when needed.

| | Backend project | Frontend project |
|---|---|---|
| Root directory | `backend` | `frontend` |
| Variables | see below | `BACKEND_URL`: the backend's https address |

Set these for the backend, for Vercel's Production environment only:

| Variable | Value |
|---|---|
| `APP_ENV` | `production` |
| `ALLOWED_GITHUB_IDS` | your GitHub account number |
| `DATABASE_URL` | as in `.env` |
| `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET` | as in `.env` |
| `TOKEN_ENCRYPTION_KEY` | exactly as in `.env`, or saved GitHub tokens become unreadable |
| `VOYAGE_API_KEY`, `GROQ_API_KEY` | as in `.env` |
| `GITHUB_CALLBACK_URL` | `https://FRONTEND/auth/github/callback` |
| `LOGIN_REDIRECT_URL` | `https://FRONTEND/app` |
| `DEMO_REPOSITORY_ID` | GitHub's number for the public repository visitors may ask about |

In the GitHub App, add the new callback URL and keep the one for localhost. GitHub must
return to the *frontend*, which passes the request on, so that the login cookies belong
to the site the visitor sees.

In the backend project's settings, under Functions, choose Singapore (`sin1`) as the
region, next to the database. Setting `regions` in `vercel.json` had no effect here.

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

### Frontend

A [Next.js](https://nextjs.org) app in `frontend/`, using TypeScript and Tailwind CSS.
You need Node.js 20.19 or newer.

Start the backend from `backend/`, telling it where to go after signing in. You can
set `LOGIN_REDIRECT_URL` in `.env` instead:

```sh
LOGIN_REDIRECT_URL=http://localhost:3000/app uv run uvicorn app.main:create_app --factory --reload
```

In a second terminal, from `frontend/`:

```sh
npm install      # the first time only
npm run dev      # then open http://localhost:3000
npm run check    # lint, type check, tests and a production build
```

Use `localhost`, not `127.0.0.1`: the login cookie belongs to that name.

The browser only talks to Next.js, which passes `/api/*` on to the backend. Because
everything has one address, the login cookie works without CORS rules. Set
`BACKEND_URL` in `frontend/.env.local` if the backend runs elsewhere (see
`frontend/.env.example`). The frontend needs no secrets.

### Indexing

`POST /repositories/{id}/index` adds a job, and a separate worker process runs it:

```sh
uv run python -m app.worker          # keep waiting for jobs
uv run python -m app.worker --once   # stop when there are none left
```

These files are indexed; everything else is left out:

- Python, split into functions, methods and classes.
- `.md` and `.rst` documents, split at their headings (`.rst` only by size).
- JavaScript and TypeScript, and configuration chosen by name, such as `pyproject.toml`,
  `package.json`, `Dockerfile` and `docker-compose.yml`. These are only split by size.

Files named `.env`, including examples, are never read. Values that look like secrets are
removed from every file before it is stored or sent anywhere.

The worker needs the GitHub settings and `VOYAGE_API_KEY`. While it waits, it asks
the database for jobs every 5 seconds, which stops Neon from going to sleep, so
prefer `--once` during development. `GET /repositories/{id}/index` shows progress.

Without a payment method, Voyage allows 3 requests and 10,000 tokens per minute. The
worker stays below that by sending about one batch per minute, so the first indexing
takes a while: roughly 13 minutes for this repository. Later runs only embed files that
changed.

### Questions

`POST /repositories/{id}/questions` answers a question about an indexed repository.
It needs `VOYAGE_API_KEY` and `GROQ_API_KEY`. `GROQ_MODEL` selects the model.

1. Search by meaning (vectors) and by name (keywords), and combine the rankings. A
   follow-up is searched together with the two questions before it.
   A question about the whole repository, such as "Explain this codebase", has no single
   matching piece of code. It gets the README, the entry points and the beginning of files
   from every folder instead, as much as fits.
2. A model on Groq answers from the code that was found, citing lines for each paragraph.
3. Each citation is checked against that code. Paragraphs without a valid citation
   are removed. If nothing is left, the reply says there was not enough evidence.

The answer arrives in one piece, not streamed: citations can only be checked once it
is complete.

Groq's documentation lists 10 requests and 8,000 tokens per minute, and 100 requests
and 200,000 tokens per day, for the default model. One question can use most of a
minute's tokens, so only the best code that fits is sent. When a limit is reached, the
API answers 429 and nothing is saved. There is no switch to a paid service. Your
account's own limits are at <https://console.groq.com/settings/limits>.

To try the API by itself, sign in through the frontend, then open
<http://localhost:8000/docs> in the same browser.

### Who may do what

The server checks every request itself; the frontend only decides what to show.

- **Visitors** can read the demo's saved answers and ask about one repository,
  `DEMO_REPOSITORY_ID`. It must be public and indexed: the search itself finds nothing in
  a private one. Questions and answers are not saved: the page itself remembers the chat
  and sends the last two questions and answers along. Every other endpoint answers 401.
- **Visitors' limits** are 5 questions a day each (`DEMO_VISITOR_LIMIT`) and 15 together
  (`DEMO_DAILY_LIMIT`). People who share a network share its 5. This is so low because Groq's free plan only allows about 25 long ones. Failed
  attempts count too. To count them, a keyed hash of the visitor's address is kept until
  the first question asked after 24 hours have passed.
- **Invited accounts** (`ALLOWED_GITHUB_IDS`) can sign in, and see only their own
  conversations and the repositories GitHub lets them see. This is checked on every
  request. Production refuses to start without this list.
- **Daily limits** per user protect the API keys: `DAILY_QUESTION_LIMIT` and
  `DAILY_INDEX_LIMIT`. They count saved questions, so failed ones and those in deleted
  conversations do not count.
- **No response may be cached**, by browsers or by a hosting service.

The demo's saved answers in `frontend/src/components/demo/conversations.json` were written by
the real search, model and citation check, then checked against the code they cite.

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

Tests run in eight parallel processes. Each creates a temporary schema (a private
set of tables), migrates it, and drops it afterwards. If a run is killed, an
unused schema named `test_...` can be left behind; it is safe to delete.
