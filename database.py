import sqlite3
import os
import json
from pathlib import Path

DB_FILE = "cloud_bot.db"
CONFIG_FILE = "bot_config.json"


def get_connection():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_connection()
    c = conn.cursor()

    # Bot config
    c.execute("""
        CREATE TABLE IF NOT EXISTS config (
            key TEXT PRIMARY KEY,
            value TEXT
        )
    """)

    # Registered users
    c.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            phone TEXT,
            username TEXT DEFAULT '',
            first_name TEXT DEFAULT '',
            last_name TEXT DEFAULT '',
            joined_date TEXT DEFAULT (datetime('now')),
            is_banned INTEGER DEFAULT 0,
            storage_used_bytes INTEGER DEFAULT 0,
            storage_limit_bytes INTEGER DEFAULT ?,
            plan_id INTEGER DEFAULT 0,
            plan_expiry TEXT,
            password TEXT DEFAULT ''
        )
    """, (100 * 1024 * 1024,))  # default 100 MB

    # Admin users
    c.execute("""
        CREATE TABLE IF NOT EXISTS admins (
            user_id INTEGER PRIMARY KEY,
            added_by INTEGER,
            added_date TEXT DEFAULT (datetime('now'))
        )
    """)

    # Storage plans
    c.execute("""
        CREATE TABLE IF NOT EXISTS plans (
            plan_id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            storage_bytes INTEGER NOT NULL,
            price REAL NOT NULL,
            duration_days INTEGER NOT NULL,
            is_active INTEGER DEFAULT 1
        )
    """)

    # Force-join channels
    c.execute("""
        CREATE TABLE IF NOT EXISTS channels (
            channel_id TEXT PRIMARY KEY,
            channel_username TEXT,
            title TEXT DEFAULT '',
            added_date TEXT DEFAULT (datetime('now'))
        )
    """)

    # User files (the actual cloud storage data)
    c.execute("""
        CREATE TABLE IF NOT EXISTS files (
            file_id TEXT PRIMARY KEY,
            file_unique_id TEXT,
            file_name TEXT,
            file_size INTEGER DEFAULT 0,
            user_id INTEGER,
            message_id INTEGER,
            chat_id INTEGER,
            uploaded_at TEXT DEFAULT (datetime('now')),
            folder_path TEXT DEFAULT '/',
            mime_type TEXT DEFAULT ''
        )
    """)

    # Insert default plans if none exist
    c.execute("SELECT COUNT(*) FROM plans")
    if c.fetchone()[0] == 0:
        default_plans = [
            ("Basic", 1073741824, 5.0, 30),       # 1 GB, $5, 30 days
            ("Standard", 5368709120, 15.0, 30),    # 5 GB, $15, 30 days
            ("Premium", 10737418240, 30.0, 30),    # 10 GB, $30, 30 days
            ("Ultimate", 1099511627776, 100.0, 365),  # 1 TB, $100, 1 year
        ]
        for name, storage, price, days in default_plans:
            c.execute(
                "INSERT INTO plans (name, storage_bytes, price, duration_days) VALUES (?, ?, ?, ?)",
                (name, storage, price, days)
            )

    conn.commit()
    conn.close()


# ---------- Config helpers ----------

def load_config():
    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE) as f:
            return json.load(f)
    return {"owner_id": None, "setup_complete": False, "admin_password": None}


def save_config(cfg):
    with open(CONFIG_FILE, "w") as f:
        json.dump(cfg, f, indent=2)


# ---------- User helpers ----------

def register_user(user_id, phone, username="", first_name="", last_name=""):
    conn = get_connection()
    c = conn.cursor()
    c.execute(
        """INSERT OR IGNORE INTO users 
           (user_id, phone, username, first_name, last_name) 
           VALUES (?, ?, ?, ?, ?)""",
        (user_id, phone, username, first_name, last_name)
    )
    conn.commit()
    conn.close()


def user_exists(user_id):
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT user_id FROM users WHERE user_id = ?", (user_id,))
    exists = c.fetchone() is not None
    conn.close()
    return exists


def get_user(user_id):
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
    row = c.fetchone()
    conn.close()
    return dict(row) if row else None


def update_user(user_id, **kwargs):
    conn = get_connection()
    c = conn.cursor()
    sets = []
    values = []
    for k, v in kwargs.items():
        sets.append(f"{k} = ?")
        values.append(v)
    values.append(user_id)
    c.execute(f"UPDATE users SET {', '.join(sets)} WHERE user_id = ?", values)
    conn.commit()
    conn.close()


def is_banned(user_id):
    user = get_user(user_id)
    return user and user["is_banned"] == 1


# ---------- Admin helpers ----------

def is_admin(user_id):
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT user_id FROM admins WHERE user_id = ?", (user_id,))
    row = c.fetchone()
    conn.close()
    return row is not None


def add_admin(user_id, added_by):
    conn = get_connection()
    c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO admins (user_id, added_by) VALUES (?, ?)", (user_id, added_by))
    conn.commit()
    conn.close()


def remove_admin(user_id):
    conn = get_connection()
    c = conn.cursor()
    c.execute("DELETE FROM admins WHERE user_id = ?", (user_id,))
    conn.commit()
    conn.close()


def get_all_admins():
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT * FROM admins")
    rows = c.fetchall()
    conn.close()
    return [dict(r) for r in rows]


# ---------- Plan helpers ----------

def get_plans():
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT * FROM plans WHERE is_active = 1 ORDER BY storage_bytes ASC")
    rows = c.fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_plan(plan_id):
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT * FROM plans WHERE plan_id = ?", (plan_id,))
    row = c.fetchone()
    conn.close()
    return dict(row) if row else None


def add_plan(name, storage_bytes, price, duration_days):
    conn = get_connection()
    c = conn.cursor()
    c.execute(
        "INSERT INTO plans (name, storage_bytes, price, duration_days) VALUES (?, ?, ?, ?)",
        (name, storage_bytes, price, duration_days)
    )
    conn.commit()
    conn.close()


def delete_plan(plan_id):
    conn = get_connection()
    c = conn.cursor()
    c.execute("DELETE FROM plans WHERE plan_id = ?", (plan_id,))
    conn.commit()
    conn.close()


# ---------- Channel helpers ----------

def add_channel(channel_id, channel_username, title=""):
    conn = get_connection()
    c = conn.cursor()
    c.execute(
        "INSERT OR IGNORE INTO channels (channel_id, channel_username, title) VALUES (?, ?, ?)",
        (str(channel_id), channel_username, title)
    )
    conn.commit()
    conn.close()


def remove_channel(channel_id):
    conn = get_connection()
    c = conn.cursor()
    c.execute("DELETE FROM channels WHERE channel_id = ?", (str(channel_id),))
    conn.commit()
    conn.close()


def get_channels():
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT * FROM channels")
    rows = c.fetchall()
    conn.close()
    return [dict(r) for r in rows]


# ---------- File storage helpers ----------

def add_file(file_id, file_unique_id, file_name, file_size, user_id, message_id, chat_id, folder="/", mime=""):
    conn = get_connection()
    c = conn.cursor()
    c.execute(
        """INSERT INTO files 
           (file_id, file_unique_id, file_name, file_size, user_id, message_id, chat_id, folder_path, mime_type) 
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (file_id, file_unique_id, file_name, file_size, user_id, message_id, chat_id, folder, mime)
    )
    # Update user's storage used
    c.execute("UPDATE users SET storage_used_bytes = storage_used_bytes + ? WHERE user_id = ?",
              (file_size, user_id))
    conn.commit()
    conn.close()


