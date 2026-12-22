import logging
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.types import Message, ReplyKeyboardMarkup, KeyboardButton

from app.config import settings
from app.db import SessionLocal
from app.models import Booking, ConversationState, Customer, Service, Shop

logging.basicConfig(level=logging.INFO)
dp = Dispatcher()


def service_timezone():
    try:
        return ZoneInfo(settings.timezone)
    except ZoneInfoNotFoundError as exc:
        raise RuntimeError(f"Unknown TIMEZONE: {settings.timezone}") from exc


def load_state(telegram_id: int) -> dict | None:
    with SessionLocal() as db:
        row = db.get(ConversationState, telegram_id)
        return dict(row.state) if row else None


def save_state(telegram_id: int, state: dict) -> None:
    with SessionLocal() as db:
        row = db.get(ConversationState, telegram_id)
        if row:
            row.state = state
        else:
            db.add(ConversationState(telegram_id=telegram_id, state=state))
        db.commit()


def clear_state(telegram_id: int) -> None:
    with SessionLocal() as db:
        row = db.get(ConversationState, telegram_id)
        if row:
            db.delete(row)
            db.commit()


def create_bot() -> Bot:
    if not settings.bot_token:
        raise RuntimeError("BOT_TOKEN is not configured")
    return Bot(settings.bot_token)


def menu():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="Записаться")],
            [KeyboardButton(text="Мои записи")],
        ],
        resize_keyboard=True,
    )


@dp.message(CommandStart())
async def start(message: Message):
    clear_state(message.from_user.id)
    with SessionLocal() as db:
        shop = db.query(Shop).filter(Shop.is_active.is_(True)).first()
        if not shop:
            shop = Shop(name=settings.default_shop_name)
            db.add(shop)
            db.commit()
    await message.answer(
        "Здравствуйте! Это STO.Flow booking — онлайн-запись в автосервис.\n"
        "Нажмите «Записаться», чтобы выбрать услугу.",
        reply_markup=menu(),
    )


@dp.message(F.text == "Записаться")
async def booking_start(message: Message):
    with SessionLocal() as db:
        shop = db.query(Shop).filter(Shop.is_active.is_(True)).first()
        if not shop:
            await message.answer("Автосервис пока не настроен. Попробуйте позже.")
            return
        services = (
            db.query(Service)
            .filter(Service.shop_id == shop.id, Service.is_active.is_(True))
            .all()
        )
        if not services:
            await message.answer(
                "Пока нет доступных услуг. Администратор должен добавить услуги в панели API."
            )
            return
        save_state(message.from_user.id, {"shop_id": shop.id, "step": "service"})
        lines = ["Выберите услугу, отправив её номер:"]
        for service in services:
            lines.append(
                f"{service.id}. {service.name} — {service.price_text} "
                f"({service.duration_minutes} мин.)"
            )
        await message.answer("\n".join(lines))


@dp.message(F.text == "Мои записи")
async def my_bookings(message: Message):
    with SessionLocal() as db:
        customer = db.query(Customer).filter_by(telegram_id=message.from_user.id).first()
        if not customer:
            await message.answer("У вас пока нет записей.")
            return
        rows = (
            db.query(Booking)
            .filter_by(customer_id=customer.id)
            .order_by(Booking.starts_at.desc())
            .limit(10)
            .all()
        )
        if not rows:
            await message.answer("У вас пока нет записей.")
            return
        local_tz = service_timezone()
        lines = []
        for booking in rows:
            value = booking.starts_at
            if value.tzinfo is None:
                # SQLite drops timezone metadata; values were entered in the shop timezone.
                value = value.replace(tzinfo=local_tz)
            else:
                value = value.astimezone(local_tz)
            lines.append(
                f"Запись #{booking.id}: {value.strftime('%d.%m.%Y %H:%M')} — {booking.status}"
            )
        await message.answer("\n".join(lines))


