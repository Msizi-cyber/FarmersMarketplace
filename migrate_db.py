"""
Run this script once inside your FarmersMarketplace/FarmersMarketplace folder
to safely add password support (password_hash column) to your existing SQLite database
without losing any existing users, products, or passkey credentials.
"""
import os
import sqlite3

POSSIBLE_DB_PATHS = [
    os.path.join("instance", "marketplace.db"),
    os.path.join("web", "marketplace.db"),
    os.path.join("version2", "marketplace.db"),
    "marketplace.db",
]


def add_password_column(db_path: str) -> bool:
    if not os.path.exists(db_path):
        return False

    conn = sqlite3.connect(db_path)
    try:
        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        if "users" not in tables:
            print(f"[SKIP] {db_path}: 'users' table not found yet.")
            return False

        cols = {
            row[1]
            for row in conn.execute("PRAGMA table_info(users)").fetchall()
        }
        if "password_hash" in cols:
            print(f"[OK]   {db_path}: 'password_hash' column already exists.")
        else:
            conn.execute("ALTER TABLE users ADD COLUMN password_hash TEXT")
            conn.commit()
            print(f"[DONE] {db_path}: Added 'password_hash' column to 'users'.")
        return True
    finally:
        conn.close()


if __name__ == "__main__":
    updated_any = False
    for path in POSSIBLE_DB_PATHS:
        if add_password_column(path):
            updated_any = True

    if not updated_any:
        print(
            "No existing SQLite database with a 'users' table was found yet.\n"
            "When you start web/app.py, the updated schema will create 'password_hash' automatically."
        )
