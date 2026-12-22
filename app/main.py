import re
import secrets
from contextlib import asynccontextmanager

from aiogram.types import Update
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.bot import create_bot, dp
from app.config import settings
from app.db import Base, engine, get_db
from app.models import Booking, Service, Shop

bot = None


def telegram_webhook_secret() -> str:
    # Telegram accepts only letters, digits, underscores and hyphens in this header.
    value = re.sub(r"[^A-Za-z0-9_-]", "", settings.webhook_secret)[:64]
    if len(value) < 32:
        raise RuntimeError("WEBHOOK_SECRET must contain at least 32 valid characters")
    return value


@asynccontextmanager
async def lifespan(app: FastAPI):
    global bot
    Base.metadata.create_all(bind=engine)
    if settings.bot_token:
        external_url = settings.render_external_url.rstrip("/")
        if not external_url.startswith("https://"):
            raise RuntimeError(
                "RENDER_EXTERNAL_URL must be an HTTPS URL before enabling the Telegram bot"
            )
        webhook_secret = telegram_webhook_secret()
        bot = create_bot()
        await bot.set_webhook(
            url=f"{external_url}/telegram/webhook",
            secret_token=webhook_secret,
            drop_pending_updates=False,
        )
    yield
    if bot:
        await bot.delete_webhook()
        await bot.session.close()
        bot = None


app = FastAPI(
    title="STO.Flow booking API",
    version="0.3.0",
    description="API платформы записи в автосервисы",
    lifespan=lifespan,
)


class ShopIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)


class ServiceIn(BaseModel):
    shop_id: int
    name: str = Field(min_length=2, max_length=160)
    duration_minutes: int = Field(default=60, ge=15, le=600)
    price_text: str = Field(default="Уточняется", max_length=80)


def require_admin(x_admin_api_key: str = Header(default="")):
    if (
        not settings.admin_api_key
        or settings.admin_api_key == "CHANGE_ME"
        or not secrets.compare_digest(x_admin_api_key, settings.admin_api_key)
    ):
        raise HTTPException(status_code=401, detail="Invalid or unset admin API key")


@app.get("/")
def root():
    return {"product": "STO.Flow booking", "status": "running", "bot_enabled": bool(settings.bot_token), "docs": "/docs"}


@app.get("/health")
def health():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Database unavailable") from exc
    return {"status": "ok"}


@app.post("/telegram/webhook")
async def telegram_webhook(
    request: Request,
    x_telegram_bot_api_secret_token: str = Header(default=""),
):
    if not settings.webhook_secret or not secrets.compare_digest(
        x_telegram_bot_api_secret_token, telegram_webhook_secret()
    ):
        raise HTTPException(status_code=403, detail="Invalid webhook secret")
    if bot is None:
        raise HTTPException(status_code=503, detail="Bot is not initialized")
    update = Update.model_validate(await request.json(), context={"bot": bot})
    await dp.feed_update(bot, update)
    return {"ok": True}


@app.post("/admin/shops", dependencies=[Depends(require_admin)])
def create_shop(data: ShopIn, db: Session = Depends(get_db)):
    shop = Shop(name=data.name)
    db.add(shop)
    db.commit()
    db.refresh(shop)
    return {"id": shop.id, "name": shop.name}


@app.get("/admin/shops", dependencies=[Depends(require_admin)])
def list_shops(db: Session = Depends(get_db)):
    return [
        {"id": s.id, "name": s.name, "is_active": s.is_active}
        for s in db.query(Shop).order_by(Shop.id).all()
    ]


@app.post("/admin/services", dependencies=[Depends(require_admin)])
def create_service(data: ServiceIn, db: Session = Depends(get_db)):
    shop = db.get(Shop, data.shop_id)
    if not shop:
        raise HTTPException(404, "Shop not found")
    service = Service(
        shop_id=data.shop_id,
        name=data.name,
        duration_minutes=data.duration_minutes,
        price_text=data.price_text,
    )
    db.add(service)
    db.commit()
    db.refresh(service)
    return {"id": service.id, "shop_id": service.shop_id, "name": service.name}


@app.get("/admin/services", dependencies=[Depends(require_admin)])
def list_services(shop_id: int | None = None, db: Session = Depends(get_db)):
    query = db.query(Service)
    if shop_id is not None:
        query = query.filter(Service.shop_id == shop_id)
    return [
        {
            "id": s.id,
            "shop_id": s.shop_id,
            "name": s.name,
            "duration_minutes": s.duration_minutes,
            "price_text": s.price_text,
            "is_active": s.is_active,
        }
        for s in query.order_by(Service.shop_id, Service.id).all()
    ]


@app.get("/admin/bookings", dependencies=[Depends(require_admin)])
def list_bookings(db: Session = Depends(get_db)):
    return [
        {
            "id": b.id,
            "shop_id": b.shop_id,
            "service_id": b.service_id,
            "customer_id": b.customer_id,
            "starts_at": b.starts_at.isoformat(),
            "status": b.status,
        }
        for b in db.query(Booking)
        .order_by(Booking.starts_at.desc())
        .limit(200)
        .all()
    ]


@app.patch("/admin/bookings/{booking_id}", dependencies=[Depends(require_admin)])
def update_booking(booking_id: int, status: str, db: Session = Depends(get_db)):
    if status not in {"confirmed", "cancelled", "completed"}:
        raise HTTPException(400, "Status must be confirmed, cancelled or completed")
    booking = db.get(Booking, booking_id)
    if not booking:
        raise HTTPException(404, "Booking not found")
    booking.status = status
    db.commit()
    return {"id": booking.id, "status": booking.status}
