import os
import json
import time
import asyncio
import logging
from datetime import datetime, timezone
from typing import List, Optional, Dict, Any

from fastapi import FastAPI, Depends, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, Column, Integer, String, Float, Boolean, DateTime, text
from sqlalchemy.orm import declarative_base, sessionmaker, Session

# Configure Logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("beanbuddy")

# ==========================================
# Database Configuration (gcp-cloudrun-sql)
# ==========================================
INSTANCE_CONNECTION_NAME = os.getenv("INSTANCE_CONNECTION_NAME")
DB_USER = os.getenv("DB_USER", "postgres")
DB_PASS = os.getenv("DB_PASS", "postgres")
DB_NAME = os.getenv("DB_NAME", "beanbuddy")
DB_HOST = os.getenv("DB_HOST", "127.0.0.1")
DB_PORT = os.getenv("DB_PORT", "5432")

# Dual connection mode:
# 1. Cloud Run via Unix domain socket at /cloudsql/$INSTANCE_CONNECTION_NAME
# 2. Local/proxy via TCP or DATABASE_URL
if INSTANCE_CONNECTION_NAME:
    DATABASE_URL = f"postgresql+psycopg://{DB_USER}:{DB_PASS}@/{DB_NAME}?host=/cloudsql/{INSTANCE_CONNECTION_NAME}"
    logger.info(f"Using Cloud SQL Unix socket: /cloudsql/{INSTANCE_CONNECTION_NAME}")
elif os.getenv("DATABASE_URL"):
    DATABASE_URL = os.getenv("DATABASE_URL")
    logger.info("Using DATABASE_URL from environment.")
else:
    DATABASE_URL = f"postgresql+psycopg://{DB_USER}:{DB_PASS}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
    logger.info(f"Targeting PostgreSQL at {DB_HOST}:{DB_PORT}/{DB_NAME}")

is_sqlite = False
try:
    if DATABASE_URL.startswith("sqlite"):
        engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
        is_sqlite = True
    else:
        engine = create_engine(DATABASE_URL, pool_pre_ping=True)
        with engine.connect() as conn:
            pass
        logger.info("Connected to PostgreSQL successfully.")
except Exception as e:
    if not INSTANCE_CONNECTION_NAME:
        logger.warning(f"PostgreSQL connection unavailable ({e}). Falling back to local SQLite beanbuddy.db for offline demo.")
        DATABASE_URL = "sqlite:///./beanbuddy.db"
        engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
        is_sqlite = True
    else:
        logger.error(f"Failed to connect to Cloud SQL instance: {e}")
        raise e

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# ==========================================
# SQLAlchemy Models
# ==========================================
class FloorAvatar(Base):
    __tablename__ = "floor_avatars"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    name = Column(String(100), nullable=False)
    avatar_emoji = Column(String(10), nullable=False, default="☕")
    mood = Column(String(255), nullable=False, default="Relaxed")
    table_id = Column(Integer, nullable=False)
    activity_icon = Column(String(20), nullable=False, default="☕")  # 💻, 📖, 🤝, ☕
    chat_status = Column(String(255), nullable=True, default="Open to chat")
    speech_bubble = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)


class MenuItem(Base):
    __tablename__ = "menu_items"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    name = Column(String(120), unique=True, nullable=False)
    category = Column(String(50), nullable=False)  # Coffee, Matcha & Tea, Bakery, Savory
    base_prep_sec = Column(Integer, nullable=False, default=45)
    station = Column(String(50), nullable=False, default="espresso")  # espresso, cold_bar, kitchen
    popularity_score = Column(Float, nullable=False, default=4.8)
    price = Column(Float, nullable=False, default=5.50)
    description = Column(String(255), nullable=True)


class LiveOrder(Base):
    __tablename__ = "live_orders"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    avatar_id = Column(Integer, nullable=False)
    customer_name = Column(String(100), nullable=False)
    table_id = Column(Integer, nullable=False)
    item_name = Column(String(100), nullable=False)
    status = Column(String(30), nullable=False, default="QUEUED")  # QUEUED, BREWING, DELIVERING, AT_TABLE, CANCELLED
    barista_note = Column(String(255), nullable=True)
    station = Column(String(50), nullable=False, default="espresso")
    prep_time_sec = Column(Integer, nullable=False, default=45)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)


class CafeMessage(Base):
    __tablename__ = "cafe_messages"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    sender_name = Column(String(100), nullable=False)
    sender_role = Column(String(20), nullable=False, default="customer")  # customer, barista, ai
    channel = Column(String(30), nullable=False, default="lounge")  # lounge, barista
    table_id = Column(Integer, nullable=False, default=0)
    target_table_id = Column(Integer, nullable=True)
    message = Column(String(500), nullable=False)
    is_ai = Column(Boolean, nullable=False, default=False)
    suggested_reply = Column(String(500), nullable=True)  # Grounded Gemini reply for Barista Admin
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ==========================================
# Global Application Config (Auto-Progression)
# ==========================================
app_config = {
    "auto_sim": True
}


# ==========================================
# Gemini API Setup (gemini-cafe-agent)
# ==========================================
gemini_client = None
try:
    from google import genai
    from google.genai import types

    gemini_client = genai.Client()
    logger.info("Google GenAI client initialized with gemini-2.5-flash.")
except Exception as e:
    logger.warning(f"Google GenAI client not initialized ({e}). Smart fallback active.")
    gemini_client = None


# ==========================================
# Pydantic Schemas
# ==========================================
class EnterRequest(BaseModel):
    name: str = Field(..., example="Elena")
    avatar_emoji: str = Field(..., example="👩🎨")
    mood: str = Field(..., example="Need creative spark for watercolor")
    table_id: Optional[int] = Field(None, example=4)


class EnterAIResponse(BaseModel):
    assigned_table_id: int = Field(description="Unoccupied table number strictly between 1 and 6")
    recommended_item: str = Field(description="Delightful café drink or snack matching guest mood")
    greeting: str = Field(description="Cute welcoming greeting under 22 words from Mocha the Café Cat (🐱)")


class OrderRequest(BaseModel):
    avatar_id: int = Field(..., example=1)
    item_name: str = Field(..., example="Honey Lavender Latte")


class BaristaAINote(BaseModel):
    barista_note: str = Field(description="Witty, warm barista note under 20 words about preparing the order")


