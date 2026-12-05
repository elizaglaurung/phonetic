# -*- coding: utf-8 -*-
"""Точка входа: собираем приложение из маршрутов и middleware."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.sessions import SessionMiddleware

from . import config
from .db import init_db
from .deps import render
from .routes_admin import router as admin_router
from .routes_auth import router as auth_router
from .routes_public import router as public_router

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger("phonetics")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    if config.SECRET_KEY.startswith("dev-insecure"):
        logger.warning(
            "APP_SECRET_KEY не задан: используется небезопасное значение по умолчанию. "
            "Перед публикацией создайте .env (см. .env.example)."
        )
    yield


app = FastAPI(
    title=config.APP_NAME,
    description="Фонетический разбор русских слов",
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)

app.add_middleware(
    SessionMiddleware,
    secret_key=config.SECRET_KEY,
    session_cookie="phonetics_session",
    max_age=14 * 24 * 60 * 60,
    same_site="lax",
    https_only=config.COOKIE_SECURE,
)

app.mount(
    "/static",
    StaticFiles(directory=str(config.BASE_DIR / "app" / "static")),
    name="static",
)

app.include_router(public_router)
app.include_router(auth_router)
app.include_router(admin_router)


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    if exc.status_code == 404:
        return render(
            request,
            "error.html",
            status_code=404,
            title="Страница не найдена",
            message="Такой страницы нет. Возможно, ссылка устарела.",
        )
    return render(
        request,
        "error.html",
        status_code=exc.status_code,
        title="Ошибка",
        message=str(exc.detail),
    )


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return HTMLResponse(status_code=204)
