import time
from collections import defaultdict, deque

from aiogram import F, Router
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup

from database import (
    ENERGY_UPGRADES,
    TAP_UPGRADES,
    get_user,
    tap_user,
    upgrade_energy,
    upgrade_taps,
)

router = Router()
tap_windows: dict[int, deque[float]] = defaultdict(deque)


def taps_markup() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="👆 TAP", callback_data="tap:hit")],
            [
                InlineKeyboardButton(text="⚡ Энергия", callback_data="upgrade:energy"),
                InlineKeyboardButton(text="👆 Тапы", callback_data="upgrade:taps"),
            ],
            [InlineKeyboardButton(text="◀️ Назад", callback_data="home")],
        ]
    )


def allowed_to_tap(user_id: int) -> bool:
    now = time.monotonic()
    window = tap_windows[user_id]
    while window and now - window[0] > 1:
        window.popleft()
    if len(window) >= 12:
        return False
    window.append(now)
    return True


@router.callback_query(F.data == "tap:open")
async def tap_open(callback: CallbackQuery) -> None:
    user = get_user(callback.from_user.id)
    await callback.message.edit_text(
        f"🔥 <b>Тапалка</b>\n"
        f"Коины: <b>{user['coins']:,}</b>\n"
        f"Энергия: <b>{user['energy']:,}</b>\n"
        f"За тап: <b>{TAP_UPGRADES[user['tap_level'] - 1][1]}</b>",
        reply_markup=taps_markup(),
    )
    await callback.answer()


@router.callback_query(F.data == "tap:hit")
async def tap_hit(callback: CallbackQuery) -> None:
    if not allowed_to_tap(callback.from_user.id):
        await callback.answer("Слишком быстро! Максимум 12 тапов в секунду.", show_alert=True)
        return
    user = get_user(callback.from_user.id)
    amount = TAP_UPGRADES[user["tap_level"] - 1][1]
    success, updated = tap_user(callback.from_user.id, amount)
    if not success:
        await callback.answer("Энергия закончилась", show_alert=True)
        return
    await callback.message.edit_text(
        f"🔥 <b>+{amount}</b>\n"
        f"Коины: <b>{updated['coins']:,}</b>\n"
        f"Энергия: <b>{updated['energy']:,}</b>",
        reply_markup=taps_markup(),
    )
    await callback.answer()


@router.callback_query(F.data == "upgrade:energy")
async def energy_upgrade(callback: CallbackQuery) -> None:
    user = get_user(callback.from_user.id)
    level = user["energy_level"]
    lines = ["⚡ <b>Прокачка энергии</b>"]
    for next_level, cost, capacity in ENERGY_UPGRADES[1:]:
        lines.append(f"{next_level} ур. — {cost:,} коинов — {capacity:,} энергии")
    next_info = None
    if level < 10:
        next_level, cost, capacity = ENERGY_UPGRADES[level]
        next_info = f"\nСледующий уровень: {next_level}, цена {cost:,}, энергия {capacity:,}"
    markup = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Купить прокачку", callback_data="buy:energy")]
            if level < 10
            else [],
            [InlineKeyboardButton(text="◀️ Назад", callback_data="tap:open")],
        ]
    )
    await callback.message.edit_text(
        "\n".join(lines) + (next_info or "\nМаксимальный уровень") + f"\nТекущий: {level}",
        reply_markup=markup,
    )
    await callback.answer()


@router.callback_query(F.data == "buy:energy")
async def buy_energy(callback: CallbackQuery) -> None:
    success, text, _ = upgrade_energy(callback.from_user.id)
    await callback.answer(text, show_alert=True)
    if success:
        await energy_upgrade(callback)


@router.callback_query(F.data == "upgrade:taps")
async def tap_upgrade(callback: CallbackQuery) -> None:
    user = get_user(callback.from_user.id)
    level = user["tap_level"]
    lines = ["👆 <b>Прокачка тапов</b>"]
    for next_level, taps, cost in TAP_UPGRADES:
        lines.append(f"{next_level} ур. — {taps} тап{'' if taps == 1 else 'а'} — {cost:,}")
    markup = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Купить прокачку", callback_data="buy:taps")]
            if level < 5
            else [],
            [InlineKeyboardButton(text="◀️ Назад", callback_data="tap:open")],
        ]
    )
    await callback.message.edit_text(
        "\n".join(lines) + f"\nТекущий уровень: {level}",
        reply_markup=markup,
    )
    await callback.answer()


@router.callback_query(F.data == "buy:taps")
async def buy_taps(callback: CallbackQuery) -> None:
    success, text, _ = upgrade_taps(callback.from_user.id)
    await callback.answer(text, show_alert=True)
    if success:
        await tap_upgrade(callback)


@router.callback_query(F.data == "home")
async def home(callback: CallbackQuery) -> None:
    user = get_user(callback.from_user.id)
    await callback.message.edit_text(
        f"🔥 <b>Главное меню</b>\nБаланс: <b>{user['coins']:,}</b>",
        reply_markup=__import__("keyboards").main_menu(),
    )
    await callback.answer()
