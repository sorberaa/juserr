import json
import os
import time
from collections import defaultdict, deque
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qsl

from aiohttp import web
from aiogram.exceptions import TelegramAPIError
from aiogram.utils.web_app import check_webapp_signature

from config import BOT_TOKEN, SHOP_NAME
from database import (
    TAP_UPGRADES,
    add_admin,
    add_shop_comment,
    connect,
    get_admin_ids,
    get_or_create_user,
    get_user,
    is_admin,
    is_root_admin,
    leaderboard,
    list_shops,
    shop_comments,
    tap_user,
    toggle_shop_favorite,
    toggle_shop_like,
    upgrade_energy,
    upgrade_taps,
    user_shop_reactions,
    complete_task,
)

WEB_DIR = Path(__file__).resolve().parent / "webapp"
tap_windows: dict[int, deque[float]] = defaultdict(deque)
TELEGRAM_USER_KEY = web.RequestKey[dict]("telegram_user")
BOT_USERNAME_KEY = web.AppKey("bot_username", str)
BOT_KEY = web.AppKey("bot", object)


def verify_init_data(init_data: str) -> dict:
    if not init_data:
        raise web.HTTPUnauthorized(text="Telegram authorization is required")
    values = dict(parse_qsl(init_data, keep_blank_values=True))
    if "hash" not in values or not check_webapp_signature(BOT_TOKEN, init_data):
        raise web.HTTPUnauthorized(text="Invalid Telegram authorization")
    values.pop("hash")

    try:
        auth_date = int(values["auth_date"])
        user = json.loads(values["user"])
    except (KeyError, ValueError, TypeError):
        raise web.HTTPUnauthorized(text="Invalid Telegram authorization") from None

    age = datetime.now(timezone.utc).timestamp() - auth_date
    if age < -60 or age > 86400:
        raise web.HTTPUnauthorized(text="Telegram authorization expired")
    if not isinstance(user, dict) or not isinstance(user.get("id"), int):
        raise web.HTTPUnauthorized(text="Invalid Telegram user")
    return user


@web.middleware
async def telegram_auth(request: web.Request, handler):
    if not request.path.startswith("/api/"):
        return await handler(request)

    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("tma "):
        raise web.HTTPUnauthorized(text="Telegram authorization is required")
    telegram_user = verify_init_data(auth_header[4:])
    request[TELEGRAM_USER_KEY] = telegram_user
    get_or_create_user(
        telegram_user["id"],
        telegram_user.get("username"),
        telegram_user.get("first_name"),
    )
    return await handler(request)


def serialize_user(user) -> dict:
    return {
        "id": user["user_id"],
        "username": user["username"],
        "first_name": user["first_name"],
        "avatar": user["avatar"],
        "coins": user["coins"],
        "energy": user["energy"],
        "energy_level": user["energy_level"],
        "tap_level": user["tap_level"],
        "tap_power": TAP_UPGRADES[user["tap_level"] - 1][1],
        "refs": user["refs"],
        "today_taps": user["today_taps"],
        "month_taps": user["month_taps"],
        "total_taps": user["total_taps"],
    }


def serialize_shop(shop, liked: bool = False, favorite: bool = False) -> dict:
    return {
        "id": shop["id"],
        "name": shop["name"],
        "description": shop["description"],
        "cities": shop["cities"],
        "website": shop["website"],
        "media": shop["media"],
        "banner": shop["banner"],
        "likes": shop["likes"],
        "liked": liked,
        "favorite": favorite,
    }


def valid_web_url(value: str) -> bool:
    return not value or value.startswith(("https://", "http://"))


async def index(_request: web.Request) -> web.FileResponse:
    return web.FileResponse(WEB_DIR / "index.html")


