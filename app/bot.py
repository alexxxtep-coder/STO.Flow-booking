import asyncio
import logging
from datetime import datetime, timedelta, timezone
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.types import Message, ReplyKeyboardMarkup, KeyboardButton
from sqlalchemy.orm import Session
from app.config import settings
from app.db import Base, engine, SessionLocal
from app.models import Booking, Customer, Service, Shop

logging.basicConfig(level=logging.INFO)
dp = Dispatcher()
user_state: dict[int, dict] = {}

def menu():
    return ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text="Записаться")], [KeyboardButton(text="Мои записи")]], resize_keyboard=True)

@dp.message(CommandStart())
async def start(message: Message):
    with SessionLocal() as db:
        shop = db.query(Shop).filter(Shop.is_active == True).first()
        if not shop:
            shop = Shop(name=settings.default_shop_name); db.add(shop); db.commit()
    await message.answer(
        "Здравствуйте! Это STO.Flow booking — онлайн-запись в автосервис.\n"
        "Нажмите «Записаться», чтобы выбрать услугу.",
        reply_markup=menu()
    )

@dp.message(F.text == "Записаться")
async def booking_start(message: Message):
    with SessionLocal() as db:
        shop = db.query(Shop).filter(Shop.is_active == True).first()
        if not shop:
            await message.answer("Автосервис пока не настроен. Попробуйте позже."); return
        services = db.query(Service).filter(Service.shop_id == shop.id, Service.is_active == True).all()
        if not services:
            await message.answer("Пока нет доступных услуг. Администратор должен добавить услуги в панели API."); return
        user_state[message.from_user.id] = {"shop_id": shop.id, "step": "service"}
        lines = ["Выберите услугу, отправив её номер:"]
        for service in services:
            lines.append(f"{service.id}. {service.name} — {service.price_text} ({service.duration_minutes} мин.)")
        await message.answer("\n".join(lines))

@dp.message(F.text == "Мои записи")
async def my_bookings(message: Message):
    with SessionLocal() as db:
        customer = db.query(Customer).filter_by(telegram_id=message.from_user.id).first()
        if not customer:
            await message.answer("У вас пока нет записей."); return
        rows = db.query(Booking).filter_by(customer_id=customer.id).order_by(Booking.starts_at.desc()).limit(10).all()
        if not rows:
            await message.answer("У вас пока нет записей."); return
        await message.answer("\n".join([f"Запись #{b.id}: {b.starts_at.strftime('%d.%m.%Y %H:%M')} — {b.status}" for b in rows]))

@dp.message()
async def booking_steps(message: Message):
    state = user_state.get(message.from_user.id)
    if not state:
        await message.answer("Чтобы начать, нажмите «Записаться».", reply_markup=menu()); return
    if state["step"] == "service":
        if not (message.text or "").isdigit():
            await message.answer("Отправьте номер услуги цифрами."); return
        with SessionLocal() as db:
            service = db.get(Service, int(message.text))
            if not service or service.shop_id != state["shop_id"] or not service.is_active:
                await message.answer("Не нашёл такую услугу. Отправьте номер из списка."); return
            state["service_id"] = service.id
            state["step"] = "date"
            await message.answer("Введите дату и время в формате ДД.ММ.ГГГГ ЧЧ:ММ. Например: 25.12.2026 10:30")
    elif state["step"] == "date":
        try:
            starts_at = datetime.strptime(message.text, "%d.%m.%Y %H:%M").replace(tzinfo=timezone.utc)
            if starts_at <= datetime.now(timezone.utc):
                raise ValueError()
        except (ValueError, TypeError):
            await message.answer("Проверьте дату. Нужен будущий момент в формате ДД.ММ.ГГГГ ЧЧ:ММ."); return
        state["starts_at"] = starts_at
        state["step"] = "name"
        await message.answer("Как вас зовут?")
    elif state["step"] == "name":
        full_name = (message.text or "").strip()[:160]
        if len(full_name) < 2:
            await message.answer("Пожалуйста, введите имя."); return
        with SessionLocal() as db:
            customer = db.query(Customer).filter_by(telegram_id=message.from_user.id).first()
            if not customer:
                customer = Customer(telegram_id=message.from_user.id, full_name=full_name, username=message.from_user.username)
                db.add(customer)
            else:
                customer.full_name = full_name
                customer.username = message.from_user.username
            db.flush()
            service = db.get(Service, state["service_id"])
            booking = Booking(shop_id=state["shop_id"], service_id=service.id, customer_id=customer.id, starts_at=state["starts_at"])
            db.add(booking); db.commit(); db.refresh(booking)
            await message.answer(f"Готово! Ваша заявка №{booking.id} создана. Администратор свяжется с вами для подтверждения.", reply_markup=menu())
        user_state.pop(message.from_user.id, None)

async def main():
    if not settings.bot_token or settings.bot_token == "PASTE_TELEGRAM_BOT_TOKEN_HERE":
        raise RuntimeError("Укажите BOT_TOKEN в .env")
    Base.metadata.create_all(bind=engine)
    bot = Bot(settings.bot_token)
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