def delete_file(file_id, user_id):
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT file_size FROM files WHERE file_id = ? AND user_id = ?", (file_id, user_id))
    row = c.fetchone()
    if row:
        size = row["file_size"]
        c.execute("DELETE FROM files WHERE file_id = ? AND user_id = ?", (file_id, user_id))
        c.execute("UPDATE users SET storage_used_bytes = MAX(0, storage_used_bytes - ?) WHERE user_id = ?",
                  (size, user_id))
        conn.commit()
        conn.close()
        return True
    conn.close()
    return False


def get_user_files(user_id, folder="/"):
    conn = get_connection()
    c = conn.cursor()
    if folder == "/":
        c.execute(
            "SELECT * FROM files WHERE user_id = ? AND folder_path = '/' ORDER BY uploaded_at DESC",
            (user_id,)
        )
    else:
        c.execute(
            "SELECT * FROM files WHERE user_id = ? AND folder_path = ? ORDER BY uploaded_at DESC",
            (user_id, folder)
        )
    rows = c.fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_all_user_files(user_id):
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT * FROM files WHERE user_id = ? ORDER BY folder_path, file_name", (user_id,))
    rows = c.fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_file(file_id):
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT * FROM files WHERE file_id = ?", (file_id,))
    row = c.fetchone()
    conn.close()
    return dict(row) if row else None


def get_user_folders(user_id):
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT DISTINCT folder_path FROM files WHERE user_id = ? ORDER BY folder_path", (user_id,))
    rows = c.fetchall()
    conn.close()
    return [r["folder_path"] for r in rows]


def format_bytes(size):
    """Format bytes to human-readable string."""
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if size < 1024:
            return f"{size:.2f} {unit}"
        size /= 1024
    return f"{size:.2f} PB"
