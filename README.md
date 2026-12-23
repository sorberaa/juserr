# Juserr Tap

Telegram tap-game bot built with Python, aiogram 3 and SQLite.

## Features

- Tap economy with a 12-taps-per-second limit
- Energy levels 1-10
- Tap-power levels 1-5
- Referral reward of 2,500 coins
- Coin and referral leaderboards
- Daily, monthly and total tap counters
- Shops with media, cities, website, banner, likes, favorites and comments
- Tasks with optional Telegram channel subscription checks
- Anonymous user chat forwarded to the admin with the user's Telegram ID
- Admin cabinet, shops, tasks, broadcast and withdrawal management
- Withdrawals from 100,000 coins at 1,000 coins = 1 UAH

## Setup

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python bot.py
```

Keep `.env` local; it is excluded from Git.

## Admin commands

```text
/admin
/stats
/addshop Название | Описание | Города | Сайт | Медиа URL | Баннер URL
/addtask Название | Описание | Награда | @channel
/broadcast Текст
/paid НОМЕР_ЗАЯВКИ
/reply ID Ответ
```

## Security

The Telegram token shared during setup should be revoked and replaced if it has been exposed in chat. Create a fresh token in @BotFather and put only the new token in `.env`.
