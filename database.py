import aiosqlite
from datetime import datetime
from cachetools import LRUCache
import config

DB = None
PROFILE_CACHE = LRUCache(maxsize=2000)

async def init_db():
    global DB
    DB = await aiosqlite.connect(config.DB_FILE)
    DB.row_factory = aiosqlite.Row
    await DB.execute("PRAGMA journal_mode=WAL;")
    await DB.execute("PRAGMA synchronous=NORMAL;")
    await DB.execute('''
        CREATE TABLE IF NOT EXISTS players (
            player_id INTEGER PRIMARY KEY AUTOINCREMENT,
            telegram_id INTEGER UNIQUE NOT NULL,
            display_name TEXT NOT NULL COLLATE NOCASE,
            elo INTEGER DEFAULT 1000,
            wins INTEGER DEFAULT 0,
            losses INTEGER DEFAULT 0,
            visible INTEGER DEFAULT 1,
            registered_at TEXT NOT NULL
        )
    ''')
    await DB.execute('CREATE INDEX IF NOT EXISTS idx_players_telegram ON players(telegram_id)')
    await DB.execute('CREATE INDEX IF NOT EXISTS idx_players_name ON players(display_name)')
    await DB.execute('CREATE INDEX IF NOT EXISTS idx_players_elo ON players(elo)')

    await DB.execute('''
        CREATE TABLE IF NOT EXISTS heroes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            player_id INTEGER NOT NULL,
            hero_name TEXT NOT NULL,
            FOREIGN KEY (player_id) REFERENCES players (player_id) ON DELETE CASCADE
        )
    ''')
    await DB.execute('CREATE INDEX IF NOT EXISTS idx_heroes_player ON heroes(player_id)')

    await DB.execute('''
        CREATE TABLE IF NOT EXISTS lanes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            player_id INTEGER NOT NULL,
            lane_name TEXT NOT NULL,
            FOREIGN KEY (player_id) REFERENCES players (player_id) ON DELETE CASCADE
        )
    ''')
    await DB.execute('CREATE INDEX IF NOT EXISTS idx_lanes_player ON lanes(player_id)')
    await DB.execute('CREATE INDEX IF NOT EXISTS idx_lanes_name ON lanes(lane_name)')
    await DB.commit()

async def get_player_by_tid(telegram_id: int):
    async with DB.execute('''
        SELECT 
            p.*,
            GROUP_CONCAT(DISTINCT h.hero_name) as heroes_str,
            GROUP_CONCAT(DISTINCT l.lane_name) as lanes_str
        FROM players p
        LEFT JOIN heroes h ON p.player_id = h.player_id
        LEFT JOIN lanes l ON p.player_id = l.player_id
        WHERE p.telegram_id = ?
        GROUP BY p.player_id
    ''', (telegram_id,)) as cursor:
        row = await cursor.fetchone()
        if not row:
            return None
        player = dict(row)
        player['heroes'] = player['heroes_str'].split(',') if player['heroes_str'] else []
        player['lanes'] = player['lanes_str'].split(',') if player['lanes_str'] else []
        return player

async def get_player_by_name(display_name: str):
    async with DB.execute('''
        SELECT 
            p.*,
            GROUP_CONCAT(DISTINCT h.hero_name) as heroes_str,
            GROUP_CONCAT(DISTINCT l.lane_name) as lanes_str
        FROM players p
        LEFT JOIN heroes h ON p.player_id = h.player_id
        LEFT JOIN lanes l ON p.player_id = l.player_id
        WHERE p.display_name = ? COLLATE NOCASE
        GROUP BY p.player_id
    ''', (display_name,)) as cursor:
        row = await cursor.fetchone()
        if not row:
            return None
        player = dict(row)
        player['heroes'] = player['heroes_str'].split(',') if player['heroes_str'] else []
        player['lanes'] = player['lanes_str'].split(',') if player['lanes_str'] else []
        return player

async def is_name_taken(display_name: str, exclude_tid: int = None):
    if exclude_tid is None:
        async with DB.execute(
            'SELECT 1 FROM players WHERE display_name = ? COLLATE NOCASE',
            (display_name,)
        ) as cursor:
            return await cursor.fetchone() is not None
    else:
        async with DB.execute(
            'SELECT 1 FROM players WHERE display_name = ? COLLATE NOCASE AND telegram_id != ?',
            (display_name, exclude_tid)
        ) as cursor:
            return await cursor.fetchone() is not None