@dp.message()
async def booking_steps(message: Message):
    if not message.from_user or not message.text:
        return
    state = load_state(message.from_user.id)
    if not state:
        await message.answer("Чтобы начать, нажмите «Записаться».", reply_markup=menu())
        return

    if state["step"] == "service":
        if not message.text.isdigit():
            await message.answer("Отправьте номер услуги цифрами.")
            return
        with SessionLocal() as db:
            service = db.get(Service, int(message.text))
            if (
                not service
                or service.shop_id != state["shop_id"]
                or not service.is_active
            ):
                await message.answer("Не нашёл такую услугу. Отправьте номер из списка.")
                return
            state["service_id"] = service.id
            state["step"] = "date"
            save_state(message.from_user.id, state)
        await message.answer(
            f"Введите дату и время по часовому поясу {settings.timezone} "
            "в формате ДД.ММ.ГГГГ ЧЧ:ММ. Например: 25.12.2026 10:30"
        )

    elif state["step"] == "date":
        try:
            starts_at = datetime.strptime(
                message.text, "%d.%m.%Y %H:%M"
            ).replace(tzinfo=service_timezone())
            if starts_at <= datetime.now(service_timezone()):
                raise ValueError
        except ValueError:
            await message.answer(
                "Проверьте дату. Нужен будущий момент в формате ДД.ММ.ГГГГ ЧЧ:ММ."
            )
            return
        state["starts_at"] = starts_at.isoformat()
        state["step"] = "name"
        save_state(message.from_user.id, state)
        await message.answer("Как вас зовут?")

    elif state["step"] == "name":
        full_name = message.text.strip()[:160]
        if len(full_name) < 2:
            await message.answer("Пожалуйста, введите имя.")
            return
        with SessionLocal() as db:
            customer = db.query(Customer).filter_by(
                telegram_id=message.from_user.id
            ).first()
            if not customer:
                customer = Customer(
                    telegram_id=message.from_user.id,
                    full_name=full_name,
                    username=message.from_user.username,
                )
                db.add(customer)
            else:
                customer.full_name = full_name
                customer.username = message.from_user.username
            db.flush()
            service = db.get(Service, state["service_id"])
            if not service or not service.is_active:
                clear_state(message.from_user.id)
                await message.answer("Услуга больше недоступна. Начните запись заново.")
                return

            starts_at = datetime.fromisoformat(state["starts_at"])
            starts_at_utc = starts_at.astimezone(timezone.utc)
            new_end_utc = starts_at_utc + timedelta(minutes=service.duration_minutes)
            overlapping = False
            for existing in db.query(Booking).filter(
                Booking.shop_id == state["shop_id"],
                Booking.status != "cancelled",
            ).all():
                existing_service = db.get(Service, existing.service_id)
                if not existing_service:
                    continue
                existing_start = existing.starts_at
                if existing_start.tzinfo is None:
                    existing_start = existing_start.replace(tzinfo=service_timezone())
                existing_start_utc = existing_start.astimezone(timezone.utc)
                existing_end_utc = existing_start_utc + timedelta(
                    minutes=existing_service.duration_minutes
                )
                if starts_at_utc < existing_end_utc and existing_start_utc < new_end_utc:
                    overlapping = True
                    break

            if overlapping:
                state["step"] = "date"
                save_state(message.from_user.id, state)
                await message.answer(
                    "Это время уже занято. Пожалуйста, выберите другое время "
                    "в формате ДД.ММ.ГГГГ ЧЧ:ММ."
                )
                return

            booking = Booking(
                shop_id=state["shop_id"],
                service_id=service.id,
                customer_id=customer.id,
                starts_at=starts_at,
            )
            db.add(booking)
            db.commit()
            db.refresh(booking)
            booking_id = booking.id

        clear_state(message.from_user.id)
        await message.answer(
            f"Готово! Ваша заявка №{booking_id} создана. "
            "Администратор свяжется с вами для подтверждения.",
            reply_markup=menu(),
        )