class PredictiveWaitResponse(BaseModel):
    predicted_item: str = Field(description="Recommended item based on queue status and popularity")
    dynamic_wait_sec: int = Field(description="Estimated wait time in seconds")
    fast_track_alternative: Optional[str] = Field(description="Alternative item with low wait time if bottleneck detected")
    ops_insight: str = Field(description="Actionable operational insight for baristas")
    station_loads: Dict[str, Any] = Field(description="Active queue counts and wait times per station")


class ChatRequest(BaseModel):
    channel: Optional[str] = "lounge"  # lounge or barista
    sender_name: str = Field(..., example="Rohan")
    sender_role: Optional[str] = "customer"  # customer, barista, or ai
    table_id: int = Field(0, example=2)
    target_table_id: Optional[int] = None
    message: str = Field(..., example="Anyone working on distributed systems today?")


class OrderStatusUpdateRequest(BaseModel):
    status: str = Field(..., example="DELIVERING")  # QUEUED, BREWING, DELIVERING, AT_TABLE, CANCELLED
    barista_note: Optional[str] = None


class AutoSimConfigRequest(BaseModel):
    enabled: bool


class IcebreakerRequest(BaseModel):
    from_avatar_id: Optional[int] = None
    from_name: Optional[str] = "You"
    from_mood: Optional[str] = "Enjoying coffee"
    target_avatar_id: int = Field(..., example=2)


# Menu Catalog of 13 Scandinavian Café Items
MENU_CATALOG = [
    # Espresso Bar
    {"name": "Honey Lavender Latte", "category": "Coffee", "base_prep_sec": 45, "station": "espresso", "popularity_score": 4.9, "price": 5.50, "description": "Oat milk & lavender infusion"},
    {"name": "Vanilla Bean Flat White", "category": "Coffee", "base_prep_sec": 40, "station": "espresso", "popularity_score": 4.8, "price": 5.25, "description": "Double ristretto with microfoam"},
    {"name": "Cold Brew Tonic", "category": "Coffee", "base_prep_sec": 30, "station": "espresso", "popularity_score": 4.7, "price": 5.75, "description": "Ethiopian single-origin & citrus"},
    {"name": "Caramel Cloud Macchiato", "category": "Coffee", "base_prep_sec": 50, "station": "espresso", "popularity_score": 4.8, "price": 5.80, "description": "Espresso with salted caramel foam"},
    # Cold Bar
    {"name": "Ceremonial Matcha Latte", "category": "Matcha & Tea", "base_prep_sec": 45, "station": "cold_bar", "popularity_score": 4.9, "price": 6.00, "description": "Stone-ground Uji matcha & oat"},
    {"name": "Hojicha Roasted Tea Latte", "category": "Matcha & Tea", "base_prep_sec": 40, "station": "cold_bar", "popularity_score": 4.7, "price": 5.85, "description": "Toasty Kyoto roasted green tea"},
    {"name": "Brown Sugar Boba", "category": "Matcha & Tea", "base_prep_sec": 35, "station": "cold_bar", "popularity_score": 4.9, "price": 6.25, "description": "Slow-simmered tapioca pearls"},
    {"name": "Jasmine Lychee Iced Tea", "category": "Matcha & Tea", "base_prep_sec": 25, "station": "cold_bar", "popularity_score": 4.6, "price": 5.50, "description": "Cold-steeped blossom & lychee"},
    # Kitchen Prep
    {"name": "Warm Almond Croissant", "category": "Bakery", "base_prep_sec": 60, "station": "kitchen", "popularity_score": 4.9, "price": 4.95, "description": "Flaky butter pastry & frangipane"},
    {"name": "Blueberry Cream Scone", "category": "Bakery", "base_prep_sec": 50, "station": "kitchen", "popularity_score": 4.6, "price": 4.50, "description": "Wild berries & clotted cream"},
    {"name": "Cardamom Cinnamon Bun", "category": "Bakery", "base_prep_sec": 55, "station": "kitchen", "popularity_score": 4.8, "price": 4.75, "description": "Swedish kanelbulle with pearl sugar"},
    {"name": "Sourdough Avocado Toast", "category": "Savory", "base_prep_sec": 110, "station": "kitchen", "popularity_score": 4.8, "price": 8.50, "description": "Hass avocado & Aleppo pepper"},
    {"name": "Truffle Mushroom Melt", "category": "Savory", "base_prep_sec": 120, "station": "kitchen", "popularity_score": 4.7, "price": 9.25, "description": "Sautéed cremini & gruyère on rye"}
]


