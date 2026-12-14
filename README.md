# BeanBuddy Café ☕🐱
**A 2D Spatial Café Companion, Real-Time Order Simulator & Barista Admin Platform (`v4.0.0`)**

[![BeanBuddy CI](https://github.com/mandarborkar2304/beanbuddy-cafe/actions/workflows/ci.yml/badge.svg)](https://github.com/mandarborkar2304/beanbuddy-cafe/actions/workflows/ci.yml)
[![Deploy BeanBuddy to GitHub Pages](https://github.com/mandarborkar2304/beanbuddy-cafe/actions/workflows/deploy-pages.yml/badge.svg)](https://github.com/mandarborkar2304/beanbuddy-cafe/actions/workflows/deploy-pages.yml)

- **Live Demo (GitHub Pages)**: [https://mandarborkar2304.github.io/beanbuddy-cafe/](https://mandarborkar2304.github.io/beanbuddy-cafe/)
- **Repository**: [https://github.com/mandarborkar2304/beanbuddy-cafe](https://github.com/mandarborkar2304/beanbuddy-cafe)

Built for the **Google Cloud Builder Pop-Up**, BeanBuddy pairs a minimalist Scandinavian 2D spatial floor plan (`HTML5 Canvas` + `Tailwind CSS`) with a real-time **FastAPI + Server-Sent Events (SSE)** backend (`v4.0.0`), **Gemini 2.5 Flash** conversational agents, and resilient execution across **Google Cloud SQL (PostgreSQL)**, local **SQLite**, and a **zero-backend GitHub Pages static demo mode**.

---

## 🌟 Context: Google Cloud Builder Pop-Up

BeanBuddy was originally designed and built as a live multi-user showcase for a **Google Cloud Builder Pop-Up** hackathon in `asia-south1`:
- **Original Cloud Stack**: Containerized via Google Cloud Build (`gcloud run deploy --source .`), served on **Google Cloud Run**, backed by managed **Cloud SQL for PostgreSQL 15** over `/cloudsql/<INSTANCE_CONNECTION_NAME>` Unix domain sockets, and powered by **`gemini-2.5-flash`** (`google-genai` SDK) for table assignment, barista notes, peer icebreakers, and predictive queue analytics.
- **Post-Event Continuity**: Once hackathon GCP billing credits expired, the temporary Cloud Run and Cloud SQL instances were cleanly decommissioned (`Listed 0 items`) and BeanBuddy was upgraded for durable open-source hosting:
  1. **GitHub Pages Static Demo Mode (Active Live Demo)**: Automated via GitHub Actions (`deploy-pages.yml`); when hosted on `github.io` (or loaded with `?demo=1`), `static/index.html` runs an in-browser simulation engine preserving the 2D floor, Mocha deliveries, order SLAs, Barista Admin desk, and chat workflows—or connects to any external FastAPI backend via `?api=https://your-backend-url`.
  2. **Local / Self-Hosted FastAPI Mode**: Falls back seamlessly from PostgreSQL to local `beanbuddy.db` (SQLite) and deterministic AI fallbacks when `GEMINI_API_KEY` or Postgres are absent.

---

## ✨ What's Included in Latest (`v4.0.0`)

### 1. Spatial 2D Café Floor (`HTML5 Canvas` + `Tailwind CSS`)
- **Scandinavian Architectural Floor Plan**: Birchwood plank flooring, central lounge rug, marble espresso counter with animated steam motes and working barista (`👨‍🍳`), corner *Monstera* planters, and 6 numbered tables (`T1–T6`).
- **3 Ways to Select or Seat Patrons**:
  1. **Quick-Switch Patron Pills** (`🧑‍💻 Rohan · T2`, `👩‍🎨 Ananya · T3`, `🤝 Kabir & Sneha · T5`, `+ Join`).
  2. **Auto-Populated Patron Dropdown** synced immediately on load and every SSE/poll tick.
  3. **Direct Canvas Interaction**: Click an occupied table or patron token to select them and open a **Gemini Conversation Starter** icebreaker card (with working `Post to Lounge Chat`); click any **empty table** to open the check-in modal and seat the new guest at that exact reserved table (`table_id`).
- **Mocha the Café Cat (`🐱`)**: Physically trots from the espresso counter to the guest's table carrying a floating item tray during `DELIVERING`, with speech bubbles, Web Audio chimes, and Web Speech API (`window.speechSynthesis`) voice announcements.

### 2. Order Journey SLA & Predictive Queue Engine
- **Auto-Progression Lifecycle**:
  - `0–4s`: `QUEUED` (25%)
  - `4–9s`: `BREWING` (50%)
  - `9–15s`: `DELIVERING` (75% — Mocha trots to table)
  - `15s+`: `AT_TABLE` (100% — table coffee/pastry icon + pulsing ready ring)
- **Per-Patron Order Tracker Isolation**: Newly seated or idle patrons cleanly show `Idle` (`0%`) rather than inheriting another table's order.
- **Station Bottleneck Prediction (`GET /api/predict-wait`)**: Tracks per-station load (`espresso`, `cold_bar`, `kitchen`) across 13 menu items and surfaces a live fast-track swap hint when queue waits reach `>= 90s`.

### 3. Customer ↔ Barista Desk Chat & Barista Admin Dashboard
- **Patron View (`💬 Ask Barista`)**: Direct table-to-counter messaging with 1-tap quick prompts (`⏱️ How long?`, `🥛 Oat milk?`, `🧊 Extra ice`, `💧 Cold water`, `📶 Wi-Fi`).
- **Barista Admin View (`👨‍🍳 Barista Admin`)**:
  - Live KPI strip: Active Orders (`Q • B • D`), live `avg_prep_time_sec` & Espresso queue wait, Floor Occupancy (`X / 6`), and **Auto-Sim / Manual Ops** toggle (`POST /api/config/auto-sim`).
  - Manual order pipeline controls (`▶ Start Brewing` → `🐱 Send Mocha` → `✓ Complete` / `Cancel`).
  - Interactive 6-table **Floor Radar**, table-filtered **Barista Desk Chat**, and **1-Tap Gemini Suggested Reply** (automatically dismissed once the barista replies and kept hidden across SSE ticks).

### 4. Mobile QR Join & Cache Hygiene
- `#qrModal` dynamically builds a scannable QR code and copyable URL for the active origin (`localhost`, Cloud Run, or `mandarborkar2304.github.io/beanbuddy-cafe/`).
- `GET /` serves `static/index.html` with `Cache-Control: no-store, no-cache, must-revalidate`, and `GET /favicon.ico` serves an inline SVG icon (`200 OK`).

---

## 🏗️ Architecture Overview

```mermaid
flowchart LR
    UI["Browser UI (static/index.html)<br/>HTML5 Canvas + Tailwind + Web Speech"] -->|Live SSE / REST| API["FastAPI Backend (main.py v4.0.0)"]
    UI -.->|"Static fallback (github.io / ?demo=1)"| Demo["In-Browser Static Demo Engine"]
    API -->|"SQLAlchemy Dual Mode"| PG["Cloud SQL PostgreSQL 15<br/>(/cloudsql socket or TCP)"]
    API -->|"Zero-config fallback"| SQLite["Local SQLite (beanbuddy.db)"]
    API -->|"google-genai SDK"| Gemini["Gemini 2.5 Flash<br/>(with deterministic fallback)"]
```

---

## 📁 Repository Structure

```text
beanbuddy-cafe/
├── main.py                              # FastAPI v4.0.0 backend, SSE stream, SQLAlchemy models & Gemini integration
├── static/
│   └── index.html                       # Single-file 2D Spatial Canvas UI, Barista Admin & GitHub Pages Static Demo Engine
├── tests/
│   └── test_api.py                      # Automated FastAPI + SQLite SLA & API verification suite (6 tests)
├── docs/
│   ├── ARCHITECTURE.md                  # Dual-mode runtime, DB schema, 13-item menu matrix & SLA geometry
│   ├── API.md                           # Full REST + SSE endpoint reference (15 routes)
│   └── DEPLOYMENT.md                    # GitHub Pages, local setup & Google Cloud Builder Pop-Up guide
├── .github/workflows/
│   ├── ci.yml                           # Automated CI: py_compile, frontend integrity & pytest suite
│   ├── deploy-pages.yml                 # Automated GitHub Pages build & deploy from static/index.html
│   └── cloudrun-deploy.yml              # Manual workflow_dispatch template for Cloud Run + Cloud SQL
├── Dockerfile                           # Cloud Run container (python:3.11-slim, port 8080)
├── requirements.txt                     # FastAPI, Uvicorn, SQLAlchemy, psycopg, google-genai, Pydantic
└── .env.example                         # Environment variable template
```

---

## 🚀 Quickstart (Local Development)

### Prerequisites
- Python `3.11+`
- Optional: `GEMINI_API_KEY` for live Gemini 2.5 Flash generation
- Optional: PostgreSQL (`DATABASE_URL` or `DB_*` env vars); otherwise SQLite (`beanbuddy.db`) is used automatically.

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
python -m pytest -v tests/
```

---

## 🔄 GitHub Actions & GitHub Pages

| Workflow | File | Trigger | Purpose |
|---|---|---|---|
| **BeanBuddy CI** | [.github/workflows/ci.yml](.github/workflows/ci.yml) | Push / PR to `main`, `master` | Compiles `main.py`, verifies `static/index.html` integrity, and runs `python -m pytest -v tests/` against SQLite |
| **Deploy to GitHub Pages** | [.github/workflows/deploy-pages.yml](.github/workflows/deploy-pages.yml) | Push to `main` / manual | Packages `static/index.html` with static demo fallback and publishes to GitHub Pages |
| **Optional Cloud Run Deploy** | [.github/workflows/cloudrun-deploy.yml](.github/workflows/cloudrun-deploy.yml) | Manual (`workflow_dispatch`) | Template workflow to redeploy to Google Cloud Run + Cloud SQL when GCP billing & secrets are configured |

---

## 📚 Documentation

- [Architecture & SLA Design](docs/ARCHITECTURE.md) — Dual-mode backend/frontend design, 13-item station catalog, Canvas coordinate geometry, and Order SLA state machine.
- [API Reference](docs/API.md) — Complete REST & SSE endpoint specification across all 15 routes.
- [Deployment & Pop-Up Guide](docs/DEPLOYMENT.md) — GitHub Pages setup, local quickstart, and Google Cloud Builder Pop-Up (Cloud Run + Cloud SQL) deployment/teardown reference.
