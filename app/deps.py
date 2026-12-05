# -*- coding: utf-8 -*-
"""Общие помощники для маршрутов: текущий пользователь, рендер, flash-сообщения."""
from __future__ import annotations

from datetime import datetime
from urllib.parse import quote

from fastapi import Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from . import config
from .db import db
from .repositories import get_user
from .security import ensure_csrf

templates = Jinja2Templates(directory=str(config.BASE_DIR / "app" / "templates"))


def format_dt(value: str | None, fmt: str = "%d.%m.%Y %H:%M") -> str:
    if not value:
        return "—"
    try:
        moment = datetime.fromisoformat(value)
        if moment.tzinfo is not None:
            moment = moment.astimezone()
        return moment.strftime(fmt)
    except ValueError:
        return value


templates.env.filters["dt"] = format_dt
templates.env.globals["app_name"] = config.APP_NAME
templates.env.globals["allow_anonymous"] = config.ALLOW_ANONYMOUS
templates.env.globals["current_year"] = datetime.now().year


def page_number(request: Request, key: str = "page") -> int:
    try:
        return max(1, int(request.query_params.get(key, "1")))
    except (TypeError, ValueError):
        return 1


def current_user(request: Request) -> dict | None:
    user_id = request.session.get("uid")
    if not user_id:
        return None
    with db() as conn:
        user = get_user(conn, int(user_id))
    if user is None or not user["is_active"]:
        # пользователя удалили или заблокировали — сессию закрываем
        request.session.clear()
        return None
    return user


def flash(request: Request, message: str, category: str = "success") -> None:
    request.session.setdefault("_flash", []).append([category, message])


def pop_flash(request: Request) -> list[list[str]]:
    return request.session.pop("_flash", [])


def render(
    request: Request,
    template: str,
    status_code: int = 200,
    **context,
):
    context.setdefault("user", current_user(request))
    context.setdefault("csrf_token", ensure_csrf(request))
    context.setdefault("flash", pop_flash(request))
    context.setdefault("stress_options", [])
    context.setdefault("stress_selected", None)
    context.setdefault("max_word_length", config.MAX_WORD_LENGTH)
    return templates.TemplateResponse(
        request=request,
        name=template,
        context=context,
        status_code=status_code,
    )


def require_admin(request: Request):
    """Возвращает (user, None) для админа или (None, готовый ответ-отказ)."""
    user = current_user(request)
    if user is None:
        target = quote(request.url.path, safe="/")
        return None, RedirectResponse(f"/login?next={target}", status_code=303)
    if user["role"] != "admin":
        return None, render(
            request,
            "error.html",
            status_code=403,
            title="Доступ запрещён",
            message="Эта страница доступна только администраторам.",
        )
    return user, None