async def bootstrap(request: web.Request) -> web.Response:
    telegram_user = request[TELEGRAM_USER_KEY]
    user = get_user(telegram_user["id"])
    shops = list_shops()
    shop_ids = [shop["id"] for shop in shops]
    liked_ids, favorite_ids = user_shop_reactions(telegram_user["id"], shop_ids)
    ratings = leaderboard("coins", 10)
    with connect() as db:
        messages = db.execute(
            "SELECT id, user_id, text, created_at FROM chat_messages "
            "ORDER BY id DESC LIMIT 50"
        ).fetchall()
        tasks = db.execute(
            "SELECT t.*, EXISTS(SELECT 1 FROM task_completions c "
            "WHERE c.user_id = ? AND c.task_id = t.id) AS completed "
            "FROM tasks t WHERE t.active = 1 ORDER BY t.id DESC",
            (telegram_user["id"],),
        ).fetchall()
    user_payload = serialize_user(user)
    user_payload["avatar"] = telegram_user.get("photo_url") or user_payload["avatar"]
    payload = {
        "app_name": SHOP_NAME,
        "bot_username": request.app[BOT_USERNAME_KEY],
        "is_admin": is_admin(telegram_user["id"]),
        "user": user_payload,
        "shops": [
            serialize_shop(shop, shop["id"] in liked_ids, shop["id"] in favorite_ids)
            for shop in shops
        ],
        "rating": [
            {
                "id": row["user_id"],
                "name": row["first_name"] or row["username"] or "Игрок",
                "username": row["username"],
                "coins": row["coins"],
                "refs": row["refs"],
            }
            for row in ratings
        ],
        "tasks": [
            {
                "id": row["id"],
                "title": row["title"],
                "description": row["description"],
                "reward": row["reward"],
                "channel": row["channel"],
                "completed": bool(row["completed"]),
            }
            for row in tasks
        ],
        "chat": [
            {
                "id": row["id"],
                "text": row["text"],
                "created_at": row["created_at"],
                "mine": row["user_id"] == telegram_user["id"],
            }
            for row in reversed(messages)
        ],
    }
    return web.json_response(payload)


async def tap(request: web.Request) -> web.Response:
    user_id = request[TELEGRAM_USER_KEY]["id"]
    now = time.monotonic()
    window = tap_windows[user_id]
    while window and now - window[0] > 1:
        window.popleft()
    if len(window) >= 12:
        raise web.HTTPTooManyRequests(text="Maximum 12 taps per second")

    user = get_user(user_id)
    if not user:
        raise web.HTTPUnauthorized(text="User not found")
    tap_power = TAP_UPGRADES[user["tap_level"] - 1][1]
    success, updated = tap_user(user_id, tap_power)
    if not success:
        raise web.HTTPConflict(text="Not enough energy")
    window.append(now)
    return web.json_response({"user": serialize_user(updated), "earned": tap_power})


async def buy_upgrade(request: web.Request) -> web.Response:
    user_id = request[TELEGRAM_USER_KEY]["id"]
    upgrade = upgrade_energy if request.match_info["kind"] == "energy" else upgrade_taps
    success, message, user = upgrade(user_id)
    if not success:
        raise web.HTTPConflict(text=message)
    return web.json_response({"message": message, "user": serialize_user(user)})


async def shop_reaction(request: web.Request) -> web.Response:
    user_id = request[TELEGRAM_USER_KEY]["id"]
    try:
        shop_id = int(request.match_info["shop_id"])
    except ValueError:
        raise web.HTTPBadRequest(text="Invalid shop id") from None
    if not any(shop["id"] == shop_id for shop in list_shops(1000)):
        raise web.HTTPNotFound(text="Shop not found")

    if request.match_info["action"] == "like":
        active, count = toggle_shop_like(user_id, shop_id)
        return web.json_response({"active": active, "count": count})
    active = toggle_shop_favorite(user_id, shop_id)
    return web.json_response({"active": active})