# ==========================================
# FastAPI Application & Structured JSON Logging
# ==========================================
app = FastAPI(
    title="BeanBuddy Café 2D Spatial Platform",
    description="Real-Time 2D Spatial Café with Customer ↔ Barista Chat & Barista Admin Control Dashboard",
    version="4.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def structured_json_logging_middleware(request: Request, call_next):
    start_time = time.perf_counter()
    response: Response = await call_next(request)
    duration_ms = round((time.perf_counter() - start_time) * 1000, 2)

    path = request.url.path
    if not path.startswith("/static") and path != "/api/stream":
        log_data = {
            "time": datetime.now(timezone.utc).isoformat(),
            "method": request.method,
            "path": path,
            "status_code": response.status_code,
            "duration_ms": duration_ms
        }
        logger.info(json.dumps(log_data))

    return response


# ==========================================
# Startup Lifecycle & Seeding Realistic Patrons
# ==========================================
def seed_database(db: Session):
    """
    Seed 13 MenuItems, 4 realistic diverse patrons (Rohan, Ananya, Kabir & Sneha),
    and active orders / lounge messages / barista messages.
    """
    # 1. Seed Menu Items
    existing_items = {m.name: m for m in db.query(MenuItem).all()}
    for item_data in MENU_CATALOG:
        if item_data["name"] not in existing_items:
            m = MenuItem(**item_data)
            db.add(m)
    db.commit()

    # 2. Seed 4 Realistic Diverse Patrons
    existing_avatars = {a.table_id: a for a in db.query(FloorAvatar).all()}

    # Rohan (Table 2): Working on laptop (💻)
    if 2 not in existing_avatars:
        rohan = FloorAvatar(
            name="Rohan",
            avatar_emoji="🧑💻",
            mood="Preparing system design notes, need steady caffeine",
            table_id=2,
            activity_icon="💻",
            chat_status="Deep focus mode — open to quick tech chats",
            speech_bubble="Deep focus mode — open to quick tech chats 💻☕",
            created_at=datetime.now(timezone.utc)
        )
        db.add(rohan)
        db.flush()

        order_rohan = LiveOrder(
            avatar_id=rohan.id,
            customer_name=rohan.name,
            table_id=2,
            item_name="Vanilla Bean Flat White",
            status="AT_TABLE",
            station="espresso",
            prep_time_sec=40,
            barista_note="Silky double ristretto with microfoam! ☕⚡",
            created_at=datetime.now(timezone.utc)
        )
        db.add(order_rohan)

    # Ananya (Table 3): Reading & sketching (📖)
    if 3 not in existing_avatars:
        ananya = FloorAvatar(
            name="Ananya",
            avatar_emoji="👩🎨",
            mood="Quiet afternoon break with matcha",
            table_id=3,
            activity_icon="📖",
            chat_status="Loving the calm corner vibe",
            speech_bubble="Loving the calm corner vibe 🍵📖",
            created_at=datetime.now(timezone.utc)
        )
        db.add(ananya)
        db.flush()

        order_ananya = LiveOrder(
            avatar_id=ananya.id,
            customer_name=ananya.name,
            table_id=3,
            item_name="Ceremonial Matcha Latte",
            status="AT_TABLE",
            station="cold_bar",
            prep_time_sec=45,
            barista_note="Whisked Uji matcha with microfoam! 🍵✨",
            created_at=datetime.now(timezone.utc)
        )
        db.add(order_ananya)

    # Kabir & Sneha (Table 5): Collaborating (🤝)
    if 5 not in existing_avatars:
        kabir_sneha = FloorAvatar(
            name="Kabir & Sneha",
            avatar_emoji="🤝",
            mood="Brainstorming a startup pitch over cortados",
            table_id=5,
            activity_icon="🤝",
            chat_status="Happy to bounce product ideas!",
            speech_bubble="Happy to bounce product ideas! 🚀☕",
            created_at=datetime.now(timezone.utc)
        )
        db.add(kabir_sneha)
        db.flush()

        order_duo = LiveOrder(
            avatar_id=kabir_sneha.id,
            customer_name=kabir_sneha.name,
            table_id=5,
            item_name="Honey Lavender Latte",
            status="AT_TABLE",
            station="espresso",
            prep_time_sec=45,
            barista_note="Double espresso with lavender honey! ☕✨",
            created_at=datetime.now(timezone.utc)
        )
        db.add(order_duo)

    # 3. Seed Initial Messages (Lounge and Barista Channels)
    if db.query(CafeMessage).count() == 0:
        msgs = [
            # Lounge Channel
            CafeMessage(sender_name="Mocha (🐱)", sender_role="ai", channel="lounge", table_id=0, message="Purr! Welcome to BeanBuddy Café! Scan the QR code in the header to join our live floor! 🐾", is_ai=True, created_at=datetime.now(timezone.utc)),
            CafeMessage(sender_name="Rohan", sender_role="customer", channel="lounge", table_id=2, message="Reviewing distributed consensus algorithms at Table 2. Flat white is keeping me sharp 💻☕", is_ai=False, created_at=datetime.now(timezone.utc)),
            CafeMessage(sender_name="Ananya", sender_role="customer", channel="lounge", table_id=3, message="The corner light at Table 3 is wonderful for sketching watercolor studies. Loving the matcha! 🍵📖", is_ai=False, created_at=datetime.now(timezone.utc)),
            CafeMessage(sender_name="Kabir & Sneha", sender_role="customer", channel="lounge", table_id=5, message="Refining our seed deck over at Table 5! If anyone wants to jam on AI agent UX, say hi! 🤝🚀", is_ai=False, created_at=datetime.now(timezone.utc)),

            # Dedicated Barista Desk Channel
            CafeMessage(
                sender_name="Barista Alex",
                sender_role="barista",
                channel="barista",
                table_id=0,
                target_table_id=None,
                message="Good afternoon! Barista Desk is online. Let me know if you need milk adjustments, extra napkins, or water! ☕✨",
                is_ai=False,
                created_at=datetime.now(timezone.utc)
            ),
            CafeMessage(
                sender_name="Rohan",
                sender_role="customer",
                channel="barista",
                table_id=2,
                target_table_id=None,
                message="Hey Alex! Could I get a glass of cold water at Table 2 when you get a second?",
                is_ai=False,
                suggested_reply="On it Rohan! Cold water carafe heading to Table 2 right now! 🧊✨",
                created_at=datetime.now(timezone.utc)
            ),
            CafeMessage(
                sender_name="Barista Alex",
                sender_role="barista",
                channel="barista",
                table_id=0,
                target_table_id=2,
                message="On it Rohan! Cold water carafe heading to Table 2 right now! 🧊✨",
                is_ai=False,
                created_at=datetime.now(timezone.utc)
            )
        ]
        for m in msgs:
            db.add(m)

    db.commit()


@app.on_event("startup")
def on_startup():
    Base.metadata.create_all(bind=engine)

    # Safe column migration check for PostgreSQL & SQLite
    try:
        with engine.connect() as conn:
            if is_sqlite:
                for tbl, cols in [
                    ("floor_avatars", [("activity_icon", "VARCHAR(20) DEFAULT '☕'"), ("chat_status", "VARCHAR(255) DEFAULT 'Open to chat'")]),
                    ("cafe_messages", [("channel", "VARCHAR(30) DEFAULT 'lounge'"), ("sender_role", "VARCHAR(20) DEFAULT 'customer'"), ("target_table_id", "INTEGER"), ("suggested_reply", "VARCHAR(500)")])
                ]:
                    try:
                        res = conn.execute(text(f"PRAGMA table_info({tbl});")).fetchall()
                        existing_cols = [r[1] for r in res]
                        for c_name, c_def in cols:
                            if c_name not in existing_cols:
                                conn.execute(text(f"ALTER TABLE {tbl} ADD COLUMN {c_name} {c_def};"))
                    except Exception as ex:
                        logger.info(f"SQLite migration check note for {tbl}: {ex}")
                conn.commit()
            else:
                conn.execute(text("ALTER TABLE floor_avatars ADD COLUMN IF NOT EXISTS activity_icon VARCHAR(20) DEFAULT '☕';"))
                conn.execute(text("ALTER TABLE floor_avatars ADD COLUMN IF NOT EXISTS chat_status VARCHAR(255) DEFAULT 'Open to chat';"))
                conn.execute(text("ALTER TABLE cafe_messages ADD COLUMN IF NOT EXISTS channel VARCHAR(30) DEFAULT 'lounge';"))
                conn.execute(text("ALTER TABLE cafe_messages ADD COLUMN IF NOT EXISTS sender_role VARCHAR(20) DEFAULT 'customer';"))
                conn.execute(text("ALTER TABLE cafe_messages ADD COLUMN IF NOT EXISTS target_table_id INTEGER;"))
                conn.execute(text("ALTER TABLE cafe_messages ADD COLUMN IF NOT EXISTS suggested_reply VARCHAR(500);"))
                conn.commit()
    except Exception as e:
        logger.info(f"Column migration check note: {e}")

    db = SessionLocal()
    try:
        seed_database(db)
        logger.info("Database initialized with 4 realistic diverse patrons.")
    finally:
        db.close()


# Static Files
os.makedirs("static", exist_ok=True)
app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/")
def serve_index():
    return FileResponse(
        "static/index.html",
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate",
            "Pragma": "no-cache"
        }
    )


