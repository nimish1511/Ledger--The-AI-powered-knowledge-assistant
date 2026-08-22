# Deployment

Two paths are documented: the fast/cheap path (get a live URL in under an hour) and the AWS path (for demonstrating infra depth). Both assume you've already tested locally with `docker-compose up`.

---

## Path A: Render + Supabase + Vercel (recommended for a portfolio demo)

### 1. Database — Supabase

1. Create a project at [supabase.com](https://supabase.com).
2. In the SQL editor, run: `create extension if not exists vector;`
3. Copy the connection string (Project Settings → Database → Connection string → URI). Convert it to the async driver form the app expects:
   ```
   postgresql+asyncpg://postgres:[password]@[host]:5432/postgres
   ```
4. Note the Supabase Storage S3-compatible endpoint (Project Settings → Storage → S3 Connection) for `S3_ENDPOINT_URL`.

### 2. Redis — Render's managed Redis, or Upstash

Either works. Grab the connection URL for `REDIS_URL`.

### 3. Backend + workers — Render

Create three services from the same repo, all pointing at `docker/Dockerfile.backend` / `docker/Dockerfile.worker`:

| Service | Type | Dockerfile | Command override |
|---|---|---|---|
| `backend` | Web Service | `docker/Dockerfile.backend` | (default `CMD`) |
| `worker` | Background Worker | `docker/Dockerfile.worker` | `celery -A app.workers.celery_app worker --loglevel=info` |
| `beat` | Background Worker | `docker/Dockerfile.worker` | `celery -A app.workers.celery_app beat --loglevel=info` |

Set environment variables on all three from `backend/.env.example` (same `DATABASE_URL`, `REDIS_URL`, `JWT_SECRET_KEY` across all of them — they share state through Postgres/Redis, not each other).

Run the migration once, either via Render's shell or as a Render "Job":
```bash
alembic upgrade head
```

### 4. Frontend — Vercel

1. Import the repo, set the root directory to `frontend/`.
2. Environment variable: `NEXT_PUBLIC_API_URL=https://<your-render-backend>.onrender.com/api/v1`
3. Deploy.

### 5. OAuth redirect URIs

Update `GOOGLE_REDIRECT_URI` and `NOTION_REDIRECT_URI` (both in your backend env vars, and in the Google Cloud Console / Notion integration settings) to point at your live backend URL instead of `localhost`.

### 6. Wire up CI/CD deploy hooks

In GitHub repo settings → Secrets, add:
- `RENDER_DEPLOY_HOOK_URL` (Render service → Settings → Deploy Hook)
- `VERCEL_DEPLOY_HOOK_URL` (Vercel project → Settings → Git → Deploy Hooks)

`.github/workflows/ci.yml`'s `deploy` job hits both on every push to `main` that passes tests.

---

## Path B: AWS (ECS Fargate + RDS + S3)

For demonstrating infra depth beyond the managed-platform path. Higher effort, more knobs.

### Components

- **RDS PostgreSQL** with the `pgvector` extension (available on RDS Postgres 15.2+/16.1+ via the standard extension mechanism — enable via a parameter group, then `CREATE EXTENSION vector;`).
- **ElastiCache Redis** (or a self-managed Redis on Fargate for a cheaper setup).
- **S3** bucket for object storage (native — no `S3_ENDPOINT_URL` override needed).
- **ECS Fargate services**: `backend` (behind an ALB), `worker`, `beat` — three task definitions from the same two images.
- **ECR** for the container images (build via the same Dockerfiles, `docker build -f docker/Dockerfile.backend .`).
- **Secrets Manager** for `JWT_SECRET_KEY`, `ANTHROPIC_API_KEY`, OAuth client secrets — injected into task definitions as secrets, not plaintext env vars.
- **CloudWatch Logs** — the app's structured JSON logging (via `structlog`) writes to stdout, which Fargate ships to CloudWatch automatically; no extra log shipping config needed.
- **Frontend**: either S3 + CloudFront (static export) or a separate small Fargate service running the Next.js standalone server — the latter is needed if you want SSR rather than a fully static export.

### Rough steps

1. `terraform` or hand-roll: VPC (or use default), RDS instance, ElastiCache cluster, S3 bucket, ECR repos.
2. Push images: `docker build -f docker/Dockerfile.backend -t <ecr-repo>:latest . && docker push ...` (same for worker).
3. Task definitions: reference the ECR images, inject env vars + Secrets Manager ARNs, set health check to `GET /api/v1/health`.
4. ALB → target group → `backend` service on port 8000.
5. Run `alembic upgrade head` as a one-off ECS task (not part of the long-running service) before the first deploy and on every schema change.
6. Update GitHub Actions `deploy` job to `docker push` to ECR and call `aws ecs update-service --force-new-deployment` instead of the Render/Vercel webhook calls used in Path A.

### Why this is documented but not the default

Path A gets a working, publicly-accessible demo live fastest with the least operational surface area — appropriate for a portfolio project where the goal is demonstrating the RAG/ML engineering, not managing VPC peering. Path B is here because reviewers may want to see that the AWS path was considered and is buildable from the same Dockerfiles without a rewrite — the containers are cloud-agnostic by design.

---

## Post-deploy checklist

- [ ] `GET /api/v1/health` returns `{"status": "healthy", ...}`
- [ ] `alembic upgrade head` has been run against the production database
- [ ] `CREATE EXTENSION vector;` has been run (if not already present)
- [ ] OAuth redirect URIs match the live backend URL in both your `.env` and the Google/Notion app configs
- [ ] `CORS_ORIGINS` includes the live frontend URL
- [ ] Rate limits (`RATE_LIMIT_PER_MINUTE`) reviewed for production traffic expectations
- [ ] Sentry DSN set if you want error tracking beyond CloudWatch/Render logs
