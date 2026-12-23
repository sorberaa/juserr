import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_IDS = {
    int(value.strip())
    for value in os.getenv("ADMIN_IDS", "").split(",")
    if value.strip().isdigit()
}
SHOP_NAME = os.getenv("SHOP_NAME", "Juserr Tap")
WEBAPP_URL = os.getenv("WEBAPP_URL", "").strip() or "https://juserr.onrender.com"
DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
DB_PATH = Path(os.getenv("DB_PATH", str(BASE_DIR / "juserr.db")))