async def save_player_data(telegram_id: int, display_name: str, heroes: list, lanes: list):
    async with DB.execute('''
        INSERT INTO players (telegram_id, display_name, registered_at)
        VALUES (?, ?, ?)
    ''', (telegram_id, display_name, datetime.utcnow().isoformat() + "Z")) as cursor:
        player_id = cursor.lastrowid

    if heroes:
        await DB.executemany(
            'INSERT INTO heroes (player_id, hero_name) VALUES (?, ?)',
            [(player_id, h) for h in heroes]
        )
    if lanes:
        await DB.executemany(
            'INSERT INTO lanes (player_id, lane_name) VALUES (?, ?)',
            [(player_id, l) for l in lanes]
        )
    await DB.commit()
    return player_id

async def update_player_display_name(telegram_id: int, new_name: str):
    await DB.execute('UPDATE players SET display_name = ? WHERE telegram_id = ?', (new_name, telegram_id))
    await DB.commit()
    PROFILE_CACHE.clear()

async def update_player_heroes(telegram_id: int, heroes: list):
    async with DB.execute('SELECT player_id FROM players WHERE telegram_id = ?', (telegram_id,)) as cursor:
        row = await cursor.fetchone()
        if not row:
            return
        player_id = row[0]
    await DB.execute('DELETE FROM heroes WHERE player_id = ?', (player_id,))
    if heroes:
        await DB.executemany('INSERT INTO heroes (player_id, hero_name) VALUES (?, ?)', [(player_id, h) for h in heroes])
    await DB.commit()
    PROFILE_CACHE.pop(player_id, None)

async def update_player_lanes(telegram_id: int, lanes: list):
    async with DB.execute('SELECT player_id FROM players WHERE telegram_id = ?', (telegram_id,)) as cursor:
        row = await cursor.fetchone()
        if not row:
            return
        player_id = row[0]
    await DB.execute('DELETE FROM lanes WHERE player_id = ?', (player_id,))
    if lanes:
        await DB.executemany('INSERT INTO lanes (player_id, lane_name) VALUES (?, ?)', [(player_id, l) for l in lanes])
    await DB.commit()
    PROFILE_CACHE.pop(player_id, None)

async def update_player_visibility(telegram_id: int, visible: bool):
    await DB.execute('UPDATE players SET visible = ? WHERE telegram_id = ?', (int(visible), telegram_id))
    await DB.commit()
    async with DB.execute('SELECT player_id FROM players WHERE telegram_id = ?', (telegram_id,)) as cursor:
        row = await cursor.fetchone()
        if row:
            PROFILE_CACHE.pop(row[0], None)

async def delete_player(telegram_id: int):
    async with DB.execute('SELECT player_id FROM players WHERE telegram_id = ?', (telegram_id,)) as cursor:
        row = await cursor.fetchone()
        if row:
            pid = row[0]
            PROFILE_CACHE.pop(pid, None)
    await DB.execute('DELETE FROM players WHERE telegram_id = ?', (telegram_id,))
    await DB.commit()

async def find_players_by_role(role: str):
    async with DB.execute('''
        SELECT p.player_id, p.display_name, p.elo
        FROM players p
        JOIN lanes l ON p.player_id = l.player_id
        WHERE p.visible = 1 AND l.lane_name = ?
        GROUP BY p.player_id
        ORDER BY p.elo DESC
        LIMIT 10
    ''', (role,)) as cursor:
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]

async def format_profile(player: dict) -> str:
    pid = player['player_id']
    if pid in PROFILE_CACHE:
        return PROFILE_CACHE[pid]

    total = player['wins'] + player['losses']
    wr = f"{round(player['wins']/total*100,1)}%" if total else "0%"
    heroes_str = ", ".join(player['heroes']) if player['heroes'] else "-"
    lanes_str = ", ".join(player['lanes']) if player['lanes'] else "-"

    text = (
        f"🆔 {pid} | 👤 {player['display_name']}\n"
        f"🏆 {player['elo']} | 📊 {wr} ({player['wins']}W/{player['losses']}L)\n"
        f"🎯 {lanes_str}\n"
        f"❤️ {heroes_str}"
    )
    PROFILE_CACHE[pid] = text
    return text
