# BeanBuddy Architecture & Design (`v4.0.0`)

## 1. Dual-Mode Execution Model

BeanBuddy is engineered so both the **storage tier** and **frontend runtime** degrade gracefully when cloud resources are unavailable:

| Layer | Cloud / Production Mode | Local Offline Mode | GitHub Pages Static Mode |
|---|---|---|---|
| **Frontend (`static/index.html`)** | `GET /api/stream` (SSE 1s) + REST | `GET /api/stream` (SSE 1s) + REST | In-browser simulator (`staticDemoMode`) with 1s tick |
| **Backend (`main.py`)** | FastAPI + Uvicorn (`:8080`) | FastAPI + Uvicorn (`:8080`) | Not required (optional via `?api=<backend-url>`) |
| **Database** | Cloud SQL PostgreSQL 15 via `/cloudsql/<INSTANCE_CONNECTION_NAME>` | TCP Postgres (`127.0.0.1:5432`) or `sqlite:///./beanbuddy.db` fallback | In-memory browser store (`staticStore`) |
| **AI (`gemini-2.5-flash`)** | `google-genai` SDK with Pydantic structured outputs | `google-genai` if `GEMINI_API_KEY` set, else deterministic fallback | Deterministic café responses |

### Static Demo Auto-Detection (`static/index.html`)
- Checks `?api=<backend-url>` first (`API_BASE`).
- Activates `staticDemoMode` automatically when `API_BASE` is empty and any of the following hold:
  - `window.location.hostname.endsWith('github.io')`
  - `window.location.protocol === 'file:'`
  - `?demo=1` query parameter is passed
  - Initial `GET /api/floor-state` fails with `404` or network error (when no `API_BASE` is specified).

---

## 2. Database Schema & Seed Data (`main.py`)

- **`floor_avatars`**: Active seated guests (`id`, `name`, `avatar_emoji`, `mood`, `table_id`, `activity_icon`, `chat_status`, `speech_bubble`, `created_at`).
- **`menu_items`**: 13 café items across 4 categories mapped to 3 prep stations.
- **`live_orders`**: Order queue (`id`, `avatar_id`, `customer_name`, `table_id`, `item_name`, `status`, `barista_note`, `station`, `prep_time_sec`, `created_at`).
- **`cafe_messages`**: Multi-channel chat (`channel`: `'lounge' | 'barista'`, `sender_role`: `'customer' | 'barista' | 'ai'`, `table_id`, `target_table_id`, `suggested_reply`).

On startup (`on_startup`), `Base.metadata.create_all` creates missing tables idempotently, safe `ALTER TABLE ... ADD COLUMN` checks apply schema extensions for both PostgreSQL and SQLite, and `seed_database()` seeds:
- **Rohan (T2)**: `🧑‍💻`, laptop activity (`💻`), *"Preparing system design notes, need steady caffeine"*, `Vanilla Bean Flat White` (`AT_TABLE`).
- **Ananya (T3)**: `👩‍🎨`, reading/sketching (`📖`), *"Quiet afternoon break with matcha"*, `Ceremonial Matcha Latte` (`AT_TABLE`).
- **Kabir & Sneha (T5)**: `🤝`, collaborating (`🤝`), *"Brainstorming a startup pitch over cortados"*, `Honey Lavender Latte` (`AT_TABLE`).
- Initial `lounge` and `barista` channel messages.

---

## 3. 13-Item Menu Catalog & Station Routing

| Item | Category | Station | Base Prep | Price |
|---|---|---|---|---|
| Honey Lavender Latte | Coffee | `espresso` | 45s | \$5.50 |
| Vanilla Bean Flat White | Coffee | `espresso` | 40s | \$5.25 |
| Cold Brew Tonic | Coffee | `espresso` | 30s | \$5.75 |
| Caramel Cloud Macchiato | Coffee | `espresso` | 50s | \$5.80 |
| Ceremonial Matcha Latte | Matcha & Tea | `cold_bar` | 45s | \$6.00 |
| Hojicha Roasted Tea Latte | Matcha & Tea | `cold_bar` | 40s | \$5.85 |
| Brown Sugar Boba | Matcha & Tea | `cold_bar` | 35s | \$6.25 |
| Jasmine Lychee Iced Tea | Matcha & Tea | `cold_bar` | 25s | \$5.50 |
| Warm Almond Croissant | Bakery | `kitchen` | 60s | \$4.95 |
| Blueberry Cream Scone | Bakery | `kitchen` | 50s | \$4.50 |
| Cardamom Cinnamon Bun | Bakery | `kitchen` | 55s | \$4.75 |
| Sourdough Avocado Toast | Savory | `kitchen` | 110s | \$8.50 |
| Truffle Mushroom Melt | Savory | `kitchen` | 120s | \$9.25 |

When `active_wait_sec >= 90` on any station (`QUEUED` + `BREWING` orders), `/api/predict-wait` detects a bottleneck and populates `fast_track_alternative` and `ops_insight`, rendered by `#predictiveFastTrackHint` in the Patron Dock.

---

## 4. Order Lifecycle & SLA State Machine

When `auto_sim` is enabled (`app_config["auto_sim"] = True`), `build_floor_snapshot()` advances non-cancelled orders based on elapsed time since `created_at`:

| Elapsed Window | Order Status | UI Progress | Floor Behavior |
|---|---|---|---|
| `0s – < 4s` | `QUEUED` | `25%` | Appears in Barista Admin `QUEUED` lane |
| `4s – < 9s` | `BREWING` | `50%` | Espresso counter displays `⚡ BREWING ORDER ⚡` + extra steam |
| `9s – < 15s` | `DELIVERING` | `75%` | Mocha (`🐱`) trots from counter `(520, 135)` to `table + (36, 4)` with floating item tray |
| `15s+` | `AT_TABLE` | `100%` | Served icon placed on table, emerald ready ring pulses, speech bubble updates |

Barista Admins can switch to **Manual Barista Control** via `POST /api/config/auto-sim` (`enabled: false`) and advance orders explicitly with `POST /api/orders/{id}/status`.

---

## 5. 2D Canvas Spatial Geometry (`1000 × 700` Logical Space)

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

## 6. Cache & State Consistency Guards (`v4.0.0`)

- `GET /` serves `static/index.html` with `Cache-Control: no-store, no-cache, must-revalidate` and `Pragma: no-cache` so frontend updates apply immediately without stale browser caching.
- `GET /favicon.ico` returns an inline SVG coffee icon (`200 OK`) alongside `<link rel="icon">` in `static/index.html`.
- `suggested_barista_reply` in `build_floor_snapshot()` scans `barista_messages` newest-first and suppresses a customer's suggestion once a `barista` message replies to that `table_id` (or broadcasts to all tables).
- `updateOrderTracker()` isolates `Order Journey` strictly to `selectedPatronId` (`Idle` / `0%` when a patron has no orders).
