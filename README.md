# Juserr Tap

Telegram tap-game bot built with Python and aiogram 3. Uses SQLite locally and
PostgreSQL in production when `DATABASE_URL` is configured.

## Features

- Tap economy with a 12-taps-per-second limit
- Each tap uses one energy point; tap upgrades increase coin rewards without consuming extra energy
- Energy levels 1-10
- Energy restores at 1 point per second
- Tap-power levels 1-5
- Referral reward of 2,500 coins
- Coin and referral leaderboards
- Daily, monthly and total tap counters
- Shops with media, cities, website, banner, likes, favorites and comments
- Tasks with optional Telegram channel subscription checks
- Anonymous shared chat with sender IDs visible only in the admin view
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

## Telegram Mini App

The Mini App is served by the bot process on the `PORT` environment variable
(defaults to `8080`). Deploy it as a web service with a public HTTPS URL, then
set `WEBAPP_URL` to that URL in the service environment and restart the service.
The bot adds an **Open Juserr** button to `/start` and the Telegram menu.

Set these environment variables on the host:

```text
BOT_TOKEN=...
ADMIN_IDS=your_telegram_id
SHOP_NAME=Juserr Tap
WEBAPP_URL=https://your-public-host.example
DATABASE_URL=postgresql://...
```

For persistent game data on Render Free, create a Neon PostgreSQL project and
copy its pooled connection string into Render's `DATABASE_URL` environment
variable. Select a Neon region close to the Render service. Never commit the
connection string or send it in chat. Without `DATABASE_URL`, the bot falls
back to the local SQLite file, which Render Free can erase on restart or deploy.

Telegram Web Apps require HTTPS. The API validates Telegram's signed `initData`
for every API request; opening the app URL directly in a regular browser will
not authenticate.

The Mini App includes the shop catalog, likes/favorites/comments, clicker and
upgrades, energy, tasks with channel-membership checks, leaderboard, profile,
anonymous chat, and an admin view for adding shops/tasks and viewing chat sender
IDs. In the anonymous chat, public messages hide sender names; the admin view
shows their Telegram IDs.

Admins listed in `ADMIN_IDS` can add additional administrators by Telegram ID
from the Mini App admin cabinet. Added admins are stored in the database and
can manage shops and tasks, but only `ADMIN_IDS` admins can add more admins.
Configure `DATABASE_URL` to preserve added admins across Render restarts.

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

If a Telegram token has been exposed in chat, revoke it using @BotFather and put
only the replacement token in `.env` or the hosting provider's secret settings.
