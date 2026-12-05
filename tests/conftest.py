# -*- coding: utf-8 -*-
"""Общая настройка тестов: отдельная база и администратор."""
import os
import sqlite3
from pathlib import Path

# Отдельная папка для тестовой базы. Создаём её обычным mkdir:
# временные папки, созданные tempfile.mkdtemp, в некоторых песочницах
# оказываются недоступны для SQLite.
TEST_DIR = Path(__file__).resolve().parent / ".data"
TEST_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = TEST_DIR / "test.db"

if DB_PATH.exists():
    try:
        with sqlite3.connect(DB_PATH) as conn:
            conn.executescript(
                "DROP TABLE IF EXISTS requests; DROP TABLE IF EXISTS users;"
            )
    except sqlite3.Error:
        pass

os.environ["APP_DB_PATH"] = str(DB_PATH)
os.environ["APP_SECRET_KEY"] = "test-secret-key-not-for-production"
os.environ["APP_ALLOW_ANONYMOUS"] = "0"
os.environ["APP_COOKIE_SECURE"] = "0"

import pytest  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def prepared_db():
    from app.db import db, init_db
    from app.repositories import create_user, get_user_by_email
    from app.security import hash_password

    init_db()
    with db() as conn:
        if get_user_by_email(conn, "admin@test.local") is None:
            create_user(
                conn,
                email="admin@test.local",
                name="Администратор",
                password_hash=hash_password("AdminPass123"),
                role="admin",
            )
    yield


@pytest.fixture()
def client():
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as test_client:
        yield test_client
