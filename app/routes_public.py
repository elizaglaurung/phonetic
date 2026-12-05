# -*- coding: utf-8 -*-
"""Публичные страницы: разбор слова и история пользователя."""
from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from starlette.concurrency import run_in_threadpool

from . import config
from .db import db
from .deps import current_user, page_number, render
from .phonetics import PhoneticsError, StressRequired, analyze
from .repositories import add_request, list_requests
from .security import check_csrf

router = APIRouter()


def _history(conn, user_id: int, limit: int = 5) -> list[dict]:
    return list_requests(conn, user_id=user_id, page=1, per_page=limit)["items"]


@router.get("/", response_class=HTMLResponse)
def index(request: Request):
    user = current_user(request)
    history: list[dict] = []
    if user:
        with db() as conn:
            history = _history(conn, user["id"])
    return render(request, "index.html", result=None, word="", history=history)


@router.post("/analyze", response_class=HTMLResponse)
async def analyze_word(request: Request):
    user = current_user(request)
    if user is None and not config.ALLOW_ANONYMOUS:
        return RedirectResponse("/login?next=/", status_code=303)

    form = await request.form()
    if not check_csrf(request, form.get("csrf")):
        return render(
            request,
            "error.html",
            status_code=400,
            title="Форма устарела",
            message="Обновите страницу и отправьте слово ещё раз.",
        )

    word = str(form.get("word", "")).strip()
    raw_stress = str(form.get("stress", "")).strip()
    stress = int(raw_stress) if raw_stress.isdigit() else None

    history: list[dict] = []
    if user:
        with db() as conn:
            history = _history(conn, user["id"])

    try:
        # разбор может быть тяжёлым — уводим его из event loop
        result = await run_in_threadpool(analyze, word, stress)
    except StressRequired as error:
        return render(
            request,
            "index.html",
            result=None,
            word=word,
            error=str(error),
            stress_options=error.options,
            stress_selected=stress,
            history=history,
        )
    except PhoneticsError as error:
        return render(
            request,
            "index.html",
            result=None,
            word=word,
            error=str(error),
            stress_options=[],
            stress_selected=stress,
            history=history,
        )

    with db() as conn:
        add_request(
            conn,
            user_id=user["id"] if user else None,
            word=result["word"],
            transcription=result["transcription"],
            ip=request.client.host if request.client else None,
        )
        history = _history(conn, user["id"]) if user else []

    return render(request, "index.html", result=result, word=result["word"], history=history)


@router.get("/history", response_class=HTMLResponse)
def history_page(request: Request):
    user = current_user(request)
    if user is None:
        return RedirectResponse("/login?next=/history", status_code=303)

    page = page_number(request)
    with db() as conn:
        data = list_requests(conn, user_id=user["id"], page=page, per_page=config.PER_PAGE)

    return render(
        request,
        "history.html",
        page=page,
        pages=data["pages"],
        total=data["total"],
        items=data["items"],
    )


@router.get("/health")
def health() -> JSONResponse:
    return JSONResponse({"status": "ok"})
