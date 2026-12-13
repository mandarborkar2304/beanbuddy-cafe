# BeanBuddy Architecture & Design

## 1. Dual-Mode Execution Model

BeanBuddy is engineered so both the **storage tier** and **frontend runtime** degrade gracefully when cloud resources are unavailable:

| Layer | Cloud / Production Mode | Local Offline Mode | GitHub Pages Static Mode |
|---|---|---|---|
| **Frontend (`static/index.html`)** | `GET /api/stream` (SSE 1s) + REST | `GET /api/stream` (SSE 1s) + REST | In-browser simulator (`staticDemoMode`) with 1s tick |
| **Backend (`main.py`)** | FastAPI + Uvicorn (`:8080`) | FastAPI + Uvicorn (`:8080`) | Not required (optional via `?api=<backend-url>`) |
| **Database** | Cloud SQL PostgreSQL 15 via `/cloudsql/<INSTANCE_CONNECTION_NAME>` | TCP Postgres (`127.0.0.1:5432`) or `sqlite:///./beanbuddy.db` fallback | In-memory browser store |
| **AI (`gemini-2.5-flash`)** | `google-genai` SDK with Pydantic structured outputs | `google-genai` if `GEMINI_API_KEY` set, else deterministic fallback | Deterministic café responses |

---

## 2. Database Schema (`main.py`)

- **`floor_avatars`**: Active seated guests (`id`, `name`, `avatar_emoji`, `mood`, `table_id`, `activity_icon`, `chat_status`, `speech_bubble`, `created_at`).
- **`menu_items`**: 13 café items across 4 categories (`Coffee`, `Matcha & Tea`, `Bakery`, `Savory`) mapped to 3 prep stations (`espresso`, `cold_bar`, `kitchen`) with `base_prep_sec`.
- **`live_orders`**: Order queue (`id`, `avatar_id`, `customer_name`, `table_id`, `item_name`, `status`, `barista_note`, `station`, `prep_time_sec`, `created_at`).
- **`cafe_messages`**: Multi-channel chat (`channel`: `'lounge' | 'barista'`, `sender_role`: `'customer' | 'barista' | 'ai'`, `table_id`, `target_table_id`, `suggested_reply`).

On startup (`on_startup`), `Base.metadata.create_all` creates missing tables idempotently, safe `ALTER TABLE ... ADD COLUMN` checks apply schema extensions, and `seed_database()` seeds 13 menu items, 3 occupied tables (4 guests: Rohan at T2, Ananya at T3, Kabir & Sneha at T5), initial served orders, and sample Lounge + Barista Desk messages.

---

## 3. Order Lifecycle & SLA State Machine

When `auto_sim` is enabled (`app_config["auto_sim"] = True`), `build_floor_snapshot()` advances non-cancelled orders based on elapsed time since `created_at`:

| Elapsed Window | Order Status | UI Progress | Floor Behavior |
|---|---|---|---|
| `0s – < 4s` | `QUEUED` | `25%` | Appears in Barista Admin `QUEUED` lane |
| `4s – < 9s` | `BREWING` | `50%` | Espresso counter displays `⚡ BREWING ORDER ⚡` + extra steam |
| `9s – < 15s` | `DELIVERING` | `75%` | Mocha (`🐱`) trots from counter `(520, 135)` to `table + (36, 4)` with floating item tray |
| `15s+` | `AT_TABLE` | `100%` | Served icon placed on table, emerald ready ring pulses, speech bubble updates |

Barista Admins can switch to **Manual Barista Control** via `POST /api/config/auto-sim` (`enabled: false`) and advance orders explicitly with `POST /api/orders/{id}/status`.

---

## 4. 2D Canvas Spatial Geometry (`1000 × 700` Logical Space)

The canvas scales responsively inside its `68%` desktop viewport container using `devicePixelRatio` and uniform `Math.min(rect.width / 1000, rect.height / 700)` projection:
- **Entrance**: `(80, 350)`
- **Espresso Counter & Barista**: `x=500..880, y=55..130` (Barista at `(750, 44)`, Espresso Machine at `(750, 92)`)
- **Tables**:
  - `T1`: `(230, 220)` (radius `46`)
  - `T2`: `(230, 490)` (radius `46`)
  - `T3`: `(460, 260)` (radius `52`)
  - `T4`: `(460, 510)` (radius `52`)
  - `T5`: `(740, 240)` (radius `56`)
  - `T6`: `(740, 500)` (radius `56`)

Clicking within `34px` of an avatar token or within `table.radius + 6px` of an occupied table selects that patron and opens the Icebreaker Popover. Clicking an empty table opens `#checkInModal` with `pendingTargetTableId` locked to that table.

---

## 5. Cache & Consistency Guards

- `GET /` serves `static/index.html` with `Cache-Control: no-store, no-cache, must-revalidate` and `Pragma: no-cache` so frontend fixes take effect immediately without stale browser disk caching.
- `GET /favicon.ico` returns an inline SVG coffee icon (`200 OK`) to avoid console/log `404` noise.
- `suggested_barista_reply` in `build_floor_snapshot()` scans `barista_messages` newest-first and stops surfacing a customer's suggestion once a `barista` message replies to that `table_id` (or broadcasts to all tables).
