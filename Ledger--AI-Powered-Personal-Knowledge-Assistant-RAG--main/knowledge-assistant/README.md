# Ledger — Personal Knowledge Assistant

[![CI](https://github.com/OWNER/REPO/actions/workflows/ci.yml/badge.svg)](https://github.com/OWNER/REPO/actions/workflows/ci.yml)

<!-- Replace OWNER/REPO above with your actual GitHub path once this is pushed. -->

A production-shaped RAG application that connects to your Gmail, Google Drive, and Notion, ingests everything into a searchable index, and answers questions grounded in your own content with citations back to the source.

Built to demonstrate: hybrid retrieval-augmented generation, a cross-encoder reranking + feedback loop, multi-source async ingestion, and a REST API — all containerized and deployable.

---


## Architecture at a glance

```
 ┌─────────────┐      ┌──────────────────┐      ┌─────────────────────┐
 │  Next.js    │◄────►│  FastAPI backend │◄────►│  PostgreSQL+pgvector │
 │  frontend   │      │  (REST API)      │      │  (relational+vector) │
 └─────────────┘      └────────┬─────────┘      └─────────────────────┘
                                │                          ▲
                                ▼                          │
                       ┌──────────────────┐                │
                       │  Redis            │                │
                       │  (broker/cache)   │                │
                       └────────┬─────────┘                │
                                │                           │
                                ▼                           │
                       ┌──────────────────┐                 │
                       │  Celery workers   │────────────────┘
                       │  (ingestion,      │
                       │   scheduled sync) │
                       └────────┬─────────┘
                                │
                                ▼
                 ┌───────────────────────────┐
                 │  Gmail / Drive / Notion /  │
                 │  PDF / Markdown / Text     │
                 └───────────────────────────┘
```

See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) for the full design rationale, database schema, and RAG pipeline breakdown.

## What's implemented

- **RAG pipeline**: hybrid search (pgvector cosine similarity + Postgres full-text/BM25-style ranking) → cross-encoder reranking (`bge-reranker-base`) → citation-grounded generation (Claude) → structured citations back to source documents.
- **Multi-source ingestion**: Gmail, Google Drive, and Notion connectors via OAuth2, plus direct PDF/Markdown/text upload. Incremental sync (Gmail historyId, Drive changes feed, Notion last-edited-time), content-hash dedup, and per-job retry/failure tracking.
- **Feedback loop**: thumbs up/down on every answer is stored alongside the chunks that were retrieved for it — the data needed to fine-tune the reranker later.
- **Auth**: JWT access/refresh tokens with rotation and revocation, bcrypt password hashing, OAuth2 for source connections.
- **Background processing**: Celery + Redis; ingestion never runs inside a request handler; scheduled incremental sync every 6 hours via Celery Beat.
- **Frontend**: Next.js 14 (App Router) + TypeScript + Tailwind, chat UI with streaming-ready architecture, inline citation drawer, source/document management, analytics dashboard.
- **Observability**: structured JSON logging with request-id correlation, `/health` and `/metrics` (Prometheus) endpoints, optional Sentry.
- **Testing**: pytest suite covering auth flows, chunking logic, and document upload, run against a real Postgres+pgvector instance in CI.
- **CI/CD**: GitHub Actions — lint → test → Docker build → deploy hooks.

## Quickstart (local, Docker)

```bash
git clone <this-repo>
cd knowledge-assistant
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env.local
# Edit backend/.env: at minimum set JWT_SECRET_KEY and ANTHROPIC_API_KEY.
# OAuth (GOOGLE_*, NOTION_*) is optional — file upload works without it.

docker-compose up --build
```

Then:
```bash
# In a separate terminal, seed some demo data:
docker-compose exec backend python -m scripts.seed
```

- Frontend: http://localhost:3000
- API docs (Swagger): http://localhost:8000/docs
- MinIO console (local S3): http://localhost:9001 (minioadmin / minioadmin)

Log in with the seeded demo account (`demo@example.com` / `demopassword123`) and ask a question — the seed script ingests three sample notes through the real pipeline (chunking, embedding, indexing) so retrieval works immediately.

## Running without Docker

See [`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md) for running the backend, worker, and frontend directly (useful for debugging/iterating faster than a full rebuild).

## Deployment

See [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) for the Render/Supabase/Vercel path (fastest to a live URL) and the AWS ECS path (for demonstrating infra depth).

## Repository structure

```
backend/            FastAPI app, services, Celery workers, Alembic migrations, tests
frontend/           Next.js app (App Router), components, typed API client
docker/              Dockerfiles for backend, worker, frontend
docker-compose.yml   Full local stack: Postgres+pgvector, Redis, MinIO, backend, worker, beat, frontend
.github/workflows/   CI: lint, test, docker build, deploy
docs/                Architecture, deployment, and development guides
```

## Environment variables

All variables are documented inline in [`backend/.env.example`](backend/.env.example) and [`frontend/.env.example`](frontend/.env.example).

## Known limitations / what I'd do next

Being upfront about scope, since this is a portfolio project:

- **Reranker fine-tuning is not automated.** Feedback is captured (`Feedback` table joined to `Message.retrieval_metadata`), but the offline job that turns it into training triples and fine-tunes `bge-reranker-base` isn't built — it's the natural next milestone.
- **Streaming responses aren't wired to the frontend yet.** `LLMService.generate_stream` exists on the backend; the `/chat` endpoint currently returns a complete response rather than an SSE stream.
- **Single-tenant assumption in a few places** (e.g. analytics queries). Scaling to true multi-tenant SaaS would mean row-level security policies in Postgres rather than relying solely on `WHERE user_id = ...` in the application layer.
- **No RBAC beyond "owns their own data".** The schema is RBAC-ready (see `docs/ARCHITECTURE.md`) but roles/permissions aren't implemented.
- **Notion incremental sync** uses a last-edited-time watermark rather than a true delta API (Notion's public API doesn't expose one), so it's correct but not as cheap as Gmail/Drive's native sync mechanisms.