@app.get("/favicon.ico")
def serve_favicon():
    svg = "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'><rect width='64' height='64' rx='14' fill='#18181B'/><text x='50%' y='54%' dominant-baseline='middle' text-anchor='middle' font-size='34'>☕</text></svg>"
    return Response(content=svg, media_type="image/svg+xml")


# ==========================================
# Auto-Progression Configuration Endpoints
# ==========================================
@app.get("/api/config/auto-sim")
def get_auto_sim():
    """Returns current auto-progression setting."""
    return {"auto_sim": app_config["auto_sim"]}


@app.post("/api/config/auto-sim")
def set_auto_sim(req: AutoSimConfigRequest):
    """Allows Barista Admin to enable or disable automated order progression."""
    app_config["auto_sim"] = req.enabled
    logger.info(f"Auto-simulation progression updated to: {req.enabled}")
    return {"auto_sim": app_config["auto_sim"]}


# ==========================================
# Predictive Analytics Engine
# ==========================================
def calculate_station_loads(db: Session) -> Dict[str, Any]:
    active = db.query(LiveOrder).filter(LiveOrder.status.in_(["QUEUED", "BREWING"])).all()

    loads = {
        "espresso": {"queue_count": 0, "active_wait_sec": 0, "active_items": []},
        "cold_bar": {"queue_count": 0, "active_wait_sec": 0, "active_items": []},
        "kitchen": {"queue_count": 0, "active_wait_sec": 0, "active_items": []}
    }

    for o in active:
        st = o.station if o.station in loads else "espresso"
        loads[st]["queue_count"] += 1
        loads[st]["active_wait_sec"] += o.prep_time_sec or 45
        loads[st]["active_items"].append(o.item_name)

    return loads


@app.get("/api/predict-wait")
def get_predict_wait(mood: Optional[str] = None, db: Session = Depends(get_db)):
    """Predictive Queue Analytics & Bottleneck Detection."""
    station_loads = calculate_station_loads(db)

    bottleneck_station = None
    for st, data in station_loads.items():
        if data["active_wait_sec"] >= 90:
            bottleneck_station = st
            break

    if bottleneck_station == "espresso":
        predicted = "Jasmine Lychee Iced Tea"
        fast_track = "Cold Brew Tonic"
        dynamic_wait = station_loads["espresso"]["active_wait_sec"] + 45
        insight = "Espresso bar busy; steer guests toward refreshing cold-bar teas or pre-baked pastries."
    elif bottleneck_station == "kitchen":
        predicted = "Honey Lavender Latte"
        fast_track = "Warm Almond Croissant"
        dynamic_wait = station_loads["kitchen"]["active_wait_sec"] + 60
        insight = "Kitchen queue backed up; espresso bar running at top speed with <45s wait."
    else:
        predicted = "Honey Lavender Latte"
        fast_track = None
        dynamic_wait = 45
        insight = "All stations running smoothly. Optimum speed across espresso, cold bar, and kitchen."

    if gemini_client:
        try:
            from google.genai import types
            prompt = (
                f"You are the Operations AI at BeanBuddy Café.\n"
                f"Station Loads:\n"
                f"- Espresso: {station_loads['espresso']['queue_count']} orders, wait: {station_loads['espresso']['active_wait_sec']}s\n"
                f"- Cold Bar: {station_loads['cold_bar']['queue_count']} orders, wait: {station_loads['cold_bar']['active_wait_sec']}s\n"
                f"- Kitchen: {station_loads['kitchen']['queue_count']} orders, wait: {station_loads['kitchen']['active_wait_sec']}s\n"
                f"Guest mood: '{mood or 'Afternoon coffee break'}'\n"
                f"Provide structured JSON with: predicted_item, dynamic_wait_sec (int), fast_track_alternative (item with <35s wait if bottleneck > 90s, else null), and ops_insight (<25 words)."
            )
            response = gemini_client.models.generate_content(
                model="gemini-2.5-flash",
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=PredictiveWaitResponse,
                    temperature=0.7
                )
            )
            parsed = json.loads(response.text)
            return parsed
        except Exception as e:
            logger.warning(f"Gemini predictive wait API error: {e}")

    return {
        "predicted_item": predicted,
        "dynamic_wait_sec": dynamic_wait,
        "fast_track_alternative": fast_track,
        "ops_insight": insight,
        "station_loads": station_loads
    }


