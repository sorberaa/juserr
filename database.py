from __future__ import annotations

import re
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

from config import ADMIN_IDS, DATABASE_URL, DB_PATH

ENERGY_UPGRADES = [
    (1, 0, 3000),
    (2, 5000, 3500),
    (3, 10000, 4000),
    (4, 25000, 4500),
    (5, 50000, 5000),
    (6, 100000, 5500),
    (7, 1000000, 6000),
    (8, 2000000, 6500),
    (9, 5000000, 7000),
    (10, 10000000, 7500),
]

TAP_UPGRADES = [
    (1, 1, 0),
    (2, 2, 10000),
    (3, 3, 100000),
    (4, 4, 500000),
    (5, 5, 1000000),
]


AUTO_ID_TABLES = {
    "tap_events",
    "shops",
    "shop_comments",
    "tasks",
    "withdrawals",
    "chat_messages",
}


class HybridRow(dict):
    def __getitem__(self, key):
        if isinstance(key, int):
            return tuple(self.values())[key]
        return super().__getitem__(key)


class PostgresCursor:
    def __init__(self, cursor, first_row=None, lastrowid=None):
        self._cursor = cursor
        self._first_row = first_row
        self.lastrowid = lastrowid

    def fetchone(self):
        if self._first_row is not None:
            row = self._first_row
            self._first_row = None
            return row
        row = self._cursor.fetchone()
        return HybridRow(row) if row is not None else None

    def fetchall(self):
        rows = self._cursor.fetchall()
        if self._first_row is not None:
            rows.insert(0, self._first_row)
            self._first_row = None
        return [HybridRow(row) for row in rows]


class PostgresConnection:
    def __init__(self, connection):
        self._connection = connection

    @staticmethod
    def _prepare_sql(sql: str) -> tuple[str, bool]:
        statement = sql.strip()
        match = re.match(r"INSERT\s+INTO\s+([a-z_]+)", statement, re.IGNORECASE)
        returns_id = bool(
            match
            and match.group(1).lower() in AUTO_ID_TABLES
            and not re.search(r"\bRETURNING\b", statement, re.IGNORECASE)
        )
        if returns_id:
            statement += " RETURNING id"
        return statement.replace("?", "%s"), returns_id

    def execute(self, sql: str, parameters=()):
        statement, returns_id = self._prepare_sql(sql)
        cursor = self._connection.cursor()
        cursor.execute(statement, parameters)
        if returns_id:
            row = cursor.fetchone()
            return PostgresCursor(
                cursor,
                first_row=HybridRow(row) if row is not None else None,
                lastrowid=row["id"] if row is not None else None,
            )
        return PostgresCursor(cursor)

    def executescript(self, script: str) -> None:
        for statement in script.split(";"):
            if statement.strip():
                self.execute(statement)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        try:
            if exc_type is None:
                self._connection.commit()
            else:
                self._connection.rollback()
        finally:
            self._connection.close()
        return False


def postgres_schema(schema: str) -> str:
    return (
        schema.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "BIGSERIAL PRIMARY KEY")
        .replace("INTEGER", "BIGINT")
        .replace("TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP", "TEXT NOT NULL DEFAULT ''")
    )


def connect() -> sqlite3.Connection | PostgresConnection:
    if DATABASE_URL:
        import psycopg
        from psycopg.rows import dict_row

        return PostgresConnection(
            psycopg.connect(DATABASE_URL, row_factory=dict_row)
        )
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH, factory=ClosingConnection)
    connection.row_factory = sqlite3.Row
    return connection


class ClosingConnection(sqlite3.Connection):
    def __exit__(self, exc_type, exc_value, traceback):
        try:
            return super().__exit__(exc_type, exc_value, traceback)
        finally:
            self.close()


