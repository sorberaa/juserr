from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def main_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🔥 Тапать", callback_data="tap:open"),
                InlineKeyboardButton(text="👤 Профиль", callback_data="profile"),
            ],
            [
                InlineKeyboardButton(text="⚡ Энергия", callback_data="upgrade:energy"),
                InlineKeyboardButton(text="👆 Тапы", callback_data="upgrade:taps"),
            ],
            [
                InlineKeyboardButton(text="🏪 Магазины", callback_data="shops:list"),
                InlineKeyboardButton(text="📋 Задания", callback_data="tasks:list"),
            ],
            [
                InlineKeyboardButton(text="🏆 Рейтинг", callback_data="rating:coins"),
                InlineKeyboardButton(text="💸 Вывод", callback_data="withdraw"),
            ],
            [
                InlineKeyboardButton(text="💬 Общий чат", callback_data="chat:open"),
                InlineKeyboardButton(text="👑 Кабинет", callback_data="admin:open"),
            ],
        ]
    )
