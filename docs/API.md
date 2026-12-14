# BeanBuddy API Reference (`v4.0.0`)

All 15 endpoints are served by FastAPI (`main.py`). Structured JSON logs record `time`, `method`, `path`, `status_code`, and `duration_ms` for every non-stream HTTP request.

---

## Frontend & Static Assets

### `GET /`
Serves `static/index.html` with `Cache-Control: no-store, no-cache, must-revalidate` and `Pragma: no-cache`.

### `GET /favicon.ico`
Returns an inline SVG coffee icon (`image/svg+xml`, `200 OK`).

---

## Real-Time State & Streaming

### `GET /api/stream`
- **Query Param**: `auto_sim` (optional `bool`)
- **Response**: `text/event-stream` emitting a JSON floor snapshot every `1.0s` with clean client disconnect handling.
- **Snapshot Fields**: `avatars`, `orders`, `messages`, `lounge_messages`, `barista_messages`, `suggested_barista_reply`, `auto_sim`, `avg_prep_time_sec`, `station_loads`, `room_vibe`, `active_orders_count`, `server_time`.

### `GET /api/floor-state`
- **Query Param**: `auto_sim` (optional `bool`)
- **Response**: `200 OK` JSON snapshot built by shared `build_floor_snapshot()` (identical payload and auto-sim behavior to `/api/stream`).

### `GET /api/health`
Returns database backend type (`postgresql` or `sqlite`), ping `latency_ms`, live table row counts (`avatars`, `orders`, `menu_items`, `messages`), Gemini status (`active` vs `fallback_mode`), and `auto_sim`.
```json
{
  "status": "healthy",
  "database": { "type": "sqlite", "connected": true, "latency_ms": 0.45 },
  "table_counts": { "avatars": 3, "orders": 3, "menu_items": 13, "messages": 7 },
  "gemini": { "status": "fallback_mode", "model": "gemini-2.5-flash" },
  "auto_sim": true
}
```

---

## Guest Seating & Ordering

### `POST /api/enter`
Seats a guest and returns Mocha's welcome greeting and drink recommendation.
```json
{
  "name": "Elena",
  "avatar_emoji": "👩‍🎨",
  "mood": "Design review",
  "table_id": 4
}
```
- `table_id` is optional; when provided and unoccupied in `1..6`, the guest is seated at that exact table.

### `POST /api/order`
Creates a `LiveOrder` in `QUEUED` state with station mapping (`espresso`, `cold_bar`, `kitchen`), prep target (`prep_time_sec`), and a Gemini barista note.
```json
{
  "avatar_id": 4,
  "item_name": "Cold Brew Tonic"
}
```

### `POST /api/orders/{order_id}/advance`
Sequentially advances an order: `QUEUED -> BREWING -> DELIVERING -> AT_TABLE`.

### `POST /api/orders/{order_id}/status`
Sets an explicit status (`QUEUED`, `BREWING`, `DELIVERING`, `AT_TABLE`, `CANCELLED`) and optional `barista_note`.
```json
{
  "status": "DELIVERING",
  "barista_note": "Mocha is heading over with your drink!"
}
```

---

## AI Analytics, Chat & Icebreakers

### `GET /api/predict-wait`
- **Query Param**: `mood` (optional `str`)
- Queries active `QUEUED`/`BREWING` orders per station and returns `predicted_item`, `dynamic_wait_sec`, `fast_track_alternative` (when a station wait `>= 90s`), `ops_insight`, and `station_loads`.

### `POST /api/chat`
Handles both `lounge` and `barista` channels.
```json
{
  "channel": "barista",
  "sender_name": "Elena",
  "sender_role": "customer",
  "table_id": 4,
  "target_table_id": null,
  "message": "⏱️ How long on my order?"
}
```
- When `channel == "lounge"`: Generates a witty `mocha_response` from `Mocha (🐱)`.
- When `channel == "barista"` and `sender_role == "customer"`: Generates `suggested_barista_reply` grounded in the table's latest `LiveOrder`. Once a `barista` reply is posted for that `table_id`, `suggested_barista_reply` clears automatically in subsequent floor snapshots.

### `POST /api/icebreaker`
Generates a tailored `<22 word` icebreaker between two patrons.
```json
{
  "from_avatar_id": 1,
  "target_avatar_id": 2
}
```

---

## Configuration & Reset

### `GET /api/config/auto-sim` & `POST /api/config/auto-sim`
Gets or sets server-wide auto-progression (`{ "enabled": true | false }`).

### `POST /api/reset`
Clears active avatars/orders/messages and re-seeds the baseline demo tables (`Rohan` at T2, `Ananya` at T3, `Kabir & Sneha` at T5).
