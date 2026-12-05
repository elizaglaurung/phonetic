# -*- coding: utf-8 -*-
"""Пароли, CSRF-защита и безопасные редиректы."""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets

from fastapi import Request

ALGORITHM = "pbkdf2_sha256"
ITERATIONS = 260_000


def hash_password(password: str) -> str:
    """Возвращает строку вида pbkdf2_sha256$итерации$соль$хеш."""
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, ITERATIONS)
    return "$".join(
        [
            ALGORITHM,
            str(ITERATIONS),
            base64.b64encode(salt).decode("ascii"),
            base64.b64encode(digest).decode("ascii"),
        ]
    )


def verify_password(password: str, stored: str) -> bool:
    try:
        algorithm, iterations, salt_b64, digest_b64 = stored.split("$")
        if algorithm != ALGORITHM:
            return False
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(digest_b64)
        actual = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt, int(iterations)
        )
        return hmac.compare_digest(expected, actual)
    except (ValueError, TypeError):
        return False


def password_problem(password: str) -> str | None:
    """Проверка пароля. Возвращает текст ошибки или None."""
    if len(password) < 8:
        return "Пароль должен содержать не меньше 8 символов."
    if password.isdigit():
        return "Пароль не должен состоять только из цифр."
    return None


def ensure_csrf(request: Request) -> str:
    """CSRF-токен текущей сессии (создаётся при первом обращении)."""
    token = request.session.get("csrf")
    if not token:
        token = secrets.token_urlsafe(32)
        request.session["csrf"] = token
    return token


def check_csrf(request: Request, token: str | None) -> bool:
    expected = request.session.get("csrf")
    if not expected or not token:
        return False
    return hmac.compare_digest(str(expected), str(token))


def sign_in(request: Request, user_id: int) -> None:
    """Новая сессия после входа: старые данные (включая CSRF) сбрасываются."""
    request.session.clear()
    request.session["uid"] = int(user_id)
    request.session["csrf"] = secrets.token_urlsafe(32)


def sign_out(request: Request) -> None:
    request.session.clear()


def safe_redirect(target: str | None, default: str = "/") -> str:
    """Разрешаем только локальные пути, чтобы не открыть open redirect."""
    if not target:
        return default
    if not target.startswith("/") or target.startswith("//"):
        return default
    if "\\" in target or ":" in target:
        return default
    return target
