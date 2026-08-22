# Architecture

## Why this shape

The core engineering tension in a personal RAG assistant is: **ingestion is slow and bursty, queries need to be fast and cheap.** That's the reason for almost every structural decision below — ingestion is pushed onto async workers so it never blocks a request, and the query path is optimized to touch as little as possible before hitting the LLM.

## Data flow

### Ingestion (write path)

```
OAuth connector / file upload
        │
        ▼
FetchedDocument (normalized: external_id, title, text, mime_type, source_url)
        │
        ▼
IngestionService
  ├─ compute content_hash (sha256) ──► dedup check (same content, different source?)
  ├─ chunk_text() ──► recursive paragraph/sentence splitter, ~600 tokens, 100 overlap
  ├─ EmbeddingService.embed_texts() ──► batched, local BGE model (or OpenAI)
  └─ persist: Document → Chunk[] → Embedding[]
        │
        ▼
IngestionJob row updated (status, documents_processed/failed)
```

Every connector (`GmailConnector`, `GoogleDriveConnector`, `NotionConnector`) implements the same `BaseConnector` interface — `fetch_full()` and `fetch_incremental(cursor)`, both async generators. This is the extension point: adding Slack or GitHub means writing one new connector class and registering it in `CONNECTOR_REGISTRY` (`app/workers/tasks.py`). Nothing else in the pipeline changes.

### Query (read path)

```
User query
    │
    ▼
LLMService.rewrite_query()  ── uses conversation history to expand follow-ups
    │                           ("what about last year?" → standalone question)
    ▼
EmbeddingService.embed_query()
    │
    ├──────────────┬──────────────────┐
    ▼              ▼                  
ChunkRepository  ChunkRepository       
.vector_search()  .bm25_search()       
(pgvector cosine) (Postgres ts_rank)   
    │              │                  
    └──────┬───────┘
           ▼
   merge by chunk_id (union, keep both scores)
           │
           ▼
   RerankerService.rerank()  ── cross-encoder scores (query, chunk) pairs jointly
           │
           ▼
   top-5 chunks → prompt construction → LLMService.generate() → citations
```

**Why hybrid search, not just vectors:** vector similarity misses exact matches on things like error codes, names, or specific terminology that don't cluster well in embedding space. BM25/full-text catches those. Neither alone is sufficient; the union plus reranking is what makes retrieval reliable across both "semantic" and "lexical" queries.

**Why rerank at all:** the bi-encoder (embedding model) scores query and document independently — it never sees them together. A cross-encoder scores the pair jointly, which is much more accurate but too slow to run over an entire corpus. So: cheap wide retrieval (top 20) → expensive precise rerank (top 5) → LLM.

## Database schema

Full schema in `backend/alembic/versions/0001_initial_schema.py`. Key relationships:

```
User ──1:N── KnowledgeSource ──1:N── Document ──1:N── Chunk ──1:1── Embedding
  │                                     │
  │                                     └──1:N── IngestionJob (via source)
  │
  └──1:N── Conversation ──1:N── Message ──1:1── Feedback
```

Design choices worth calling out:

- **`Chunk` and `Embedding` are separate tables.** Re-embedding with a new model (e.g. upgrading from `bge-small` to a bigger model) means truncating and repopulating `embeddings` without touching `chunks` — no need to re-fetch or re-chunk source documents.
- **`content_hash` dedup happens at two levels**: per-source (`external_id` uniqueness — "have I already ingested this exact Gmail message?") and cross-source (`content_hash` — "is this the same text as something already ingested from a different source?"). Both matter: incremental sync relies on the first, and avoiding duplicate embeddings for, say, a note that exists in both Notion and a manual upload relies on the second.
- **Soft deletes on `Document`** (`deleted_at`) rather than hard deletes, so retrieval queries and ingestion retries don't have to special-case "was this deleted mid-job."
- **OAuth tokens are encrypted at rest** (Fernet, key derived from `JWT_SECRET_KEY`) — never stored in plaintext, even though they're already behind auth.
- **`Message.retrieval_metadata`** stores which chunk IDs were retrieved for that answer. This is what makes the feedback loop possible: a thumbs-down is traceable back to exactly which chunks were shown to the model.

## RAG pipeline tuning knobs

All in `backend/.env.example`, with the reasoning for the defaults:

| Variable | Default | Why |
|---|---|---|
| `CHUNK_SIZE_TOKENS` | 600 | Large enough to preserve context within a chunk, small enough that 5 retrieved chunks fit comfortably in the prompt with room for the answer. |
| `CHUNK_OVERLAP_TOKENS` | 100 | Prevents losing a fact that happens to sit at a chunk boundary. |
| `RETRIEVAL_TOP_K` | 20 | Wide enough that the reranker has real signal to work with, narrow enough to keep the cross-encoder pass fast (cross-encoders don't scale to thousands of candidates). |
| `RERANK_TOP_K` | 5 | What actually goes into the LLM prompt. |

## Background processing

Celery + Redis (broker and result backend). Two worker types share one Docker image (`docker/Dockerfile.worker`) with different commands:

- **`worker`**: processes `run_ingestion_job` tasks — the actual fetch/chunk/embed pipeline.
- **`beat`**: the scheduler process, fires `run_scheduled_sync_for_all_sources` every 6 hours, which fans out one ingestion job per active `KnowledgeSource` across all users.

`task_acks_late=True` + `worker_prefetch_multiplier=1` means a task is only marked complete after it finishes (not when it's picked up), and a worker won't hoard multiple long-running ingestion jobs — both matter for a task type where individual jobs can run for minutes and a worker crash shouldn't silently drop work.

## Security notes

- Refresh tokens are rotated on every use (old one revoked, new one issued) — limits the blast radius of a leaked refresh token to a single use.
- Passwords: bcrypt via passlib.
- Rate limiting: `slowapi`, keyed by remote address, default 60/min — this is a starting point, not a complete abuse-prevention story (a real deployment would add per-user limits and stricter limits on `/auth/*`).
- SQL injection: not a risk in practice since every query goes through SQLAlchemy's parameterized query builder — no raw string interpolation into SQL anywhere in the codebase.
- Prompt injection: the system prompt (`LLMService.SYSTEM_PROMPT`) constrains the model to only answer from provided context and instructs it to flag insufficient context rather than fabricate — this reduces but does not eliminate the risk of a malicious document instructing the model to ignore its instructions. A production system would add a content-sanitization pass on ingested text before it ever reaches the prompt.

## RBAC readiness

There's currently one implicit role ("owns their data"). The schema is structured so RBAC can be added without a migration that touches existing tables: add a `Role` table and a `user_roles` join table, and gate endpoints with a `require_role()` dependency alongside the existing `get_current_user`. Not implemented because a single-tenant personal assistant has no current use for it — documented here so the extension path is clear.
