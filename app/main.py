from datetime import datetime
from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from app.config import settings
from app.db import Base, engine, get_db
from app.models import Booking, Customer, Service, Shop

app = FastAPI(title="STO.Flow booking API", version="0.1.0", description="API платформы записи в автосервисы")
Base.metadata.create_all(bind=engine)

class ShopIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)

class ServiceIn(BaseModel):
    shop_id: int
    name: str = Field(min_length=2, max_length=160)
    duration_minutes: int = Field(default=60, ge=15, le=600)
    price_text: str = "Уточняется"

def require_admin(x_admin_api_key: str = Header(default="")):
    if not settings.admin_api_key or settings.admin_api_key == "CHANGE_ME" or x_admin_api_key != settings.admin_api_key:
        raise HTTPException(status_code=401, detail="Invalid or unset admin API key")

@app.get("/")
def root():
    return {"product": "STO.Flow booking", "status": "running", "docs": "/docs"}

@app.get("/health")
def health():
    return {"status": "ok"}

@app.post("/admin/shops", dependencies=[Depends(require_admin)])
def create_shop(data: ShopIn, db: Session = Depends(get_db)):
    shop = Shop(name=data.name)
    db.add(shop); db.commit(); db.refresh(shop)
    return {"id": shop.id, "name": shop.name}

@app.get("/admin/shops", dependencies=[Depends(require_admin)])
def list_shops(db: Session = Depends(get_db)):
    return [{"id": s.id, "name": s.name, "is_active": s.is_active} for s in db.query(Shop).all()]

@app.post("/admin/services", dependencies=[Depends(require_admin)])
def create_service(data: ServiceIn, db: Session = Depends(get_db)):
    shop = db.get(Shop, data.shop_id)
    if not shop:
        raise HTTPException(404, "Shop not found")
    service = Service(shop_id=data.shop_id, name=data.name, duration_minutes=data.duration_minutes, price_text=data.price_text)
    db.add(service); db.commit(); db.refresh(service)
    return {"id": service.id, "shop_id": service.shop_id, "name": service.name}

@app.get("/admin/bookings", dependencies=[Depends(require_admin)])
def list_bookings(db: Session = Depends(get_db)):
    return [{"id": b.id, "shop_id": b.shop_id, "service_id": b.service_id, "customer_id": b.customer_id, "starts_at": b.starts_at.isoformat(), "status": b.status} for b in db.query(Booking).order_by(Booking.starts_at.desc()).limit(200).all()]

@app.patch("/admin/bookings/{booking_id}", dependencies=[Depends(require_admin)])
def update_booking(booking_id: int, status: str, db: Session = Depends(get_db)):
    if status not in {"confirmed", "cancelled", "completed"}:
        raise HTTPException(400, "Status must be confirmed, cancelled or completed")
    booking = db.get(Booking, booking_id)
    if not booking:
        raise HTTPException(404, "Booking not found")
    booking.status = status; db.commit()
    return {"id": booking.id, "status": booking.status}