# ==========================================
# Shared Floor Snapshot Builder
# ==========================================
def build_floor_snapshot(db: Session, effective_auto_sim: bool) -> Dict[str, Any]:
    """Builds the unified floor snapshot used by both /api/stream and /api/floor-state."""
    now = datetime.now(timezone.utc)

    if effective_auto_sim:
        orders = db.query(LiveOrder).all()
        for o in orders:
            if o.status == "CANCELLED":
                continue
            t = o.created_at
            if t.tzinfo is None:
                t = t.replace(tzinfo=timezone.utc)
            elapsed = (now - t).total_seconds()

            if elapsed < 4.0:
                target = "QUEUED"
            elif elapsed < 9.0:
                target = "BREWING"
            elif elapsed < 15.0:
                target = "DELIVERING"
            else:
                target = "AT_TABLE"

            if o.status != target:
                o.status = target
                if target == "AT_TABLE":
                    av = db.query(FloorAvatar).filter(FloorAvatar.id == o.avatar_id).first()
                    if av:
                        av.speech_bubble = f"Mmm, enjoying my {o.item_name}! 😋✨"
        db.commit()

    avatars = db.query(FloorAvatar).order_by(FloorAvatar.table_id.asc()).all()
    orders = db.query(LiveOrder).order_by(LiveOrder.id.asc()).all()
    all_messages = db.query(CafeMessage).order_by(CafeMessage.id.desc()).limit(35).all()
    station_loads = calculate_station_loads(db)

    active_brewing = [o for o in orders if o.status in ["QUEUED", "BREWING", "DELIVERING"]]
    if len(avatars) == 0:
        room_vibe = "Quiet morning prep • Single-origin espresso aroma fills the spatial café ☕✨"
    elif active_brewing:
        items_str = ", ".join(set(o.item_name for o in active_brewing[:3]))
        room_vibe = f"Active espresso rhythm • Crafting {items_str} with lo-fi beats playing 🎶🔥"
    else:
        room_vibe = f"Authentic afternoon hum • {len(avatars)} seated tables deep in creative flow & tech chats 🍵💻"

    lounge_msgs = [m for m in all_messages if getattr(m, 'channel', 'lounge') == 'lounge']
    barista_msgs = [m for m in all_messages if getattr(m, 'channel', 'lounge') == 'barista']

    # Only surface a suggested reply if the barista has not already replied after that customer message
    latest_suggested = None
    replied_tables = set()
    for bm in barista_msgs:
        role = getattr(bm, 'sender_role', 'customer') or 'customer'
        if role == 'barista':
            target_t = getattr(bm, 'target_table_id', None)
            if target_t is None:
                break
            replied_tables.add(target_t)
        elif role == 'customer' and getattr(bm, 'suggested_reply', None):
            if bm.table_id not in replied_tables:
                latest_suggested = {
                    "message_id": bm.id,
                    "table_id": bm.table_id,
                    "sender_name": bm.sender_name,
                    "customer_message": bm.message,
                    "suggested_reply": bm.suggested_reply
                }
            break

    avg_prep = round(sum(o.prep_time_sec or 45 for o in orders) / max(len(orders), 1))

    return {
        "avatars": [
            {
                "id": a.id,
                "name": a.name,
                "avatar_emoji": a.avatar_emoji,
                "mood": a.mood,
                "table_id": a.table_id,
                "activity_icon": getattr(a, 'activity_icon', '☕') or '☕',
                "chat_status": getattr(a, 'chat_status', 'Open to chat') or 'Open to chat',
                "speech_bubble": a.speech_bubble,
                "created_at": a.created_at.isoformat()
            }
            for a in avatars
        ],
        "orders": [
            {
                "id": o.id,
                "avatar_id": o.avatar_id,
                "customer_name": o.customer_name,
                "table_id": o.table_id,
                "item_name": o.item_name,
                "status": o.status,
                "station": o.station,
                "prep_time_sec": o.prep_time_sec,
                "barista_note": o.barista_note,
                "created_at": o.created_at.isoformat()
            }
            for o in orders
        ],
        "messages": [
            {
                "id": m.id,
                "sender_name": m.sender_name,
                "sender_role": getattr(m, 'sender_role', 'customer') or 'customer',
                "channel": getattr(m, 'channel', 'lounge') or 'lounge',
                "table_id": m.table_id,
                "target_table_id": getattr(m, 'target_table_id', None),
                "message": m.message,
                "is_ai": m.is_ai,
                "suggested_reply": getattr(m, 'suggested_reply', None),
                "created_at": m.created_at.isoformat()
            }
            for m in reversed(all_messages[:15])
        ],
        "lounge_messages": [
            {
                "id": m.id,
                "sender_name": m.sender_name,
                "sender_role": getattr(m, 'sender_role', 'customer') or 'customer',
                "channel": 'lounge',
                "table_id": m.table_id,
                "message": m.message,
                "is_ai": m.is_ai,
                "created_at": m.created_at.isoformat()
            }
            for m in reversed(lounge_msgs[:15])
        ],
        "barista_messages": [
            {
                "id": m.id,
                "sender_name": m.sender_name,
                "sender_role": getattr(m, 'sender_role', 'customer') or 'customer',
                "channel": 'barista',
                "table_id": m.table_id,
                "target_table_id": getattr(m, 'target_table_id', None),
                "message": m.message,
                "suggested_reply": getattr(m, 'suggested_reply', None),
                "created_at": m.created_at.isoformat()
            }
            for m in reversed(barista_msgs[:20])
        ],
        "suggested_barista_reply": latest_suggested,
        "auto_sim": app_config["auto_sim"],
        "avg_prep_time_sec": avg_prep,
        "station_loads": station_loads,
        "room_vibe": room_vibe,
        "active_orders_count": len(active_brewing),
        "server_time": now.isoformat()
    }


# ==========================================
# Real-Time SSE Stream Endpoint (/api/stream)
# ==========================================
@app.get("/api/stream")
async def sse_floor_stream(request: Request, auto_sim: Optional[bool] = None):
    """
    Streams JSON floor snapshots every 1s via Server-Sent Events.
    Includes lounge_messages, barista_messages, suggested_barista_reply, and order queues.
    """
    async def event_generator():
        while True:
            if await request.is_disconnected():
                logger.info("SSE client disconnected.")
                break

            try:
                db = SessionLocal()
                try:
                    effective_auto_sim = app_config["auto_sim"] if auto_sim is None else auto_sim
                    payload = build_floor_snapshot(db, effective_auto_sim)
                finally:
                    db.close()
                yield f"data: {json.dumps(payload)}\n\n"

            except Exception as e:
                logger.error(f"SSE loop error: {e}")

            await asyncio.sleep(1.0)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"
        }
    )


