from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from config import ADMIN_IDS
from database import (
    add_shop,
    add_task,
    admin_stats,
    connect,
)
from keyboards import main_menu

router = Router()


def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS


@router.callback_query(F.data == "admin:open")
async def admin_open(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer("Доступ запрещён", show_alert=True)
        return
    stats = admin_stats()
    await callback.message.edit_text(
        "👑 <b>Кабинет администратора</b>\n\n"
        f"Пользователей: {stats['users']:,}\n"
        f"Всего коинов: {stats['coins']:,}\n"
        f"Всего тапов: {stats['taps']:,}\n"
        f"Магазинов: {stats['shops']}\n"
        f"Заданий: {stats['tasks']}\n"
        f"Заявок на вывод: {stats['pending']}",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="Добавить магазин", callback_data="admin:addshop")],
                [InlineKeyboardButton(text="Добавить задание", callback_data="admin:addtask")],
                [InlineKeyboardButton(text="Заявки на вывод", callback_data="admin:withdrawals")],
                [InlineKeyboardButton(text="Рассылка", callback_data="admin:broadcast")],
                [InlineKeyboardButton(text="◀️ Назад", callback_data="home")],
            ]
        ),
    )
    await callback.answer()


@router.message(Command("admin"))
async def admin_command(message: Message) -> None:
    if not is_admin(message.from_user.id):
        await message.answer("Доступ запрещён.")
        return
    stats = admin_stats()
    await message.answer(
        "👑 <b>Статистика</b>\n"
        f"Пользователей: {stats['users']:,}\n"
        f"Коины: {stats['coins']:,}\n"
        f"Тапы: {stats['taps']:,}\n"
        f"Магазины: {stats['shops']}\n"
        f"Задания: {stats['tasks']}\n"
        f"Заявки на вывод: {stats['pending']}",
        reply_markup=main_menu(),
    )


@router.message(Command("addshop"))
async def add_shop_command(message: Message) -> None:
    if not is_admin(message.from_user.id):
        await message.answer("Доступ запрещён.")
        return
    try:
        data = message.text.split("|", 5)
        name = data[1].strip()
        description = data[2].strip()
        cities = data[3].strip()
        website = data[4].strip() or None
        media_and_banner = data[5].strip() if len(data) > 5 else ""
        parts = media_and_banner.split("|")
        media = parts[0].strip() or None
        banner = parts[1].strip() if len(parts) > 1 and parts[1].strip() else None
    except IndexError:
        await message.answer(
            "Формат:\n"
            "/addshop Название | Описание | Города | Сайт | Медиа URL | Баннер URL"
        )
        return
    shop_id = add_shop(name, description, cities, website, media, banner)
    await message.answer(f"Магазин добавлен. ID: {shop_id}")


@router.message(Command("addtask"))
async def add_task_command(message: Message) -> None:
    if not is_admin(message.from_user.id):
        await message.answer("Доступ запрещён.")
        return
    try:
        parts = message.text.split("|")
        title = parts[1].strip()
        description = parts[2].strip()
        reward = int(parts[3].strip())
        channel = parts[4].strip() if len(parts) > 4 and parts[4].strip() else None
    except (IndexError, ValueError):
        await message.answer(
            "Формат:\n"
            "/addtask Название | Описание | Награда | @channel"
        )
        return
    task_id = add_task(title, description, reward, channel)
    await message.answer(f"Задание добавлено. ID: {task_id}")


@router.message(Command("stats"))
async def stats_command(message: Message) -> None:
    if not is_admin(message.from_user.id):
        await message.answer("Доступ запрещён.")
        return
    await admin_command(message)


@router.message(Command("broadcast"))
async def broadcast_command(message: Message) -> None:
    if not is_admin(message.from_user.id):
        await message.answer("Доступ запрещён.")
        return
    text = message.text.removeprefix("/broadcast").strip()
    if not text:
        await message.answer("Формат: /broadcast Текст")
        return
    with connect() as db:
        user_ids = [
            row["user_id"]
            for row in db.execute("SELECT user_id FROM users").fetchall()
        ]
    sent = 0
    for user_id in user_ids:
        try:
            await message.bot.send_message(user_id, text)
            sent += 1
        except Exception:
            continue
    await message.answer(f"Рассылка завершена: {sent} получателей.")


@router.callback_query(F.data == "admin:withdrawals")
async def withdrawals(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer("Доступ запрещён", show_alert=True)
        return
    with connect() as db:
        rows = db.execute(
            "SELECT * FROM withdrawals WHERE status = 'pending' ORDER BY id DESC"
        ).fetchall()
    if not rows:
        await callback.message.edit_text("Заявок на вывод нет.", reply_markup=main_menu())
        await callback.answer()
        return
    lines = [
        f"#{row['id']} • {row['user_id']} • {row['coins']:,} = {row['amount_uah']:.2f} ₴"
        for row in rows
    ]
    await callback.message.edit_text(
        "💸 <b>Заявки на вывод</b>\n\n"
        + "\n".join(lines)
        + "\n\nВыполнить вручную и отправить: <code>/paid НОМЕР</code>",
        reply_markup=main_menu(),
    )
    await callback.answer()


@router.message(Command("paid"))
async def paid(message: Message) -> None:
    if not is_admin(message.from_user.id):
        await message.answer("Доступ запрещён.")
        return
    try:
        withdrawal_id = int(message.text.split()[1])
    except (IndexError, ValueError):
        await message.answer("Формат: /paid 12")
        return
    with connect() as db:
        row = db.execute(
            "SELECT * FROM withdrawals WHERE id = ?", (withdrawal_id,)
        ).fetchone()
        if not row:
            await message.answer("Заявка не найдена.")
            return
        db.execute(
            "UPDATE withdrawals SET status = 'paid' WHERE id = ?", (withdrawal_id,)
        )
    await message.answer(f"Заявка #{withdrawal_id} отмечена как выплаченная.")


@router.message(Command("reply"))
async def reply_to_chat(message: Message) -> None:
    if not is_admin(message.from_user.id):
        await message.answer("Доступ запрещён.")
        return
    try:
        _, user_id_text, text = message.text.split(maxsplit=2)
        user_id = int(user_id_text)
    except (IndexError, ValueError):
        await message.answer("Формат: /reply 123456 Ответ")
        return
    await message.bot.send_message(user_id, f"Ответ администратора: {text}")
    await message.answer("Ответ отправлен.")