async def add_comment(request: web.Request) -> web.Response:
    user_id = request[TELEGRAM_USER_KEY]["id"]
    try:
        body = await request.json()
    except (json.JSONDecodeError, ValueError):
        raise web.HTTPBadRequest(text="Invalid JSON body") from None
    text = body.get("text", "").strip() if isinstance(body, dict) else ""
    if not text or len(text) > 500:
        raise web.HTTPBadRequest(text="Comment must be 1-500 characters")
    shop_id = int(request.match_info["shop_id"])
    if not any(shop["id"] == shop_id for shop in list_shops(1000)):
        raise web.HTTPNotFound(text="Shop not found")
    add_shop_comment(user_id, shop_id, text)
    return web.json_response({"ok": True}, status=201)


async def get_comments(request: web.Request) -> web.Response:
    shop_id = int(request.match_info["shop_id"])
    comments = shop_comments(shop_id, 30)
    return web.json_response(
        [
            {
                "name": row["first_name"] or row["username"] or "Игрок",
                "text": row["text"],
                "created_at": row["created_at"],
            }
            for row in reversed(comments)
        ]
    )


async def chat_messages(request: web.Request) -> web.Response:
    with connect() as db:
        messages = db.execute(
            "SELECT id, user_id, text, created_at FROM chat_messages "
            "ORDER BY id DESC LIMIT 50"
        ).fetchall()
    return web.json_response(
        [
            {
                "id": row["id"],
                "text": row["text"],
                "created_at": row["created_at"],
                "mine": row["user_id"] == request[TELEGRAM_USER_KEY]["id"],
            }
            for row in reversed(messages)
        ]
    )


async def post_chat_message(request: web.Request) -> web.Response:
    user_id = request[TELEGRAM_USER_KEY]["id"]
    try:
        body = await request.json()
    except (json.JSONDecodeError, ValueError):
        raise web.HTTPBadRequest(text="Invalid JSON body") from None
    text = body.get("text", "").strip() if isinstance(body, dict) else ""
    if not text or len(text) > 500:
        raise web.HTTPBadRequest(text="Message must be 1-500 characters")
    with connect() as db:
        cursor = db.execute(
            "INSERT INTO chat_messages (user_id, text, created_at) VALUES (?, ?, ?)",
            (user_id, text, datetime.now().isoformat(timespec="seconds")),
        )
        message_id = cursor.lastrowid
    return web.json_response({"id": message_id, "text": text}, status=201)


async def task_list(request: web.Request) -> web.Response:
    user_id = request[TELEGRAM_USER_KEY]["id"]
    with connect() as db:
        rows = db.execute(
            "SELECT t.*, EXISTS(SELECT 1 FROM task_completions c "
            "WHERE c.user_id = ? AND c.task_id = t.id) AS completed "
            "FROM tasks t WHERE t.active = 1 ORDER BY t.id DESC",
            (user_id,),
        ).fetchall()
    return web.json_response(
        [
            {
                "id": row["id"],
                "title": row["title"],
                "description": row["description"],
                "reward": row["reward"],
                "channel": row["channel"],
                "completed": bool(row["completed"]),
            }
            for row in rows
        ]
    )


async def claim_task(request: web.Request) -> web.Response:
    user_id = request[TELEGRAM_USER_KEY]["id"]
    try:
        task_id = int(request.match_info["task_id"])
    except ValueError:
        raise web.HTTPBadRequest(text="Invalid task id") from None
    with connect() as db:
        task = db.execute(
            "SELECT * FROM tasks WHERE id = ? AND active = 1", (task_id,)
        ).fetchone()
        completed = db.execute(
            "SELECT 1 FROM task_completions WHERE user_id = ? AND task_id = ?",
            (user_id, task_id),
        ).fetchone()
    if not task:
        raise web.HTTPNotFound(text="Task not found")
    if completed:
        raise web.HTTPConflict(text="Task reward has already been claimed")
    if task["channel"]:
        bot = request.app[BOT_KEY]
        try:
            member = await bot.get_chat_member(task["channel"], user_id)
        except TelegramAPIError:
            raise web.HTTPBadRequest(
                text="Cannot check channel membership; ask an admin to add the bot"
            ) from None
        if member.status not in ("member", "administrator", "creator"):
            raise web.HTTPForbidden(text="Subscribe to the required channel first")
    success, message, reward = complete_task(user_id, task_id)
    if not success:
        raise web.HTTPConflict(text=message)
    updated = get_user(user_id)
    return web.json_response(
        {"message": message, "reward": reward, "user": serialize_user(updated)}
    )


