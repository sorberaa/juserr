from aiogram import F, Router
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from database import (
    add_shop_comment,
    favorite_shops,
    get_shop,
    list_shops,
    shop_comments,
    toggle_shop_favorite,
    toggle_shop_like,
)
from keyboards import main_menu

router = Router()


def shop_markup(shop_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="❤️ Лайк", callback_data=f"shop:like:{shop_id}"),
                InlineKeyboardButton(text="⭐ Избранное", callback_data=f"shop:fav:{shop_id}"),
            ],
            [InlineKeyboardButton(text="💬 Комментарии", callback_data=f"shop:comments:{shop_id}")],
            [InlineKeyboardButton(text="◀️ К магазинам", callback_data="shops:list")],
        ]
    )


@router.callback_query(F.data == "shops:list")
async def shops_list(callback: CallbackQuery) -> None:
    shops = list_shops()
    buttons = [
        [InlineKeyboardButton(text=f"🏪 {shop['name']}", callback_data=f"shop:view:{shop['id']}")]
        for shop in shops
    ]
    buttons.append([InlineKeyboardButton(text="◀️ Назад", callback_data="home")])
    await callback.message.edit_text(
        "🏪 <b>Магазины</b>",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("shop:view:"))
async def shop_view(callback: CallbackQuery) -> None:
    shop_id = int(callback.data.rsplit(":", 1)[1])
    shop = get_shop(shop_id)
    if not shop:
        await callback.answer("Магазин не найден", show_alert=True)
        return
    text = (
        f"🏪 <b>{shop['name']}</b>\n\n"
        f"{shop['description'] or 'Описание не указано'}\n"
        f"Городa: {shop['cities'] or 'Не указаны'}\n"
        f"Сайт: {shop['website'] or 'Не указан'}\n"
        f"❤️ Лайков: {shop['likes']}"
    )
    if shop["banner"]:
        await callback.message.edit_text(text, reply_markup=shop_markup(shop_id))
    else:
        await callback.message.edit_text(text, reply_markup=shop_markup(shop_id))
    await callback.answer()


@router.callback_query(F.data.startswith("shop:like:"))
async def shop_like(callback: CallbackQuery) -> None:
    shop_id = int(callback.data.rsplit(":", 1)[1])
    liked, count = toggle_shop_like(callback.from_user.id, shop_id)
    await callback.answer(f"{'Лайк добавлен' if liked else 'Лайк убран'} • ❤️ {count}", show_alert=False)


@router.callback_query(F.data.startswith("shop:fav:"))
async def shop_favorite(callback: CallbackQuery) -> None:
    shop_id = int(callback.data.rsplit(":", 1)[1])
    active = toggle_shop_favorite(callback.from_user.id, shop_id)
    await callback.answer("Добавлено в избранное" if active else "Удалено из избранного", show_alert=False)


@router.callback_query(F.data.startswith("shop:comments:"))
async def shop_comments_view(callback: CallbackQuery) -> None:
    shop_id = int(callback.data.rsplit(":", 1)[1])
    comments = shop_comments(shop_id)
    lines = [
        f"• @{comment['username'] or 'игрок'}: {comment['text']}"
        for comment in comments
    ]
    await callback.message.edit_text(
        "💬 <b>Комментарии</b>\n\n" + ("\n".join(lines) or "Комментариев пока нет.")
        + "\n\nДобавить: <code>/comment ID текст</code>",
        reply_markup=shop_markup(shop_id),
    )
    await callback.answer()


@router.message(F.text.startswith("/comment "))
async def comment(message: Message) -> None:
    try:
        _, rest = message.text.split(maxsplit=1)
        shop_id_text, text = rest.split(maxsplit=1)
        shop_id = int(shop_id_text)
    except (ValueError, IndexError):
        await message.answer("Формат: /comment 1 Отличный магазин")
        return
    add_shop_comment(message.from_user.id, shop_id, text)
    await message.answer("Комментарий добавлен.")


@router.callback_query(F.data == "tasks:list")
async def tasks_list(callback: CallbackQuery) -> None:
    from database import list_tasks, task_done

    tasks = list_tasks()
    if not tasks:
        await callback.message.edit_text("📋 Заданий пока нет.", reply_markup=main_menu())
        await callback.answer()
        return
    buttons = [
        [
            InlineKeyboardButton(
                text=f"{'✅' if task_done(callback.from_user.id, task['id']) else '📋'} "
                     f"{task['title']} • {task['reward']:,}",
                callback_data=f"task:view:{task['id']}",
            )
        ]
        for task in tasks
    ]
    buttons.append([InlineKeyboardButton(text="◀️ Назад", callback_data="home")])
    await callback.message.edit_text(
        "📋 <b>Задания</b>",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("task:view:"))
async def task_view(callback: CallbackQuery) -> None:
    task_id = int(callback.data.rsplit(":", 1)[1])
    with __import__("database").connect() as db:
        task = db.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    if not task:
        await callback.answer("Задание не найдено", show_alert=True)
        return
    await callback.message.edit_text(
        f"📋 <b>{task['title']}</b>\n\n"
        f"{task['description']}\n"
        f"Награда: <b>{task['reward']:,}</b> коинов\n"
        f"Канал: {task['channel'] or 'не требуется'}",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="Проверить выполнение", callback_data=f"task:check:{task_id}")],
                [InlineKeyboardButton(text="◀️ К заданиям", callback_data="tasks:list")],
            ]
        ),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("task:check:"))
async def task_check(callback: CallbackQuery) -> None:
    task_id = int(callback.data.rsplit(":", 1)[1])
    from database import complete_task, connect, task_done

    if task_done(callback.from_user.id, task_id):
        await callback.answer("Награда уже получена", show_alert=True)
        return
    with connect() as db:
        task = db.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    if task and task["channel"]:
        try:
            member = await callback.bot.get_chat_member(task["channel"], callback.from_user.id)
            subscribed = member.status in ("member", "administrator", "creator")
        except Exception:
            subscribed = False
        if not subscribed:
            await callback.answer("Сначала подпишитесь на указанный канал", show_alert=True)
            return
    success, text, reward = complete_task(callback.from_user.id, task_id)
    await callback.answer(f"{text}: +{reward:,}" if success else text, show_alert=True)
