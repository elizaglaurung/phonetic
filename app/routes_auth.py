# -*- coding: utf-8 -*-
"""Регистрация, вход, выход и страница аккаунта."""
from __future__ import annotations

import re
import sqlite3

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from .db import db, now_iso
from .deps import current_user, flash, render
from .repositories import (
    create_user,
    get_user_by_email,
    update_user,
)
from .security import (
    check_csrf,
    hash_password,
    password_problem,
    safe_redirect,
    sign_in,
    sign_out,
    verify_password,
)

router = APIRouter()

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]{2,}$")


@router.get("/register", response_class=HTMLResponse)
def register_form(request: Request):
    if current_user(request):
        return RedirectResponse("/", status_code=303)
    return render(request, "register.html", name="", email="")


@router.post("/register", response_class=HTMLResponse)
async def register(request: Request):
    if current_user(request):
        return RedirectResponse("/", status_code=303)

    form = await request.form()
    if not check_csrf(request, form.get("csrf")):
        return render(
            request,
            "error.html",
            status_code=400,
            title="Форма устарела",
            message="Обновите страницу и попробуйте снова.",
        )

    name = str(form.get("name", "")).strip()
    email = str(form.get("email", "")).strip().lower()
    password = str(form.get("password", ""))
    password2 = str(form.get("password2", ""))

    error = None
    if not 2 <= len(name) <= 60:
        error = "Имя должно быть от 2 до 60 символов."
    elif not EMAIL_RE.match(email):
        error = "Введите корректный адрес электронной почты."
    elif password_problem(password):
        error = password_problem(password)
    elif password != password2:
        error = "Пароли не совпадают."

    if error is None:
        try:
            with db() as conn:
                if get_user_by_email(conn, email):
                    error = "Пользователь с таким email уже зарегистрирован."
                else:
                    user_id = create_user(
                        conn,
                        email=email,
                        name=name,
                        password_hash=hash_password(password),
                    )
        except sqlite3.IntegrityError:
            error = "Пользователь с таким email уже зарегистрирован."

    if error is not None:
        return render(
            request, "register.html", status_code=400, name=name, email=email, error=error
        )

    sign_in(request, user_id)
    flash(request, "Аккаунт создан. Добро пожаловать!")
    return RedirectResponse("/", status_code=303)


@router.get("/login", response_class=HTMLResponse)
def login_form(request: Request):
    if current_user(request):
        return RedirectResponse("/", status_code=303)
    return render(
        request,
        "login.html",
        email="",
        next_url=safe_redirect(request.query_params.get("next")),
    )


@router.post("/login", response_class=HTMLResponse)
async def login(request: Request):
    form = await request.form()
    if not check_csrf(request, form.get("csrf")):
        return render(
            request,
            "error.html",
            status_code=400,
            title="Форма устарела",
            message="Обновите страницу и попробуйте снова.",
        )

    email = str(form.get("email", "")).strip().lower()
    password = str(form.get("password", ""))
    next_url = safe_redirect(str(form.get("next", "")))

    with db() as conn:
        user = get_user_by_email(conn, email)

    if user is None or not verify_password(password, user["password_hash"]):
        return render(
            request,
            "login.html",
            status_code=400,
            email=email,
            next_url=next_url,
            error="Неверный email или пароль.",
        )
    if not user["is_active"]:
        return render(
            request,
            "login.html",
            status_code=403,
            email=email,
            next_url=next_url,
            error="Аккаунт заблокирован. Обратитесь к администратору.",
        )

    with db() as conn:
        update_user(conn, user["id"], last_login_at=now_iso())

    sign_in(request, user["id"])
    flash(request, f"С возвращением, {user['name']}!")
    return RedirectResponse(next_url, status_code=303)


@router.post("/logout")
async def logout(request: Request):
    form = await request.form()
    if check_csrf(request, form.get("csrf")):
        sign_out(request)
    return RedirectResponse("/", status_code=303)


@router.get("/account", response_class=HTMLResponse)
def account(request: Request):
    user = current_user(request)
    if user is None:
        return RedirectResponse("/login?next=/account", status_code=303)
    return render(request, "account.html")


@router.post("/account/password", response_class=HTMLResponse)
async def change_password(request: Request):
    user = current_user(request)
    if user is None:
        return RedirectResponse("/login?next=/account", status_code=303)

    form = await request.form()
    if not check_csrf(request, form.get("csrf")):
        return render(
            request,
            "error.html",
            status_code=400,
            title="Форма устарела",
            message="Обновите страницу и попробуйте снова.",
        )

    current = str(form.get("current_password", ""))
    new = str(form.get("new_password", ""))
    new2 = str(form.get("new_password2", ""))

    error = None
    if not verify_password(current, user["password_hash"]):
        error = "Текущий пароль указан неверно."
    elif password_problem(new):
        error = password_problem(new)
    elif new != new2:
        error = "Новые пароли не совпадают."

    if error:
        return render(request, "account.html", status_code=400, error=error)

    with db() as conn:
        update_user(conn, user["id"], password_hash=hash_password(new))

    flash(request, "Пароль изменён.")
    return RedirectResponse("/account", status_code=303)