def init_db() -> None:
    with connect() as db:
        schema = """
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                avatar TEXT,
                coins INTEGER NOT NULL DEFAULT 0,
                total_taps INTEGER NOT NULL DEFAULT 0,
                today_taps INTEGER NOT NULL DEFAULT 0,
                month_taps INTEGER NOT NULL DEFAULT 0,
                today_date TEXT,
                month_date TEXT,
                energy_level INTEGER NOT NULL DEFAULT 1,
                tap_level INTEGER NOT NULL DEFAULT 1,
                energy INTEGER NOT NULL DEFAULT 3000,
                energy_updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                refs INTEGER NOT NULL DEFAULT 0,
                referrer_id INTEGER,
                ref_rewarded INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS admins (
                user_id INTEGER PRIMARY KEY
            );

            CREATE TABLE IF NOT EXISTS tap_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                tapped_at TEXT NOT NULL,
                amount INTEGER NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(user_id)
            );

            CREATE TABLE IF NOT EXISTS shops (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                cities TEXT NOT NULL DEFAULT '',
                website TEXT,
                media TEXT,
                banner TEXT,
                likes INTEGER NOT NULL DEFAULT 0,
                active INTEGER NOT NULL DEFAULT 1
            );

            CREATE TABLE IF NOT EXISTS shop_likes (
                user_id INTEGER NOT NULL,
                shop_id INTEGER NOT NULL,
                PRIMARY KEY (user_id, shop_id)
            );

            CREATE TABLE IF NOT EXISTS shop_favorites (
                user_id INTEGER NOT NULL,
                shop_id INTEGER NOT NULL,
                PRIMARY KEY (user_id, shop_id)
            );

            CREATE TABLE IF NOT EXISTS shop_comments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                shop_id INTEGER NOT NULL,
                text TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT NOT NULL,
                reward INTEGER NOT NULL,
                channel TEXT,
                active INTEGER NOT NULL DEFAULT 1
            );

            CREATE TABLE IF NOT EXISTS task_completions (
                user_id INTEGER NOT NULL,
                task_id INTEGER NOT NULL,
                completed_at TEXT NOT NULL,
                PRIMARY KEY (user_id, task_id)
            );

            CREATE TABLE IF NOT EXISTS withdrawals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                coins INTEGER NOT NULL,
                amount_uah REAL NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS chat_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                text TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        if DATABASE_URL:
            schema = postgres_schema(schema)
        db.executescript(schema)
        if DATABASE_URL:
            columns = {
                row["column_name"]
                for row in db.execute(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_schema = current_schema() AND table_name = 'users'"
                ).fetchall()
            }
        else:
            columns = {
                row["name"] for row in db.execute("PRAGMA table_info(users)").fetchall()
            }
        if "energy_updated_at" not in columns:
            db.execute("ALTER TABLE users ADD COLUMN energy_updated_at TEXT")
            db.execute(
                "UPDATE users SET energy_updated_at = ? WHERE energy_updated_at IS NULL",
                (datetime.now().isoformat(timespec="seconds"),),
            )


def is_root_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS


def is_admin(user_id: int) -> bool:
    if is_root_admin(user_id):
        return True
    with connect() as db:
        return bool(
            db.execute("SELECT 1 FROM admins WHERE user_id = ?", (user_id,)).fetchone()
        )


def get_admin_ids() -> set[int]:
    with connect() as db:
        rows = db.execute("SELECT user_id FROM admins").fetchall()
    return set(ADMIN_IDS) | {row["user_id"] for row in rows}


def add_admin(user_id: int) -> bool:
    with connect() as db:
        row = db.execute(
            "INSERT INTO admins (user_id) VALUES (?) "
            "ON CONFLICT (user_id) DO NOTHING RETURNING user_id",
            (user_id,),
        ).fetchone()
        return row is not None


def ensure_daily_counters(user: sqlite3.Row) -> dict:
    today = datetime.now().strftime("%Y-%m-%d")
    month = datetime.now().strftime("%Y-%m")
    updates = {}
    if user["today_date"] != today:
        updates["today_taps"] = 0
        updates["today_date"] = today
    if user["month_date"] != month:
        updates["month_taps"] = 0
        updates["month_date"] = month
    return updates


def get_or_create_user(
    user_id: int,
    username: str | None = None,
    first_name: str | None = None,
    referrer_id: int | None = None,
) -> sqlite3.Row:
    today = datetime.now().strftime("%Y-%m-%d")
    month = datetime.now().strftime("%Y-%m")
    with connect() as db:
        db.execute(
            """
            INSERT INTO users (
                user_id, username, first_name, today_date, month_date, referrer_id
            ) VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                username = COALESCE(excluded.username, users.username),
                first_name = COALESCE(excluded.first_name, users.first_name)
            """,
            (user_id, username, first_name, today, month, referrer_id),
        )
        if referrer_id and referrer_id != user_id:
            user = db.execute(
                "SELECT ref_rewarded, referrer_id FROM users WHERE user_id = ?",
                (user_id,),
            ).fetchone()
            if not user["ref_rewarded"]:
                db.execute(
                    "UPDATE users SET coins = coins + 2500, refs = refs + 1 "
                    "WHERE user_id = ?",
                    (referrer_id,),
                )
                db.execute(
                    "UPDATE users SET ref_rewarded = 1, referrer_id = ? "
                    "WHERE user_id = ?",
                    (referrer_id, user_id),
                )
        return db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()


def get_user(user_id: int) -> sqlite3.Row | None:
    with connect() as db:
        user = db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
        if not user:
            return None
        updates = ensure_daily_counters(user)
        now = datetime.now()
        last_energy_update = user["energy_updated_at"]
        try:
            updated_at = datetime.fromisoformat(last_energy_update)
        except (TypeError, ValueError):
            updated_at = now
        energy_capacity = ENERGY_UPGRADES[user["energy_level"] - 1][2]
        elapsed_seconds = max(0, int((now - updated_at).total_seconds()))
        energy = min(energy_capacity, user["energy"] + elapsed_seconds)
        if energy != user["energy"] or user["energy"] >= energy_capacity:
            updates["energy"] = energy
            updates["energy_updated_at"] = (
                now.isoformat(timespec="seconds")
                if energy >= energy_capacity
                else (updated_at.replace(microsecond=0) + timedelta(seconds=elapsed_seconds)).isoformat(timespec="seconds")
            )
        if updates:
            db.execute(
                "UPDATE users SET today_taps = ?, today_date = ?, "
                "month_taps = ?, month_date = ?, energy = ?, energy_updated_at = ? "
                "WHERE user_id = ?",
                (
                    updates.get("today_taps", user["today_taps"]),
                    updates.get("today_date", user["today_date"]),
                    updates.get("month_taps", user["month_taps"]),
                    updates.get("month_date", user["month_date"]),
                    updates.get("energy", user["energy"]),
                    updates.get("energy_updated_at", user["energy_updated_at"]),
                    user_id,
                ),
            )
            user = db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
        return user


def tap_user(user_id: int, amount: int) -> tuple[bool, sqlite3.Row | None]:
    get_user(user_id)
    with connect() as db:
        user = db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
        if not user:
            return False, None
        if user["energy"] < 1:
            return False, None
        now = datetime.now().isoformat(timespec="seconds")
        db.execute(
            "UPDATE users SET coins = coins + ?, energy = energy - 1, "
            "total_taps = total_taps + ?, today_taps = today_taps + ?, "
            "month_taps = month_taps + ? WHERE user_id = ?",
            (amount, 1, 1, 1, user_id),
        )
        db.execute(
            "INSERT INTO tap_events (user_id, tapped_at, amount) VALUES (?, ?, ?)",
            (user_id, now, amount),
        )
        return True, db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()


def upgrade_energy(user_id: int) -> tuple[bool, str, sqlite3.Row | None]:
    with connect() as db:
        user = db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
        if not user:
            return False, "Пользователь не найден", None
        level = user["energy_level"]
        if level >= 10:
            return False, "Максимальный уровень энергии", user
        next_level, cost, capacity = ENERGY_UPGRADES[level]
        if user["coins"] < cost:
            return False, f"Нужно ещё {cost - user['coins']:,} коинов", user
        db.execute(
            "UPDATE users SET coins = coins - ?, energy_level = ?, energy = ?, "
            "energy_updated_at = ? "
            "WHERE user_id = ?",
            (cost, next_level, capacity, datetime.now().isoformat(timespec="seconds"), user_id),
        )
        updated = db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
        return True, f"Энергия прокачана до уровня {next_level}", updated


def upgrade_taps(user_id: int) -> tuple[bool, str, sqlite3.Row | None]:
    with connect() as db:
        user = db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
        if not user:
            return False, "Пользователь не найден", None
        level = user["tap_level"]
        if level >= 5:
            return False, "Максимальный уровень тапов", user
        next_level, taps, cost = TAP_UPGRADES[level]
        if user["coins"] < cost:
            return False, f"Нужно ещё {cost - user['coins']:,} коинов", user
        db.execute(
            "UPDATE users SET coins = coins - ?, tap_level = ? WHERE user_id = ?",
            (cost, next_level, user_id),
        )
        updated = db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
        return True, f"За тап теперь даётся {taps} коинов", updated


def leaderboard(kind: str = "coins", limit: int = 10) -> list[sqlite3.Row]:
    column = "refs" if kind == "refs" else "coins"
    with connect() as db:
        return db.execute(
            f"SELECT user_id, username, first_name, coins, refs FROM users "
            f"ORDER BY {column} DESC, user_id ASC LIMIT ?",
            (limit,),
        ).fetchall()


def set_avatar(user_id: int, file_id: str | None) -> None:
    if not file_id:
        return
    with connect() as db:
        db.execute("UPDATE users SET avatar = ? WHERE user_id = ?", (file_id, user_id))


def add_shop(
    name: str,
    description: str,
    cities: str,
    website: str | None,
    media: str | None,
    banner: str | None,
) -> int:
    with connect() as db:
        cursor = db.execute(
            "INSERT INTO shops (name, description, cities, website, media, banner) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (name, description, cities, website, media, banner),
        )
        return int(cursor.lastrowid)


def list_shops(limit: int = 20) -> list[sqlite3.Row]:
    with connect() as db:
        return db.execute(
            "SELECT * FROM shops WHERE active = 1 ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()


def get_shop(shop_id: int) -> sqlite3.Row | None:
    with connect() as db:
        return db.execute("SELECT * FROM shops WHERE id = ?", (shop_id,)).fetchone()


def toggle_shop_like(user_id: int, shop_id: int) -> tuple[bool, int]:
    with connect() as db:
        existing = db.execute(
            "SELECT 1 FROM shop_likes WHERE user_id = ? AND shop_id = ?",
            (user_id, shop_id),
        ).fetchone()
        if existing:
            db.execute(
                "DELETE FROM shop_likes WHERE user_id = ? AND shop_id = ?",
                (user_id, shop_id),
            )
            liked = False
        else:
            db.execute(
                "INSERT INTO shop_likes (user_id, shop_id) VALUES (?, ?)",
                (user_id, shop_id),
            )
            liked = True
        count = db.execute(
            "SELECT COUNT(*) AS count FROM shop_likes WHERE shop_id = ?", (shop_id,)
        ).fetchone()["count"]
        db.execute("UPDATE shops SET likes = ? WHERE id = ?", (count, shop_id))
        return liked, count


def toggle_shop_favorite(user_id: int, shop_id: int) -> bool:
    with connect() as db:
        existing = db.execute(
            "SELECT 1 FROM shop_favorites WHERE user_id = ? AND shop_id = ?",
            (user_id, shop_id),
        ).fetchone()
        if existing:
            db.execute(
                "DELETE FROM shop_favorites WHERE user_id = ? AND shop_id = ?",
                (user_id, shop_id),
            )
            return False
        db.execute(
            "INSERT INTO shop_favorites (user_id, shop_id) VALUES (?, ?)",
            (user_id, shop_id),
        )
        return True


def user_shop_reactions(user_id: int, shop_ids: list[int]) -> tuple[set[int], set[int]]:
    if not shop_ids:
        return set(), set()
    placeholders = ",".join("?" for _ in shop_ids)
    with connect() as db:
        likes = db.execute(
            f"SELECT shop_id FROM shop_likes WHERE user_id = ? AND shop_id IN ({placeholders})",
            (user_id, *shop_ids),
        ).fetchall()
        favorites = db.execute(
            f"SELECT shop_id FROM shop_favorites WHERE user_id = ? AND shop_id IN ({placeholders})",
            (user_id, *shop_ids),
        ).fetchall()
        return (
            {row["shop_id"] for row in likes},
            {row["shop_id"] for row in favorites},
        )


def add_shop_comment(user_id: int, shop_id: int, text: str) -> int:
    with connect() as db:
        cursor = db.execute(
            "INSERT INTO shop_comments (user_id, shop_id, text, created_at) "
            "VALUES (?, ?, ?, ?)",
            (user_id, shop_id, text.strip(), datetime.now().isoformat(timespec="seconds")),
        )
        return int(cursor.lastrowid)


def shop_comments(shop_id: int, limit: int = 10) -> list[sqlite3.Row]:
    with connect() as db:
        return db.execute(
            "SELECT c.*, u.username, u.first_name FROM shop_comments c "
            "LEFT JOIN users u ON u.user_id = c.user_id "
            "WHERE c.shop_id = ? ORDER BY c.id DESC LIMIT ?",
            (shop_id, limit),
        ).fetchall()


def favorite_shops(user_id: int) -> list[sqlite3.Row]:
    with connect() as db:
        return db.execute(
            "SELECT s.* FROM shops s JOIN shop_favorites f ON f.shop_id = s.id "
            "WHERE f.user_id = ? ORDER BY f.shop_id DESC",
            (user_id,),
        ).fetchall()


def add_task(title: str, description: str, reward: int, channel: str | None) -> int:
    with connect() as db:
        cursor = db.execute(
            "INSERT INTO tasks (title, description, reward, channel) VALUES (?, ?, ?, ?)",
            (title, description, reward, channel),
        )
        return int(cursor.lastrowid)


def list_tasks() -> list[sqlite3.Row]:
    with connect() as db:
        return db.execute(
            "SELECT * FROM tasks WHERE active = 1 ORDER BY id DESC"
        ).fetchall()


def complete_task(user_id: int, task_id: int) -> tuple[bool, str, int]:
    with connect() as db:
        task = db.execute("SELECT * FROM tasks WHERE id = ? AND active = 1", (task_id,)).fetchone()
        if not task:
            return False, "Задание не найдено", 0
        done = db.execute(
            "SELECT 1 FROM task_completions WHERE user_id = ? AND task_id = ?",
            (user_id, task_id),
        ).fetchone()
        if done:
            return False, "Награда за это задание уже получена", 0
        db.execute(
            "INSERT INTO task_completions (user_id, task_id, completed_at) VALUES (?, ?, ?)",
            (user_id, task_id, datetime.now().isoformat(timespec="seconds")),
        )
        db.execute("UPDATE users SET coins = coins + ? WHERE user_id = ?", (task["reward"], user_id))
        return True, "Задание выполнено", task["reward"]


def task_done(user_id: int, task_id: int) -> bool:
    with connect() as db:
        return bool(
            db.execute(
                "SELECT 1 FROM task_completions WHERE user_id = ? AND task_id = ?",
                (user_id, task_id),
            ).fetchone()
        )


def create_withdrawal(user_id: int, coins: int) -> tuple[bool, str, int]:
    if coins < 100000:
        return False, "Минимальная сумма вывода: 100 000 коинов", 0
    with connect() as db:
        user = db.execute("SELECT coins FROM users WHERE user_id = ?", (user_id,)).fetchone()
        if not user or user["coins"] < coins:
            return False, "Недостаточно коинов", 0
        amount = coins / 1000
        db.execute(
            "UPDATE users SET coins = coins - ? WHERE user_id = ?", (coins, user_id)
        )
        cursor = db.execute(
            "INSERT INTO withdrawals (user_id, coins, amount_uah, created_at) "
            "VALUES (?, ?, ?, ?)",
            (user_id, coins, amount, datetime.now().isoformat(timespec="seconds")),
        )
        return True, f"Заявка на вывод {amount:.2f} ₴ создана", int(cursor.lastrowid)


def admin_stats() -> dict:
    with connect() as db:
        users = db.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        coins = db.execute("SELECT COALESCE(SUM(coins), 0) FROM users").fetchone()[0]
        taps = db.execute("SELECT COALESCE(SUM(total_taps), 0) FROM users").fetchone()[0]
        shops = db.execute("SELECT COUNT(*) FROM shops WHERE active = 1").fetchone()[0]
        tasks = db.execute("SELECT COUNT(*) FROM tasks WHERE active = 1").fetchone()[0]
        pending = db.execute(
            "SELECT COUNT(*) FROM withdrawals WHERE status = 'pending'"
        ).fetchone()[0]
        return {
            "users": users,
            "coins": coins,
            "taps": taps,
            "shops": shops,
            "tasks": tasks,
            "pending": pending,
        }