async def leaderboard_data(_request: web.Request) -> web.Response:
    return web.json_response(
        [
            {
                "id": row["user_id"],
                "name": row["first_name"] or row["username"] or "Игрок",
                "username": row["username"],
                "coins": row["coins"],
                "refs": row["refs"],
            }
            for row in leaderboard("coins", 50)
        ]
    )


async def admin_data(request: web.Request) -> web.Response:
    user_id = request[TELEGRAM_USER_KEY]["id"]
    if not is_admin(user_id):
        raise web.HTTPForbidden(text="Admin access required")
    with connect() as db:
        users = db.execute(
            "SELECT user_id, username, first_name, coins FROM users "
            "ORDER BY user_id DESC LIMIT 50"
        ).fetchall()
        withdrawals = db.execute(
            "SELECT * FROM withdrawals ORDER BY id DESC LIMIT 30"
        ).fetchall()
        chat = db.execute(
            "SELECT c.id, c.user_id, u.username, u.first_name, c.text, c.created_at "
            "FROM chat_messages c LEFT JOIN users u ON u.user_id = c.user_id "
            "ORDER BY c.id DESC LIMIT 50"
        ).fetchall()
        stats = {
            "users": db.execute("SELECT COUNT(*) FROM users").fetchone()[0],
            "coins": db.execute("SELECT COALESCE(SUM(coins), 0) FROM users").fetchone()[0],
            "taps": db.execute("SELECT COALESCE(SUM(total_taps), 0) FROM users").fetchone()[0],
            "shops": db.execute("SELECT COUNT(*) FROM shops WHERE active = 1").fetchone()[0],
            "tasks": db.execute("SELECT COUNT(*) FROM tasks WHERE active = 1").fetchone()[0],
            "withdrawals": db.execute(
                "SELECT COUNT(*) FROM withdrawals WHERE status = 'pending'"
            ).fetchone()[0],
        }
    return web.json_response(
        {
            "stats": stats,
            "users": [dict(row) for row in users],
            "withdrawals": [dict(row) for row in withdrawals],
            "chat": [dict(row) for row in reversed(chat)],
            "admins": sorted(get_admin_ids()),
            "can_manage_admins": is_root_admin(user_id),
        }
    )


async def admin_add_shop(request: web.Request) -> web.Response:
    if not is_admin(request[TELEGRAM_USER_KEY]["id"]):
        raise web.HTTPForbidden(text="Admin access required")
    try:
        body = await request.json()
    except (json.JSONDecodeError, ValueError):
        raise web.HTTPBadRequest(text="Invalid JSON body") from None
    if not isinstance(body, dict):
        raise web.HTTPBadRequest(text="Invalid shop data")
    fields = ("name", "description", "cities")
    values = {field: str(body.get(field, "")).strip() for field in fields}
    if not values["name"] or not values["description"]:
        raise web.HTTPBadRequest(text="Shop name and description are required")
    if any(len(values[field]) > 1000 for field in fields):
        raise web.HTTPBadRequest(text="Shop details are too long")
    website = str(body.get("website", "")).strip()
    media = str(body.get("media", "")).strip()
    banner = str(body.get("banner", "")).strip()
    if not all(valid_web_url(value) for value in (website, media, banner)):
        raise web.HTTPBadRequest(text="Shop URLs must use HTTP or HTTPS")
    with connect() as db:
        cursor = db.execute(
            "INSERT INTO shops (name, description, cities, website, media, banner) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                values["name"],
                values["description"],
                values["cities"],
                website[:500] or None,
                media[:1000] or None,
                banner[:1000] or None,
            ),
        )
        shop_id = cursor.lastrowid
    return web.json_response({"id": shop_id}, status=201)