# ==========================================
# Core Floor State & Order Endpoints
# ==========================================
@app.get("/api/floor-state")
def get_floor_state(auto_sim: Optional[bool] = None, db: Session = Depends(get_db)):
    """Fallback snapshot endpoint for floor state."""
    effective_auto_sim = app_config["auto_sim"] if auto_sim is None else auto_sim
    return build_floor_snapshot(db, effective_auto_sim)


@app.post("/api/enter")
def enter_cafe(req: EnterRequest, db: Session = Depends(get_db)):
    """Picks unoccupied table (or honors preferred empty table), recommends item, and generates Mocha greeting."""
    all_avatars = db.query(FloorAvatar).all()
    occupied_tables = [a.table_id for a in all_avatars]
    available_tables = [t for t in range(1, 7) if t not in occupied_tables]
    if not available_tables:
        available_tables = [1, 4, 6]

    preferred_table = req.table_id if (req.table_id in available_tables) else None

    rec = None
    if gemini_client:
        try:
            from google.genai import types
            table_hint = (
                f"Guest specifically selected Table {preferred_table}. Assign Table {preferred_table}."
                if preferred_table else f"Choose table strictly from {available_tables}."
            )
            prompt = (
                f"You are Mocha the Café Cat (🐱) at BeanBuddy Café.\n"
                f"Guest: {req.name}, Avatar: {req.avatar_emoji}, Mood: '{req.mood}'.\n"
                f"Occupied: {occupied_tables}. Available: {available_tables}.\n"
                f"{table_hint} Recommend drink/snack. Write cute greeting under 22 words with cat emoji."
            )
            resp = gemini_client.models.generate_content(
                model="gemini-2.5-flash",
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=EnterAIResponse,
                    temperature=0.7
                )
            )
            parsed = json.loads(resp.text)
            assigned_table = preferred_table or int(parsed.get("assigned_table_id", available_tables[0]))
            if assigned_table not in available_tables:
                assigned_table = available_tables[0]
            rec = {
                "assigned_table_id": assigned_table,
                "recommended_item": parsed.get("recommended_item", "Honey Lavender Latte"),
                "greeting": parsed.get("greeting", f"Purr! Welcome {req.name}! Table {assigned_table} is ready for you! 🐾")
            }
        except Exception as e:
            logger.warning(f"Gemini enter_cafe error: {e}")

    if not rec:
        chosen_table = preferred_table or available_tables[0]
        rec = {
            "assigned_table_id": chosen_table,
            "recommended_item": "Honey Lavender Latte",
            "greeting": f"Purr! Welcome {req.name}! Table {chosen_table} is cozy and sunny! 🐾☕"
        }

    # Determine activity icon from mood
    mood_lower = req.mood.lower()
    if any(k in mood_lower for k in ["code", "dev", "tech", "laptop", "hack", "system"]):
        act_icon = "💻"
    elif any(k in mood_lower for k in ["read", "book", "sketch", "art", "draw"]):
        act_icon = "📖"
    elif any(k in mood_lower for k in ["pitch", "startup", "collab", "team", "meet"]):
        act_icon = "🤝"
    else:
        act_icon = "☕"

    new_avatar = FloorAvatar(
        name=req.name,
        avatar_emoji=req.avatar_emoji,
        mood=req.mood,
        table_id=rec["assigned_table_id"],
        activity_icon=act_icon,
        chat_status="Open to chat & coffee vibes",
        speech_bubble=rec["greeting"],
        created_at=datetime.now(timezone.utc)
    )
    db.add(new_avatar)
    db.commit()
    db.refresh(new_avatar)

    return {
        "avatar": {
            "id": new_avatar.id,
            "name": new_avatar.name,
            "avatar_emoji": new_avatar.avatar_emoji,
            "mood": new_avatar.mood,
            "table_id": new_avatar.table_id,
            "activity_icon": new_avatar.activity_icon,
            "chat_status": new_avatar.chat_status,
            "speech_bubble": new_avatar.speech_bubble,
            "created_at": new_avatar.created_at.isoformat()
        },
        "greeting": rec["greeting"],
        "recommended_item": rec["recommended_item"]
    }


@app.post("/api/order")
def place_order(req: OrderRequest, db: Session = Depends(get_db)):
    """Places order in QUEUED state with Gemini barista note and station mapping."""
    avatar = db.query(FloorAvatar).filter(FloorAvatar.id == req.avatar_id).first()
    if not avatar:
        raise HTTPException(status_code=404, detail="Avatar not found")

    menu_item = db.query(MenuItem).filter(MenuItem.name == req.item_name).first()
    station = menu_item.station if menu_item else "espresso"
    prep_time = menu_item.base_prep_sec if menu_item else 45

    barista_note = None
    if gemini_client:
        try:
            from google.genai import types
            prompt = (
                f"You are the master barista at BeanBuddy Café.\n"
                f"Customer {avatar.name} ({avatar.avatar_emoji}) at Table {avatar.table_id} ordered: '{req.item_name}'.\n"
                f"Write a witty, warm craft-coffee barista note about brewing this item. Strictly UNDER 20 WORDS with coffee/food emoji."
            )
            resp = gemini_client.models.generate_content(
                model="gemini-2.5-flash",
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=BaristaAINote,
                    temperature=0.7
                )
            )
            barista_note = json.loads(resp.text).get("barista_note")
        except Exception as e:
            logger.warning(f"Gemini barista note error: {e}")

    if not barista_note:
        barista_note = f"Handcrafting {avatar.name}'s {req.item_name} with artisanal care! ☕✨"

    order = LiveOrder(
        avatar_id=avatar.id,
        customer_name=avatar.name,
        table_id=avatar.table_id,
        item_name=req.item_name,
        status="QUEUED",
        station=station,
        prep_time_sec=prep_time,
        barista_note=barista_note,
        created_at=datetime.now(timezone.utc)
    )
    db.add(order)
    avatar.speech_bubble = f"Ordered {req.item_name}! 😋✨"
    db.commit()
    db.refresh(order)

    return {
        "id": order.id,
        "avatar_id": order.avatar_id,
        "customer_name": order.customer_name,
        "table_id": order.table_id,
        "item_name": order.item_name,
        "status": order.status,
        "station": order.station,
        "barista_note": order.barista_note,
        "created_at": order.created_at.isoformat()
    }


