"""
Password registration and login routes for FarmersMarketplace.

The app factory registers this blueprint and provides the login and index routes.
"""
import os
import sqlite3
from flask import Blueprint, current_app, flash, redirect, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

password_auth_bp = Blueprint("password_auth", __name__)


def _resolve_db_path() -> str:
    for candidate in (
        os.path.join(os.path.dirname(__file__), "marketplace.db"),
        os.path.join(os.path.dirname(__file__), "..", "version2", "marketplace.db"),
        "marketplace.db",
    ):
        if os.path.exists(candidate):
            return os.path.abspath(candidate)
    return os.path.abspath(os.path.join(os.path.dirname(__file__), "marketplace.db"))


def _get_conn() -> sqlite3.Connection:
    db_path = current_app.config.get("DATABASE")
    if not db_path:
        db_path = _resolve_db_path()
    conn = sqlite3.connect(db_path, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            role TEXT NOT NULL DEFAULT 'buyer',
            password_hash TEXT
        )
        """
    )
    cols = {r[1] for r in conn.execute("PRAGMA table_info(users)").fetchall()}
    if "password_hash" not in cols:
        conn.execute("ALTER TABLE users ADD COLUMN password_hash TEXT")
    conn.commit()
    return conn


@password_auth_bp.route("/register-password", methods=["POST"])
def register_password():
    username = request.form.get("username", "").strip()
    role = request.form.get("role", "buyer").strip().lower()
    password = request.form.get("password", "")

    if not username or len(username) > 40 or len(password) < 6:
        flash(
            "Username is required (40 characters maximum) and password must be at least 6 characters.",
            "error",
        )
        return redirect(url_for("login"))
    if role not in ("buyer", "farmer"):
        flash("Choose either a buyer or farmer account.", "error")
        return redirect(url_for("login"))

    pw_hash = generate_password_hash(password)
    conn = _get_conn()
    try:
        cur = conn.execute(
            "INSERT INTO users (username, role, password_hash) VALUES (?, ?, ?)",
            (username, role, pw_hash),
        )
        conn.commit()
        session.clear()
        session["user_id"] = cur.lastrowid
        session["username"] = username
        session["role"] = role
        flash(f"Account '{username}' created! Signed in with password.", "success")
        return redirect(url_for("index"))
    except sqlite3.IntegrityError:
        flash("That username is already taken. Try logging in or choose another name.", "error")
        return redirect(url_for("login"))
    finally:
        conn.close()


@password_auth_bp.route("/login-password", methods=["POST"])
def login_password():
    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")

    if not username or not password:
        flash("Please enter both your username and password.", "error")
        return redirect(url_for("login"))

    conn = _get_conn()
    try:
        user = conn.execute(
            """
            SELECT id, username, role, password_hash
            FROM users WHERE username = ? COLLATE NOCASE
            """,
            (username,),
        ).fetchone()
    finally:
        conn.close()

    if not user or not user["password_hash"] or not check_password_hash(user["password_hash"], password):
        flash(
            "Invalid username or password.",
            "error",
        )
        return redirect(url_for("login"))

    session.clear()
    session["user_id"] = user["id"]
    session["username"] = user["username"]
    session["role"] = user["role"]
    flash(f"Welcome back, {user['username']}!", "success")
    return redirect(url_for("index"))
