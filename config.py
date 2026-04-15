import os

TELEGRAM_TOKEN = os.getenv("BOT_TOKEN") or "8643094573:AAFbr1py_kz2gyYYQ1HjnoQ_biDqM3LJqNc"
ADMIN_TG_ID = 123456789  # Замени на свой Telegram ID
DB_FILE = "mlbb_bot.db"

LANES = ["Gold Lane", "EXP Lane", "Mid Lane", "Roam", "Jungle"]
LANES_SET = {lane.lower() for lane in LANES}
LANE_TO_INDEX = {lane: i for i, lane in enumerate(LANES)}

# Состояния для ConversationHandler
(REG_NAME, REG_LANES, REG_HEROES, REG_CONFIRM) = range(4)
(UPD_MULTI, UPD_HEROES_TEXT) = range(2)
