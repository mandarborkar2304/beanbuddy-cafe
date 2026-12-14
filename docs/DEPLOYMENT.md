# BeanBuddy Deployment & Google Cloud Builder Pop-Up Guide (`v4.0.0`)

## 1. GitHub Pages (Active Live Demo)

BeanBuddy is published live at **[https://mandarborkar2304.github.io/beanbuddy-cafe/](https://mandarborkar2304.github.io/beanbuddy-cafe/)** via [.github/workflows/deploy-pages.yml](../.github/workflows/deploy-pages.yml).

### How It Works
- Every push to `main` (or manual `workflow_dispatch`) triggers GitHub Actions to copy `static/index.html` → `_site/index.html` with `.nojekyll` and deploy via `actions/deploy-pages@v4`.
- On `*.github.io`, `static/index.html` automatically enables **Demo Live** (`staticDemoMode`) with full in-browser simulation of all 6 tables, 13 menu items, order SLA progression (`0–4s / 4–9s / 9–15s / 15s+`), Mocha deliveries, Lounge Chat, Ask Barista, and Barista Admin.
- To connect the GitHub Pages frontend to a live hosted FastAPI backend instead of the in-browser engine, append `?api=https://your-backend-url` to the URL.

---

## 2. Local Development & Testing

```bash
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# macOS / Linux:      source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --host 127.0.0.1 --port 8080
```

### Environment Variables (`.env.example`)
- `GEMINI_API_KEY`: Enables live `gemini-2.5-flash` responses via `google-genai`. If omitted or unavailable, deterministic smart fallbacks keep all endpoints functional.
- `DATABASE_URL`: Optional explicit SQLAlchemy URL (e.g. `sqlite:///./beanbuddy.db` or `postgresql+psycopg://...`).
- `INSTANCE_CONNECTION_NAME`: Set on Cloud Run to connect via `/cloudsql/<INSTANCE_CONNECTION_NAME>`.
- `DB_USER`, `DB_PASS`, `DB_NAME`, `DB_HOST`, `DB_PORT`: Local TCP Postgres settings. If local Postgres is unreachable and `INSTANCE_CONNECTION_NAME` is unset, `main.py` automatically falls back to `sqlite:///./beanbuddy.db`.
- `PORT`: Listening port in container environments (defaults to `8080`).

### Verification Tests
```bash
pip install pytest httpx
python -m pytest -v tests/
```

---

## 3. Google Cloud Builder Pop-Up Deployment (Cloud Run + Cloud SQL)

During the **Google Cloud Builder Pop-Up**, BeanBuddy was deployed to Google Cloud Run (`asia-south1`) connected to Cloud SQL for PostgreSQL 15.

### Container & Build Context (`Dockerfile`)
- Base image: `python:3.11-slim`
- Binds `uvicorn main:app --host 0.0.0.0 --port ${PORT:-8080}`
- Built in Google Cloud via Cloud Run source deploy (`gcloud run deploy --source .`), which triggers **Google Cloud Build** to package the container image into Artifact Registry.

### Manual CLI Redeploy Reference
Replace all `<PLACEHOLDER>` values with your own active GCP project and credentials (never commit secrets or passwords to git):

```bash
gcloud run deploy beanbuddy-cafe \
  --source . \
  --region asia-south1 \
  --allow-unauthenticated \
  --add-cloudsql-instances "<YOUR_PROJECT_ID>:asia-south1:<YOUR_SQL_INSTANCE>" \
  --set-env-vars "GEMINI_API_KEY=<YOUR_GEMINI_API_KEY>,INSTANCE_CONNECTION_NAME=<YOUR_PROJECT_ID>:asia-south1:<YOUR_SQL_INSTANCE>,DB_USER=postgres,DB_PASS=<YOUR_DB_PASSWORD>,DB_NAME=beanbuddy"
```

### Optional GitHub Actions Cloud Run Redeploy
[.github/workflows/cloudrun-deploy.yml](../.github/workflows/cloudrun-deploy.yml) supports manual `workflow_dispatch` deployments when you configure these repository Secrets:
- `GCP_SA_KEY`
- `INSTANCE_CONNECTION_NAME`
- `GEMINI_API_KEY`
- `DB_USER`, `DB_PASS`, `DB_NAME`

### Post-Hackathon / Expired Credits Cleanup
When hackathon billing credits expire or close (as done after the Google Cloud Builder Pop-Up):
1. Verify billing and active resources:
   ```bash
   gcloud run services list --region=asia-south1
   gcloud sql instances list
   ```
2. Delete active Cloud Run and Cloud SQL resources:
   ```bash
   gcloud run services delete beanbuddy-cafe --region=asia-south1 --quiet
   gcloud sql instances delete <YOUR_SQL_INSTANCE> --quiet
   ```
3. Continue demoing seamlessly via **GitHub Pages** or local **FastAPI + SQLite**.
