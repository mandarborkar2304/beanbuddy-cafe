import os
import sys
import tempfile

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

# Force isolated SQLite database for tests before importing main
_tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp_db.close()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp_db.name}"

from fastapi.testclient import TestClient  # noqa: E402
import main  # noqa: E402


def _make_client():
    with TestClient(main.app) as client:
        yield client


def test_root_no_cache_and_favicon():
    with TestClient(main.app) as client:
        res = client.get("/")
        assert res.status_code == 200
        assert "no-store" in res.headers.get("cache-control", "")
        assert "BeanBuddy" in res.text

        fav = client.get("/favicon.ico")
        assert fav.status_code == 200
        assert "svg" in fav.headers.get("content-type", "")


def test_health_and_initial_seed():
    with TestClient(main.app) as client:
        client.post("/api/reset")
        res = client.get("/api/health")
        assert res.status_code == 200
        data = res.json()
        assert data["status"] == "healthy"
        assert data["table_counts"]["avatars"] == 3
        assert data["table_counts"]["orders"] == 3
        assert data["table_counts"]["menu_items"] == 13


def test_enter_specific_empty_table():
    with TestClient(main.app) as client:
        client.post("/api/reset")
        res = client.post(
            "/api/enter",
            json={
                "name": "Elena",
                "avatar_emoji": "👩‍🎨",
                "mood": "Design review",
                "table_id": 4,
            },
        )
        assert res.status_code == 200
        payload = res.json()
        assert payload["avatar"]["table_id"] == 4
        assert payload["avatar"]["name"] == "Elena"


def test_order_lifecycle_and_manual_status():
    with TestClient(main.app) as client:
        client.post("/api/reset")
        floor = client.get("/api/floor-state").json()
        rohan_id = floor["avatars"][0]["id"]

        order_res = client.post(
            "/api/order",
            json={"avatar_id": rohan_id, "item_name": "Cold Brew Tonic"},
        )
        assert order_res.status_code == 200
        order = order_res.json()
        assert order["status"] == "QUEUED"

        status_res = client.post(
            f"/api/orders/{order['id']}/status",
            json={"status": "DELIVERING", "barista_note": "On the way with Mocha!"},
        )
        assert status_res.status_code == 200
        assert status_res.json()["status"] == "DELIVERING"


def test_barista_suggested_reply_clears_after_barista_responds():
    with TestClient(main.app) as client:
        client.post("/api/reset")

        # Customer asks Barista at Table 3
        ask_res = client.post(
            "/api/chat",
            json={
                "channel": "barista",
                "sender_role": "customer",
                "sender_name": "Ananya",
                "table_id": 3,
                "message": "Can I get extra ice?",
            },
        )
        assert ask_res.status_code == 200
        assert ask_res.json()["suggested_barista_reply"]

        state_before = client.get("/api/floor-state").json()
        assert state_before["suggested_barista_reply"] is not None
        assert state_before["suggested_barista_reply"]["table_id"] == 3

        # Barista sends reply to Table 3
        reply_res = client.post(
            "/api/chat",
            json={
                "channel": "barista",
                "sender_role": "barista",
                "sender_name": "Barista Alex",
                "table_id": 0,
                "target_table_id": 3,
                "message": "Extra ice coming right up!",
            },
        )
        assert reply_res.status_code == 200

        state_after = client.get("/api/floor-state").json()
        assert state_after["suggested_barista_reply"] is None


def test_lounge_chat_icebreaker_and_predict_wait():
    with TestClient(main.app) as client:
        client.post("/api/reset")
        floor = client.get("/api/floor-state").json()
        rohan = floor["avatars"][0]
        ananya = floor["avatars"][1]

        ice_res = client.post(
            "/api/icebreaker",
            json={"from_avatar_id": rohan["id"], "target_avatar_id": ananya["id"]},
        )
        assert ice_res.status_code == 200
        assert ice_res.json()["icebreaker"]

        chat_res = client.post(
            "/api/chat",
            json={
                "channel": "lounge",
                "sender_name": rohan["name"],
                "table_id": rohan["table_id"],
                "message": "Anyone up for coffee?",
            },
        )
        assert chat_res.status_code == 200
        assert chat_res.json()["mocha_response"] is not None

        pred_res = client.get("/api/predict-wait")
        assert pred_res.status_code == 200
        assert "dynamic_wait_sec" in pred_res.json()