@app.post("/api/orders/{order_id}/advance")
def advance_order(order_id: int, db: Session = Depends(get_db)):
    """Sequential Barista Ops progression: QUEUED → BREWING → DELIVERING → AT_TABLE."""
    order = db.query(LiveOrder).filter(LiveOrder.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    transitions = {
        "QUEUED": "BREWING",
        "BREWING": "DELIVERING",
        "DELIVERING": "AT_TABLE",
        "AT_TABLE": "AT_TABLE"
    }
    old_status = order.status
    new_status = transitions.get(old_status, "AT_TABLE")
    order.status = new_status

    if new_status == "AT_TABLE":
        avatar = db.query(FloorAvatar).filter(FloorAvatar.id == order.avatar_id).first()
        if avatar:
            avatar.speech_bubble = f"Loving my fresh {order.item_name}! ☕✨"

    db.commit()
    return {"order_id": order.id, "from_status": old_status, "to_status": new_status}


@app.post("/api/orders/{order_id}/status")
def update_order_status(order_id: int, req: OrderStatusUpdateRequest, db: Session = Depends(get_db)):
    """
    Allows Barista Admin to set any status (QUEUED, BREWING, DELIVERING, AT_TABLE, CANCELLED)
    and attach a live barista update note that immediately triggers Mocha's delivery animation.
    """
    order = db.query(LiveOrder).filter(LiveOrder.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    valid_statuses = ["QUEUED", "BREWING", "DELIVERING", "AT_TABLE", "CANCELLED"]
    target_status = req.status.upper()
    if target_status not in valid_statuses:
        raise HTTPException(status_code=400, detail=f"Invalid status '{target_status}'. Must be one of: {valid_statuses}")

    old_status = order.status
    order.status = target_status

    if req.barista_note:
        order.barista_note = req.barista_note

    avatar = db.query(FloorAvatar).filter(FloorAvatar.id == order.avatar_id).first()

    if target_status == "BREWING":
        if not req.barista_note:
            order.barista_note = f"Barista pulling artisanal shots for {order.item_name}! ☕⚡"
        if avatar:
            avatar.speech_bubble = f"Brewing my {order.item_name}! ☕"

    elif target_status == "DELIVERING":
        if not req.barista_note:
            order.barista_note = f"Mocha trotting to Table {order.table_id} with {order.item_name}! 🐾"
        if avatar:
            avatar.speech_bubble = f"Mocha is bringing my {order.item_name}! 🐱☕"

    elif target_status == "AT_TABLE":
        if not req.barista_note:
            order.barista_note = f"Served fresh at Table {order.table_id}! Enjoy! ✨"
        if avatar:
            avatar.speech_bubble = f"Mmm, enjoying my fresh {order.item_name}! 😋✨"

    elif target_status == "CANCELLED":
        if not req.barista_note:
            order.barista_note = "Order cancelled by Barista."
        if avatar:
            avatar.speech_bubble = "Order cancelled."

    db.commit()
    db.refresh(order)

    return {
        "id": order.id,
        "avatar_id": order.avatar_id,
        "customer_name": order.customer_name,
        "table_id": order.table_id,
        "item_name": order.item_name,
        "from_status": old_status,
        "status": order.status,
        "barista_note": order.barista_note,
        "created_at": order.created_at.isoformat()
    }


# ==========================================
# Chat & Real-Time Messaging (Lounge & Barista)
# ==========================================
@app.post("/api/chat")
def post_chat_message(req: ChatRequest, db: Session = Depends(get_db)):
    """
    Handles both 'lounge' and 'barista' channels.
    When channel == 'barista' and sender_role == 'customer', generates a concise
    Gemini suggested_barista_reply grounded in that table's active LiveOrder status.
    """
    channel = req.channel or "lounge"
    sender_role = req.sender_role or ("barista" if "barista" in req.sender_name.lower() else "customer")
    suggested_reply = None

    # If customer is messaging the barista desk: generate grounded suggested reply for admin
    if channel == "barista" and sender_role == "customer":
        active_order = db.query(LiveOrder).filter(LiveOrder.table_id == req.table_id).order_by(LiveOrder.id.desc()).first()
        order_summary = "No active order on record"
        if active_order:
            order_summary = f"Item: '{active_order.item_name}', Status: {active_order.status}, Prep time: {active_order.prep_time_sec}s, Station: {active_order.station}, Barista note: '{active_order.barista_note or 'Crafting'}'"

        if gemini_client:
            try:
                prompt = (
                    f"You are the master craft barista at BeanBuddy Café.\n"
                    f"Customer {req.sender_name} at Table {req.table_id} sent this message to the Barista Desk: '{req.message}'.\n"
                    f"Their Table Order Status: {order_summary}.\n"
                    f"Write a warm, concise suggested reply for the barista to send back to {req.sender_name}.\n"
                    f"Strictly UNDER 20 WORDS, friendly, and directly grounded in their current order status or request."
                )
                resp = gemini_client.models.generate_content(
                    model="gemini-2.5-flash",
                    contents=prompt
                )
                suggested_reply = resp.text.strip().replace('"', '')[:180]
            except Exception as e:
                logger.warning(f"Gemini barista suggested reply error: {e}")

        if not suggested_reply:
            if active_order:
                if active_order.status == "QUEUED":
                    suggested_reply = f"Hey {req.sender_name}! Your {active_order.item_name} is queued and we're starting it shortly! ☕"
                elif active_order.status == "BREWING":
                    suggested_reply = f"Brewing your {active_order.item_name} right now, {req.sender_name}! Microfoam pouring soon! ☕✨"
                elif active_order.status == "DELIVERING":
                    suggested_reply = f"Mocha is already trotting over with your {active_order.item_name}! 🐾☕"
                elif active_order.status == "AT_TABLE":
                    suggested_reply = f"Your {active_order.item_name} is served! Let me know if you need anything else! 😋"
                else:
                    suggested_reply = f"Hey {req.sender_name}! On it—crafting your order at Station 1! ☕"
            else:
                suggested_reply = f"Hey {req.sender_name}! Station 1 is open—what can I brew for Table {req.table_id} today? ☕"

    user_msg = CafeMessage(
        sender_name=req.sender_name,
        sender_role=sender_role,
        channel=channel,
        table_id=req.table_id,
        target_table_id=req.target_table_id,
        message=req.message,
        is_ai=False,
        suggested_reply=suggested_reply,
        created_at=datetime.now(timezone.utc)
    )
    db.add(user_msg)
    db.commit()
    db.refresh(user_msg)

    # If lounge message, also generate Mocha reply
    cat_msg_payload = None
    if channel == "lounge":
        ai_reply = None
        if gemini_client:
            try:
                prompt = (
                    f"You are Mocha the Café Cat (🐱) at BeanBuddy Café.\n"
                    f"Customer {req.sender_name} at Table {req.table_id} said: '{req.message}'.\n"
                    f"Write a witty, cute, warm reply under 20 words with cat/coffee emojis (meow!)."
                )
                resp = gemini_client.models.generate_content(
                    model="gemini-2.5-flash",
                    contents=prompt
                )
                ai_reply = resp.text.strip().replace('"', '')[:180]
            except Exception as e:
                logger.warning(f"Gemini chat error: {e}")

        if not ai_reply:
            ai_reply = f"Meow! Table {req.table_id} has the coolest vibes today! 🐾✨"

        cat_msg = CafeMessage(
            sender_name="Mocha (🐱)",
            sender_role="ai",
            channel="lounge",
            table_id=req.table_id,
            message=ai_reply,
            is_ai=True,
            created_at=datetime.now(timezone.utc)
        )
        db.add(cat_msg)
        db.commit()
        db.refresh(cat_msg)
        cat_msg_payload = {
            "id": cat_msg.id,
            "sender_name": cat_msg.sender_name,
            "table_id": cat_msg.table_id,
            "message": cat_msg.message,
            "created_at": cat_msg.created_at.isoformat()
        }

    return {
        "user_message": {
            "id": user_msg.id,
            "sender_name": user_msg.sender_name,
            "sender_role": user_msg.sender_role,
            "channel": user_msg.channel,
            "table_id": user_msg.table_id,
            "target_table_id": user_msg.target_table_id,
            "message": user_msg.message,
            "suggested_reply": user_msg.suggested_reply,
            "created_at": user_msg.created_at.isoformat()
        },
        "suggested_barista_reply": suggested_reply,
        "mocha_response": cat_msg_payload
    }


# ==========================================
# Tailored Gemini Icebreaker Generator
# ==========================================
@app.post("/api/icebreaker")
def generate_icebreaker(req: IcebreakerRequest, db: Session = Depends(get_db)):
    """
    Generates a personalized, witty conversation starter based on both patrons' moods.
    """
    target = db.query(FloorAvatar).filter(FloorAvatar.id == req.target_avatar_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="Target avatar not found")

    from_name = req.from_name or "Guest"
    from_mood = req.from_mood or "Enjoying artisanal coffee"
    if req.from_avatar_id:
        source_av = db.query(FloorAvatar).filter(FloorAvatar.id == req.from_avatar_id).first()
        if source_av:
            from_name = source_av.name
            from_mood = source_av.mood

    icebreaker_text = None
    if gemini_client:
        try:
            prompt = (
                f"You are a friendly café icebreaker generator at BeanBuddy Café.\n"
                f"User: {from_name}, Mood/Interest: '{from_mood}'.\n"
                f"Target patron: {target.name} ({target.avatar_emoji}) seated at Table {target.table_id}.\n"
                f"Target's activity/mood: '{target.mood}'.\n"
                f"Target's status: '{target.chat_status or target.speech_bubble}'.\n\n"
                f"Write a warm, clever, tailored icebreaker conversation starter for {from_name} to say to {target.name}.\n"
                f"Keep it strictly UNDER 22 WORDS, natural, charming, and relevant to their shared interests or café setting."
            )
            resp = gemini_client.models.generate_content(
                model="gemini-2.5-flash",
                contents=prompt
            )
            icebreaker_text = resp.text.strip().replace('"', '')[:160]
        except Exception as e:
            logger.warning(f"Gemini icebreaker error: {e}")

    if not icebreaker_text:
        target_mood_lower = (target.mood or "").lower()
        if "system" in target_mood_lower or "laptop" in target_mood_lower or "tech" in target_mood_lower:
            icebreaker_text = f"Hey {target.name}! Saw you're deep in system design notes at Table {target.table_id}—what architecture patterns are you exploring?"
        elif "matcha" in target_mood_lower or "sketch" in target_mood_lower or "reading" in target_mood_lower:
            icebreaker_text = f"Hi {target.name}! That corner table has wonderful quiet light. How's the sketching and matcha session going?"
        elif "pitch" in target_mood_lower or "startup" in target_mood_lower:
            icebreaker_text = f"Hey {target.name}! Love the startup energy over at Table {target.table_id}—what problem are you guys solving?"
        else:
            icebreaker_text = f"Hey {target.name}! Loving the vibe at Table {target.table_id}. How's that drink treating you today?"

    return {
        "icebreaker": icebreaker_text,
        "from_name": from_name,
        "target_name": target.name,
        "target_table": target.table_id
    }


# ==========================================
# Diagnostics & Health Endpoint
# ==========================================
@app.get("/api/health")
def get_health(db: Session = Depends(get_db)):
    """Returns database connection status, query latency, and table row counts."""
    start = time.perf_counter()
    db.execute(text("SELECT 1"))
    db_latency_ms = round((time.perf_counter() - start) * 1000, 2)

    return {
        "status": "healthy",
        "database": {
            "type": "sqlite" if is_sqlite else "postgresql",
            "connected": True,
            "latency_ms": db_latency_ms
        },
        "table_counts": {
            "avatars": db.query(FloorAvatar).count(),
            "orders": db.query(LiveOrder).count(),
            "menu_items": db.query(MenuItem).count(),
            "messages": db.query(CafeMessage).count()
        },
        "gemini": {
            "status": "active" if gemini_client else "fallback_mode",
            "model": "gemini-2.5-flash"
        },
        "auto_sim": app_config["auto_sim"],
        "server_time": datetime.now(timezone.utc).isoformat()
    }


@app.post("/api/reset")
def reset_floor(db: Session = Depends(get_db)):
    """Clears non-seed avatars/orders/messages and reseeds the 4 realistic patrons."""
    db.query(LiveOrder).delete()
    db.query(FloorAvatar).delete()
    db.query(CafeMessage).delete()
    db.commit()

    seed_database(db)
    return {"status": "ok", "message": "Café floor reset to baseline with Rohan, Ananya, Kabir & Sneha."}
