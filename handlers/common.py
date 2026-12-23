from aiogram import F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message, WebAppInfo

from config import SHOP_NAME, WEBAPP_URL
from database import (
    create_withdrawal,
    get_or_create_user,
    get_user,
    leaderboard,
    set_avatar,
)
from keyboards import main_menu

router = Router()


def start_keyboard() -> InlineKeyboardMarkup:
    rows = main_menu().inline_keyboard.copy()
    if WEBAPP_URL.startswith("https://"):
        rows.insert(
            0,
            [
                InlineKeyboardButton(
                    text="🚀 Открыть Juserr",
                    web_app=WebAppInfo(url=WEBAPP_URL),
                )
            ],
        )
    return InlineKeyboardMarkup(inline_keyboard=rows)


@router.message(CommandStart())
async def start(message: Message, command: CommandObject) -> None:
    referrer_id = None
    if command.args and command.args.startswith("ref"):
        try:
            referrer_id = int(command.args.removeprefix("ref"))
        except ValueError:
            referrer_id = None

    user = get_or_create_user(
        message.from_user.id,
        message.from_user.username,
        message.from_user.full_name,
        referrer_id,
    )
    try:
        photos = await message.bot.get_user_profile_photos(message.from_user.id, limit=1)
        if photos.photos:
            set_avatar(message.from_user.id, photos.photos[0][-1].file_id)
    except Exception:
        pass

    await message.answer(
        f"🔥 <b>{SHOP_NAME}</b>\n\n"
        f"Баланс: <b>{user['coins']:,}</b> коинов\n"
        f"Энергия: <b>{user['energy']:,}</b>\n"
        f"Реферальная ссылка: <code>https://t.me/{(await message.bot.me()).username}?start=ref{message.from_user.id}</code>",
        reply_markup=start_keyboard() if message.chat.type == "private" else main_menu(),
    )


@router.callback_query(F.data == "profile")
async def profile(callback: CallbackQuery) -> None:
    user = get_user(callback.from_user.id)
    if not user:
        await callback.answer("Пользователь не найден", show_alert=True)
        return

    text = (
        f"👤 <b>Профиль</b>\n"
        f"ID: <code>{user['user_id']}</code>\n"
        f"Ник: @{user['username'] or 'не указан'}\n"
        f"Коины: <b>{user['coins']:,}</b>\n"
        f"⚡ Энергия: {user['energy']:,}\n"
        f"Уровень энергии: {user['energy_level']}/10\n"
        f"Уровень тапов: {user['tap_level']}/5\n"
        f"Рефералы: {user['refs']}\n\n"
        f"Тапов сегодня: {user['today_taps']:,}\n"
        f"Тапов за месяц: {user['month_taps']:,}\n"
        f"Всего тапов: {user['total_taps']:,}"
    )
    await callback.message.edit_text(text, reply_markup=main_menu())
    await callback.answer()


@router.callback_query(F.data == "rating:coins")
async def rating_coins(callback: CallbackQuery) -> None:
    rows = leaderboard("coins")
    lines = [
        f"{index}. @{row['username'] or 'игрок'} — {row['coins']:,} коинов"
        for index, row in enumerate(rows, 1)
    ]
    await callback.message.edit_text(
        "🏆 <b>Рейтинг по коинов</b>\n\n" + ("\n".join(lines) or "Пока нет игроков"),
        reply_markup=main_menu(),
    )
    await callback.answer()


@router.callback_query(F.data == "withdraw")
async def withdraw_menu(callback: CallbackQuery) -> None:
    user = get_user(callback.from_user.id)
    await callback.message.edit_text(
        f"💸 <b>Вывод гривны</b>\n"
        f"Курс: 1000 коинов = 1 ₴\n"
        f"Минимум: 100 000 коинов\n"
        f"Ваш баланс: {user['coins']:,}\n\n"
        "Для заявки отправьте: <code>/withdraw 100000</code>",
        reply_markup=main_menu(),
    )
    await callback.answer()


@router.message(Command("withdraw"))
async def withdraw(message: Message) -> None:
    try:
        coins = int(message.text.split(maxsplit=1)[1].replace("_", "").replace(" ", ""))
    except (IndexError, ValueError):
        await message.answer("Формат: /withdraw 100000")
        return
    success, text, withdrawal_id = create_withdrawal(message.from_user.id, coins)
    await message.answer(f"{text}\nНомер заявки: #{withdrawal_id}" if success else text)


@router.callback_query(F.data == "chat:open")
async def chat_open(callback: CallbackQuery) -> None:
    await callback.message.edit_text(
        "💬 <b>Общий чат</b>\n"
        "Отправьте сообщение обычным текстом. Администратор увидит ID отправителя.",
        reply_markup=main_menu(),
    )
    await callback.answer()


@router.message(F.text & ~F.text.startswith("/"))
async def anonymous_chat(message: Message) -> None:
    with __import__("database").connect() as db:
        db.execute(
            "INSERT INTO chat_messages (user_id, text, created_at) VALUES (?, ?, ?)",
            (
                message.from_user.id,
                message.text,
                __import__("datetime").datetime.now().isoformat(timespec="seconds"),
            ),
        )
    await message.answer("Сообщение отправлено в общий чат.")
