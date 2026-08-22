# Development Guide

Running everything through `docker-compose up` is the easiest path, but rebuilding a container on every code change is slow. This guide covers running each piece natively for faster iteration.

## Prerequisites

- Python 3.12
- Node.js 20
- PostgreSQL 16 with the `pgvector` extension (easiest: run just the `postgres` and `redis` services from docker-compose and run everything else natively)
- Redis 7

## 1. Start just the infra dependencies

```bash
docker-compose up postgres redis minio
```

## 2. Backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env
# Edit .env: DATABASE_URL and REDIS_URL should point at localhost since
# you're running natively, not inside the docker-compose network:
#   DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/knowledge_assistant
#   REDIS_URL=redis://localhost:6379/0

alembic upgrade head
python -m scripts.seed   # optional: seed demo data

uvicorn app.main:app --reload --port 8000
```

API docs at http://localhost:8000/docs.

## 3. Celery worker (separate terminal)

```bash
cd backend
source .venv/bin/activate
celery -A app.workers.celery_app worker --loglevel=info --concurrency=2
```

## 4. Celery beat (separate terminal, optional — only needed to test scheduled sync)

```bash
cd backend
source .venv/bin/activate
celery -A app.workers.celery_app beat --loglevel=info
```

## 5. Frontend

```bash
cd frontend
npm install
cp .env.example .env.local  # NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1
npm run dev
```

Frontend at http://localhost:3000.

## Running tests

```bash
cd backend
source .venv/bin/activate
pytest                              # full suite
pytest --cov=app --cov-report=term-missing   # with coverage
pytest tests/test_auth.py -v        # single file
```

Tests run against the real Postgres instance defined by `DATABASE_URL` (they create/drop tables per session, see `tests/conftest.py`) — make sure `postgres` from docker-compose is running first.

## Database migrations

Creating a new migration after changing `app/models/models.py`:

```bash
cd backend
alembic revision --autogenerate -m "describe the change"
# Review the generated file in alembic/versions/ before applying —
# autogenerate is a starting point, not always exactly right (especially
# for the vector index / enum types).
alembic upgrade head
```

Rolling back one migration:

```bash
alembic downgrade -1
```

## Code style

```bash
ruff check app          # lint
ruff format app         # format
mypy app --ignore-missing-imports   # type check (non-blocking in CI for now)
```

Frontend:

```bash
npm run lint
npm run type-check
```

## Common issues

**`ImportError: cannot import name 'Vector' from 'pgvector.sqlalchemy'`**
Make sure `pgvector` extension is installed in Postgres itself (`CREATE EXTENSION vector;`), separately from the `pgvector` *Python package* in requirements.txt — they're two different things with the same name.

**Embedding model download is slow on first run**
`sentence-transformers` downloads `BAAI/bge-small-en-v1.5` (~130MB) on first use and caches it in `~/.cache/huggingface` (or `HF_HOME` if set). This happens once per environment, not per request.

**Celery tasks silently not running**
Check that `worker` is actually connected to the same Redis instance as `backend` — a common mistake when running natively is one process pointing at `localhost:6379` and another at a stale docker-compose Redis on a different port.
