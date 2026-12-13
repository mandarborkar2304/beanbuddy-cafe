---
name: gcp-cloudrun-sql
description: Configures FastAPI applications to connect cleanly to Google Cloud SQL (PostgreSQL) on Cloud Run using Unix sockets and deploys via gcloud run deploy. Use whenever writing database connection code, SQL schemas, or deployment commands.
---

# Cloud SQL & Cloud Run Rules
1. Use `psycopg[binary]` with PostgreSQL.
2. Support dual connection modes via environment variables:
   - If `INSTANCE_CONNECTION_NAME` is set (Cloud Run), connect via Unix domain socket at `/cloudsql/${INSTANCE_CONNECTION_NAME}`.
   - Otherwise, fall back to `DB_HOST` (default `127.0.0.1`) for local Cloud SQL Auth Proxy testing.
3. Always create tables idempotently on FastAPI startup (`CREATE TABLE IF NOT EXISTS ...`) so zero manual migration steps can fail during a live demo.
4. Provide a `Dockerfile` listening on `${PORT:-8080}` and deploy using `gcloud run deploy --source . --add-cloudsql-instances $INSTANCE_CONNECTION_NAME`.
