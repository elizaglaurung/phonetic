# -*- coding: utf-8 -*-
"""Настройки приложения.

Значения читаются из переменных окружения, а при их отсутствии — из файла .env
в корне проекта. Секреты в коде не храним: на сервере они задаются в .env.
"""
from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = BASE_DIR / ".env"


def _load_env(path: Path) -> None:
    """Минимальный загрузчик .env (без внешних зависимостей)."""
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_env(ENV_FILE)


def _flag(name: str, default: str = "0") -> bool:
    return os.getenv(name, default).strip().lower() in {"1", "true", "yes", "on"}


APP_NAME = os.getenv("APP_NAME", "ФоноСайт")

_db_value = Path(os.getenv("APP_DB_PATH", "data/app.db"))
DB_PATH = _db_value if _db_value.is_absolute() else (BASE_DIR / _db_value)

SECRET_KEY = os.getenv("APP_SECRET_KEY", "dev-insecure-secret-change-me")
ALLOW_ANONYMOUS = _flag("APP_ALLOW_ANONYMOUS")
COOKIE_SECURE = _flag("APP_COOKIE_SECURE")

PER_PAGE = int(os.getenv("APP_PER_PAGE", "20"))
MAX_WORD_LENGTH = int(os.getenv("APP_MAX_WORD_LENGTH", "30"))
