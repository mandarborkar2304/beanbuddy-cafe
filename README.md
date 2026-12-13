# BeanBuddy Café ☕🐱
**A 2D Spatial Café Companion, Real-Time Order Simulator & Barista Admin Platform**

- **Live Demo (GitHub Pages)**: [https://mandarborkar2304.github.io/beanbuddy-cafe/](https://mandarborkar2304.github.io/beanbuddy-cafe/)
- **Repository**: [https://github.com/mandarborkar2304/beanbuddy-cafe](https://github.com/mandarborkar2304/beanbuddy-cafe)

Built for the **Google Cloud Builder Pop-Up**, BeanBuddy pairs a minimalist Scandinavian 2D spatial floor plan (`HTML5 Canvas` + `Tailwind CSS`) with a real-time **FastAPI + Server-Sent Events (SSE)** backend, **Gemini 2.5 Flash** conversational agents, and resilient persistence across **Google Cloud SQL (PostgreSQL)**, local **SQLite**, and a **zero-backend GitHub Pages static demo mode**.

---

## 🌟 Context: Google Cloud Builder Pop-Up

BeanBuddy was originally designed and built as a live multi-user showcase for a **Google Cloud Builder Pop-Up** hackathon in `asia-south1`:
- **Original Cloud Stack**: Containerized via Cloud Build (`gcloud run deploy --source .`), served on **Google Cloud Run**, backed by managed **Cloud SQL for PostgreSQL 15** over `/cloudsql/<INSTANCE_CONNECTION_NAME>` Unix domain sockets, and powered by **`gemini-2.5-flash`** (`google-genai` SDK) for table assignment, barista notes, peer icebreakers, and predictive queue analytics.
- **Post-Event Continuity**: When hackathon GCP billing credits expire and Cloud Run / Cloud SQL deployments are spun down, BeanBuddy automatically continues running anywhere:
  1. **Local / Self-Hosted FastAPI Mode**: Falls back seamlessly from PostgreSQL to local `beanbuddy.db` (SQLite) and deterministic AI fallbacks when `GEMINI_API_KEY` or Postgres are absent.
  2. **GitHub Pages Static Demo Mode**: Deployed automatically via GitHub Actions; when hosted on `github.io` (or loaded with `?demo=1`), the frontend transparently activates an in-browser simulation engine preserving the full 2D floor, Mocha deliveries, order SLAs, Barista Admin desk, and chat workflows—or connects to any external FastAPI URL via `?api=https://your-backend-url`.

---

## ✨ Key Features

### 1. Spatial 2D Café Floor (`HTML5 Canvas` + `Tailwind CSS`)
- **Scandinavian Architectural Floor Plan**: Birchwood plank flooring, central lounge rug, marble espresso counter with animated steam motes and working barista (`👨‍🍳`), corner *Monstera* planters, and 6 numbered tables (`T1–T6`).
- **3 Ways to Select or Seat Patrons**:
  1. **Quick-Switch Patron Pills** (`🧑‍💻 Rohan · T2`, `👩‍🎨 Ananya · T3`, `🤝 Kabir & Sneha · T5`, `+ Join`).
  2. **Auto-Populated Patron Dropdown** synced live via SSE/polling.
  3. **Direct Canvas Interaction**: Click an occupied table or patron token to select them and open a **Gemini Conversation Starter** icebreaker card; click any **empty table** to open the check-in modal pre-reserved for that exact table.
- **Mocha the Café Cat (`🐱`)**: Physically trots from the espresso counter to the guest's table carrying a floating item tray during `DELIVERING`, with speech bubbles, Web Audio chimes, and Web Speech API (`window.speechSynthesis`) voice announcements.

### 2. Order Journey SLA & Predictive Queue Engine
- **Auto-Progression Lifecycle**:
  - `0–4s`: `QUEUED` (25%)
  - `4–9s`: `BREWING` (50%)
  - `9–15s`: `DELIVERING` (75% — Mocha trots to table)
  - `15s+`: `AT_TABLE` (100% — table coffee/pastry icon + pulsing ready ring)
- **Station Bottleneck Prediction (`GET /api/predict-wait`)**: Tracks per-station load (`espresso`, `cold_bar`, `kitchen`) and recommends fast-track alternatives when queue waits reach `>= 90s`.

### 3. Customer ↔ Barista Desk Chat & Barista Admin Dashboard
- **Patron View (`💬 Ask Barista`)**: Direct table-to-counter messaging with 1-tap quick prompts (`⏱️ How long?`, `🥛 Oat milk?`, `🧊 Extra ice`, `💧 Cold water`, `📶 Wi-Fi`).
- **Barista Admin View (`👨‍🍳 Barista Admin`)**:
  - Live KPI strip: Active Orders (`Q • B • D`), live Avg Prep Pace & Espresso queue wait, Floor Occupancy (`X / 6`), and **Auto-Sim / Manual Ops** toggle (`POST /api/config/auto-sim`).
  - Manual order pipeline controls (`▶ Start Brewing` → `🐱 Send Mocha` → `✓ Complete` / `Cancel`).
  - Interactive 6-table **Floor Radar**, table-filtered **Barista Desk Chat**, and **1-Tap Gemini Suggested Reply** (automatically cleared once the barista replies).

### 4. Mobile QR Join Modal
- Generates a live scannable QR code and copyable link pointing dynamically to the active origin (`window.location.origin` / GitHub Pages path).

---

## 🏗️ Architecture Overview

```mermaid
flowchart LR
    UI["Browser UI (static/index.html)<br/>HTML5 Canvas + Tailwind + Web Speech"] -->|Live SSE / REST| API["FastAPI Backend (main.py)"]
    UI -.->|"Static fallback (github.io / ?demo=1)"| Demo["In-Browser Static Demo Engine"]
    API -->|"SQLAlchemy Dual Mode"| PG["Cloud SQL PostgreSQL 15<br/>(/cloudsql socket or TCP)"]
    API -->|"Zero-config fallback"| SQLite["Local SQLite (beanbuddy.db)"]
    API -->|"google-genai SDK"| Gemini["Gemini 2.5 Flash<br/>(with deterministic fallback)"]
```

---

## 🚀 Quickstart (Local Development)

### Prerequisites
- Python `3.11+`
- Optional: `GEMINI_API_KEY` for live Gemini 2.5 Flash generation
- Optional: PostgreSQL (`DATABASE_URL` or `DB_*` env vars); otherwise SQLite is used automatically.

### Setup & Run
```bash
# 1. Create and activate a virtual environment
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. (Optional) Configure Gemini API key
# PowerShell: $env:GEMINI_API_KEY="your-api-key"
# Bash:       export GEMINI_API_KEY="your-api-key"

# 4. Run the FastAPI server
uvicorn main:app --host 127.0.0.1 --port 8080
```

Open [http://localhost:8080](http://localhost:8080).

### Run Automated Tests
```bash
pip install pytest httpx
pytest -v tests/
```

---

## 🔄 GitHub Actions & GitHub Pages

| Workflow | File | Trigger | Purpose |
|---|---|---|---|
| **BeanBuddy CI** | [.github/workflows/ci.yml](.github/workflows/ci.yml) | Push / PR to `main`, `master` | Compiles `main.py`, verifies `static/index.html` integrity, and runs `pytest` API & SLA suite against SQLite |
| **Deploy to GitHub Pages** | [.github/workflows/deploy-pages.yml](.github/workflows/deploy-pages.yml) | Push to `main` / manual | Packages `static/index.html` with static demo fallback and publishes to GitHub Pages |
| **Optional Cloud Run Deploy** | [.github/workflows/cloudrun-deploy.yml](.github/workflows/cloudrun-deploy.yml) | Manual (`workflow_dispatch`) | Template workflow to redeploy to Google Cloud Run + Cloud SQL when GCP billing & secrets are configured |

---

## 📚 Documentation

- [Architecture & SLA Design](docs/ARCHITECTURE.md) — Dual-mode backend/frontend design, Canvas coordinate geometry, Order SLA state machine, and station load logic.
- [API Reference](docs/API.md) — Complete REST & SSE endpoint specification with request/response payloads.
- [Deployment & Pop-Up Guide](docs/DEPLOYMENT.md) — Local setup, GitHub Pages publishing, and Google Cloud Builder Pop-Up (Cloud Run + Cloud SQL) deployment/teardown reference.
