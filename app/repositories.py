# -*- coding: utf-8 -*-
"""Запросы к базе данных.

Вся работа с SQL собрана здесь, чтобы маршруты (routes_*.py) занимались
только HTML и проверками, а не текстом запросов.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from math import ceil

from .db import now_iso


def _like(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _row(row: sqlite3.Row | None) -> dict | None:
    return dict(row) if row is not None else None


# --------------------------------------------------------------------- users

def get_user(conn: sqlite3.Connection, user_id: int) -> dict | None:
    return _row(conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone())


def get_user_by_email(conn: sqlite3.Connection, email: str) -> dict | None:
    return _row(
        conn.execute(
            "SELECT * FROM users WHERE email = ? COLLATE NOCASE", (email.strip(),)
        ).fetchone()
    )


def create_user(
    conn: sqlite3.Connection,
    *,
    email: str,
    name: str,
    password_hash: str,
    role: str = "user",
    is_active: bool = True,
) -> int:
    cur = conn.execute(
        """INSERT INTO users (email, name, password_hash, role, is_active, created_at)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (email.strip(), name.strip(), password_hash, role, int(is_active), now_iso()),
    )
    return int(cur.lastrowid)


def update_user(conn: sqlite3.Connection, user_id: int, **fields) -> None:
    allowed = {"email", "name", "role", "is_active", "password_hash", "last_login_at"}
    data = {k: v for k, v in fields.items() if k in allowed}
    if not data:
        return
    assignments = ", ".join(f"{key} = ?" for key in data)
    conn.execute(
        f"UPDATE users SET {assignments} WHERE id = ?", (*data.values(), user_id)
    )


def delete_user(conn: sqlite3.Connection, user_id: int) -> None:
    conn.execute("DELETE FROM users WHERE id = ?", (user_id,))


def list_users(
    conn: sqlite3.Connection, *, q: str = "", page: int = 1, per_page: int = 20
) -> dict:
    where, params = "", []
    if q.strip():
        where = "WHERE (email LIKE ? ESCAPE '\\' OR name LIKE ? ESCAPE '\\')"
        params = [_like(q.strip()), _like(q.strip())]

    total = conn.execute(f"SELECT COUNT(*) AS n FROM users {where}", params).fetchone()["n"]
    offset = (page - 1) * per_page
    items = conn.execute(
        f"SELECT * FROM users {where} ORDER BY id DESC LIMIT ? OFFSET ?",
        (*params, per_page, offset),
    ).fetchall()
    return {
        "items": [dict(row) for row in items],
        "total": total,
        "page": page,
        "pages": max(1, ceil(total / per_page)) if total else 1,
    }


def count_admins(conn: sqlite3.Connection, exclude_id: int | None = None) -> int:
    sql = "SELECT COUNT(*) AS n FROM users WHERE role = 'admin' AND is_active = 1"
    params: tuple = ()
    if exclude_id is not None:
        sql += " AND id <> ?"
        params = (exclude_id,)
    return int(conn.execute(sql, params).fetchone()["n"])


# ------------------------------------------------------------------ requests

def add_request(
    conn: sqlite3.Connection,
    *,
    user_id: int | None,
    word: str,
    transcription: str,
    ip: str | None,
) -> None:
    conn.execute(
        """INSERT INTO requests (user_id, word, transcription, ip, created_at)
           VALUES (?, ?, ?, ?, ?)""",
        (user_id, word, transcription, ip, now_iso()),
    )


def list_requests(
    conn: sqlite3.Connection,
    *,
    q: str = "",
    user_id: int | None = None,
    page: int = 1,
    per_page: int = 20,
) -> dict:
    where, params = [], []
    if user_id is not None:
        where.append("r.user_id = ?")
        params.append(user_id)
    if q.strip():
        where.append("(r.word LIKE ? ESCAPE '\\' OR u.email LIKE ? ESCAPE '\\')")
        params.extend([_like(q.strip()), _like(q.strip())])
    clause = ("WHERE " + " AND ".join(where)) if where else ""

    join = "LEFT JOIN users u ON u.id = r.user_id"
    total = conn.execute(
        f"SELECT COUNT(*) AS n FROM requests r {join} {clause}", params
    ).fetchone()["n"]
    offset = (page - 1) * per_page
    items = conn.execute(
        f"""SELECT r.*, u.email AS user_email, u.name AS user_name
            FROM requests r {join} {clause}
            ORDER BY r.id DESC LIMIT ? OFFSET ?""",
        (*params, per_page, offset),
    ).fetchall()
    return {
        "items": [dict(row) for row in items],
        "total": total,
        "page": page,
        "pages": max(1, ceil(total / per_page)) if total else 1,
    }


def stats(conn: sqlite3.Connection) -> dict:
    start_of_day = (
        datetime.now(timezone.utc)
        .replace(hour=0, minute=0, second=0, microsecond=0)
        .isoformat()
    )
    one = lambda sql, params=(): int(conn.execute(sql, params).fetchone()["n"])  # noqa: E731
    return {
        "users_total": one("SELECT COUNT(*) AS n FROM users"),
        "users_active": one("SELECT COUNT(*) AS n FROM users WHERE is_active = 1"),
        "users_blocked": one("SELECT COUNT(*) AS n FROM users WHERE is_active = 0"),
        "admins": one("SELECT COUNT(*) AS n FROM users WHERE role = 'admin'"),
        "requests_total": one("SELECT COUNT(*) AS n FROM requests"),
        "requests_today": one(
            "SELECT COUNT(*) AS n FROM requests WHERE created_at >= ?", (start_of_day,)
        ),
    }


def recent_users(conn: sqlite3.Connection, limit: int = 5) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM users ORDER BY id DESC LIMIT ?", (limit,)
    ).fetchall()
    return [dict(row) for row in rows]


def recent_requests(conn: sqlite3.Connection, limit: int = 8) -> list[dict]:
    rows = conn.execute(
        """SELECT r.*, u.email AS user_email
           FROM requests r LEFT JOIN users u ON u.id = r.user_id
           ORDER BY r.id DESC LIMIT ?""",
        (limit,),
    ).fetchall()
    return [dict(row) for row in rows]