async def admin_add_task(request: web.Request) -> web.Response:
    if not is_admin(request[TELEGRAM_USER_KEY]["id"]):
        raise web.HTTPForbidden(text="Admin access required")
    try:
        body = await request.json()
        if not isinstance(body, dict):
            raise ValueError("JSON body must be an object")
        reward = int(body.get("reward", 0))
    except (json.JSONDecodeError, ValueError, AttributeError):
        raise web.HTTPBadRequest(text="Invalid task data") from None
    title = str(body.get("title", "")).strip()
    description = str(body.get("description", "")).strip()
    channel = str(body.get("channel", "")).strip() or None
    if not title or not description or reward < 1:
        raise web.HTTPBadRequest(text="Title, description and positive reward are required")
    if len(title) > 160 or len(description) > 1000:
        raise web.HTTPBadRequest(text="Task details are too long")
    with connect() as db:
        cursor = db.execute(
            "INSERT INTO tasks (title, description, reward, channel) VALUES (?, ?, ?, ?)",
            (title, description, reward, channel),
        )
        task_id = cursor.lastrowid
    return web.json_response({"id": task_id}, status=201)


async def admin_add_admin(request: web.Request) -> web.Response:
    if not is_root_admin(request[TELEGRAM_USER_KEY]["id"]):
        raise web.HTTPForbidden(text="Only root admins can add admins")
    try:
        body = await request.json()
    except (json.JSONDecodeError, ValueError):
        raise web.HTTPBadRequest(text="Invalid JSON body") from None
    if not isinstance(body, dict):
        raise web.HTTPBadRequest(text="Invalid admin data")
    user_id = body.get("user_id")
    if type(user_id) is not int or not 1 <= user_id <= 2**63 - 1:
        raise web.HTTPBadRequest(text="Telegram user ID must be a positive integer")
    if user_id in get_admin_ids() or not add_admin(user_id):
        raise web.HTTPConflict(text="User is already an admin")
    return web.json_response({"user_id": user_id}, status=201)


def create_web_app(bot_username: str = "", bot=None) -> web.Application:
    app = web.Application(middlewares=[telegram_auth])
    app[BOT_USERNAME_KEY] = bot_username
    app[BOT_KEY] = bot
    app.router.add_get("/", index)
    app.router.add_get("/api/bootstrap", bootstrap)
    app.router.add_post("/api/tap", tap)
    app.router.add_post("/api/upgrade/{kind:energy|taps}", buy_upgrade)
    app.router.add_post("/api/shop/{shop_id:\\d+}/{action:like|favorite}", shop_reaction)
    app.router.add_get("/api/shop/{shop_id:\\d+}/comments", get_comments)
    app.router.add_post("/api/shop/{shop_id:\\d+}/comments", add_comment)
    app.router.add_get("/api/chat", chat_messages)
    app.router.add_post("/api/chat", post_chat_message)
    app.router.add_get("/api/tasks", task_list)
    app.router.add_post("/api/task/{task_id:\\d+}/claim", claim_task)
    app.router.add_get("/api/leaderboard", leaderboard_data)
    app.router.add_get("/api/admin", admin_data)
    app.router.add_post("/api/admin/shop", admin_add_shop)
    app.router.add_post("/api/admin/task", admin_add_task)
    app.router.add_post("/api/admin/admins", admin_add_admin)
    app.router.add_static("/assets/", WEB_DIR / "assets", show_index=False)
    return app


async def start_web_server(bot_username: str = "", bot=None) -> web.AppRunner:
    app = create_web_app(bot_username, bot)
    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.environ.get("PORT", "8080"))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    return runner
