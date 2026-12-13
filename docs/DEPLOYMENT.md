# BeanBuddy Deployment & Google Cloud Builder Pop-Up Guide

## 1. GitHub Pages (Zero-Backend Live Demo)

BeanBuddy includes an automated GitHub Actions workflow ([.github/workflows/deploy-pages.yml](../.github/workflows/deploy-pages.yml)) that publishes `static/index.html` as the root `index.html` on GitHub Pages.

### How It Works
- On push to `main` (or manual `workflow_dispatch`), GitHub Actions packages `static/index.html` + `.nojekyll` into the Pages artifact and deploys it.
- When opened on `*.github.io`, the frontend automatically enables **Demo Live** mode (`staticDemoMode`) with full in-browser simulation of all 6 tables, 13 menu items, order SLA progression (`0–4s / 4–9s / 9–15s / 15s+`), Mocha deliveries, Lounge Chat, Ask Barista, and Barista Admin.
- If you separately host the FastAPI backend on Cloud Run, Railway, or Render, append `?api=https://your-backend-url` to connect the GitHub Pages UI to a live shared database.

### Enabling GitHub Pages on Your Repository
1. Push your code to the `main` branch.
2. Open **Settings → Pages** in your GitHub repository.
3. Under **Build and deployment → Source**, select **GitHub Actions**.
4. The workflow deploys automatically on every push to `main`.

---

## 2. Local Development (SQLite or Local PostgreSQL)

```bash
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# macOS / Linux:      source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --host 127.0.0.1 --port 8080
```

- **PostgreSQL vs. SQLite Fallback**: If no PostgreSQL instance is running on `127.0.0.1:5432` and `INSTANCE_CONNECTION_NAME` is unset, `main.py` automatically falls back to `sqlite:///./beanbuddy.db`.
- **Gemini AI vs. Fallback Mode**: Set `GEMINI_API_KEY` to enable live `gemini-2.5-flash` responses. Without a key (or if `google-genai` is not installed), smart deterministic responses keep every feature operational.

---

## 3. Google Cloud Builder Pop-Up Deployment (Cloud Run + Cloud SQL)

During the **Google Cloud Builder Pop-Up**, BeanBuddy was deployed to Google Cloud Run (`asia-south1`) connected to Cloud SQL for PostgreSQL 15.

### Container & Build Context (`Dockerfile`)
- Base image: `python:3.11-slim`
- Binds `uvicorn main:app --host 0.0.0.0 --port ${PORT:-8080}`
- Built in Google Cloud via Cloud Run source deploy (`gcloud run deploy --source .`), which triggers **Google Cloud Build** to package the container image into Artifact Registry.

### Deploy Command Reference
Replace all `<PLACEHOLDER>` values with your own active GCP project and credentials (never commit real secrets or passwords to git):

```bash
gcloud run deploy beanbuddy-cafe \
  --source . \
  --region asia-south1 \
  --allow-unauthenticated \
  --add-cloudsql-instances "<YOUR_PROJECT_ID>:asia-south1:<YOUR_SQL_INSTANCE>" \
  --set-env-vars "GEMINI_API_KEY=<YOUR_GEMINI_API_KEY>,INSTANCE_CONNECTION_NAME=<YOUR_PROJECT_ID>:asia-south1:<YOUR_SQL_INSTANCE>,DB_USER=postgres,DB_PASS=<YOUR_DB_PASSWORD>,DB_NAME=beanbuddy"
```

### Post-Hackathon / Expired Credits Cleanup
When a hackathon billing account expires or closes:
1. Verify billing and active resources:
   ```bash
   gcloud run services list --region=asia-south1
   gcloud sql instances list
   ```
2. Delete active Cloud Run and Cloud SQL resources to ensure zero residual charges:
   ```bash
   gcloud run services delete beanbuddy-cafe --region=asia-south1 --quiet
   gcloud sql instances delete <YOUR_SQL_INSTANCE> --quiet
   ```
3. Continue demoing seamlessly via **GitHub Pages** or local **FastAPI + SQLite**.
