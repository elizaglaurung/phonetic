# -*- coding: utf-8 -*-
"""Админ-панель: пользователи и журнал разборов."""
from __future__ import annotations

import re
import sqlite3

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from . import config
from .db import db
from .deps import flash, page_number, render, require_admin
from .repositories import (
    count_admins,
    create_user,
    delete_user,
    get_user,
    list_requests,
    list_users,
    recent_requests,
    recent_users,
    stats,
    update_user,
)
from .security import check_csrf, hash_password, password_problem

router = APIRouter(prefix="/admin")

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]{2,}$")


def _not_found(request: Request):
    return render(
        request,
        "error.html",
        status_code=404,
        title="Пользователь не найден",
        message="Возможно, запись уже удалена.",
    )


def _last_admin_problem(conn, target: dict) -> str | None:
    """Нельзя оставить сайт без активного администратора."""
    if target["role"] != "admin" or not target["is_active"]:
        return None
    if count_admins(conn, exclude_id=target["id"]) == 0:
        return "Это единственный активный администратор — сначала назначьте другого."
    return None


@router.get("", response_class=HTMLResponse)
def dashboard(request: Request):
    admin, denied = require_admin(request)
    if denied:
        return denied
    with db() as conn:
        data = stats(conn)
        users = recent_users(conn, limit=5)
        requests = recent_requests(conn, limit=8)
    return render(
        request, "admin/dashboard.html", stats=data, recent_users=users, recent_requests=requests
    )


@router.get("/users", response_class=HTMLResponse)
def users(request: Request):
    admin, denied = require_admin(request)
    if denied:
        return denied

    q = str(request.query_params.get("q", "")).strip()
    page = page_number(request)
    with db() as conn:
        data = list_users(conn, q=q, page=page, per_page=config.PER_PAGE)

    return render(
        request,
        "admin/users.html",
        q=q,
        page=data["page"],
        pages=data["pages"],
        total=data["total"],
        items=data["items"],
        me=admin,
    )


@router.get("/users/new", response_class=HTMLResponse)
def new_user_form(request: Request):
    admin, denied = require_admin(request)
    if denied:
        return denied
    return render(
        request,
        "admin/user_form.html",
        target=None,
        form_action="/admin/users/new",
        is_new=True,
    )


@router.post("/users/new", response_class=HTMLResponse)
async def new_user(request: Request):
    admin, denied = require_admin(request)
    if denied:
        return denied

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
    role = str(form.get("role", "user"))
    password = str(form.get("password", ""))
    is_active = form.get("is_active") == "on"

    target = {"name": name, "email": email, "role": role, "is_active": is_active, "id": None}
    error = None
    if not 2 <= len(name) <= 60:
        error = "Имя должно быть от 2 до 60 символов."
    elif not EMAIL_RE.match(email):
        error = "Введите корректный email."
    elif role not in {"user", "admin"}:
        error = "Неизвестная роль."
    elif password_problem(password):
        error = password_problem(password)

    if error is None:
        try:
            with db() as conn:
                create_user(
                    conn,
                    email=email,
                    name=name,
                    password_hash=hash_password(password),
                    role=role,
                    is_active=is_active,
                )
        except sqlite3.IntegrityError:
            error = "Пользователь с таким email уже существует."

    if error:
        return render(
            request,
            "admin/user_form.html",
            status_code=400,
            target=target,
            form_action="/admin/users/new",
            is_new=True,
            error=error,
        )

    flash(request, f"Пользователь {email} создан.")
    return RedirectResponse("/admin/users", status_code=303)


@router.get("/users/{user_id}/edit", response_class=HTMLResponse)
def edit_user_form(request: Request, user_id: int):
    admin, denied = require_admin(request)
    if denied:
        return denied
    with db() as conn:
        target = get_user(conn, user_id)
    if target is None:
        return _not_found(request)
    return render(
        request,
        "admin/user_form.html",
        target=target,
        form_action=f"/admin/users/{user_id}/edit",
        is_new=False,
    )


@router.post("/users/{user_id}/edit", response_class=HTMLResponse)
async def edit_user(request: Request, user_id: int):
    admin, denied = require_admin(request)
    if denied:
        return denied

    with db() as conn:
        target = get_user(conn, user_id)
    if target is None:
        return _not_found(request)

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
    role = str(form.get("role", "user"))
    is_active = form.get("is_active") == "on"
    password = str(form.get("password", "")).strip()

    error = None
    if not 2 <= len(name) <= 60:
        error = "Имя должно быть от 2 до 60 символов."
    elif not EMAIL_RE.match(email):
        error = "Введите корректный email."
    elif role not in {"user", "admin"}:
        error = "Неизвестная роль."
    elif password and password_problem(password):
        error = password_problem(password)
    elif user_id == admin["id"] and (role != "admin" or not is_active):
        error = "Нельзя лишить прав или заблокировать самого себя."
    elif role != "admin" and target["role"] == "admin":
        with db() as conn:
            error = _last_admin_problem(conn, target)

    if error is None:
        fields = {"name": name, "email": email, "role": role, "is_active": is_active}
        if password:
            fields["password_hash"] = hash_password(password)
        try:
            with db() as conn:
                update_user(conn, user_id, **fields)
        except sqlite3.IntegrityError:
            error = "Этот email уже занят другим пользователем."

    if error:
        target = {**target, "name": name, "email": email, "role": role, "is_active": is_active}
        return render(
            request,
            "admin/user_form.html",
            status_code=400,
            target=target,
            form_action=f"/admin/users/{user_id}/edit",
            is_new=False,
            error=error,
        )

    flash(request, f"Данные пользователя {email} сохранены.")
    return RedirectResponse("/admin/users", status_code=303)


@router.post("/users/{user_id}/toggle")
async def toggle_user(request: Request, user_id: int):
    admin, denied = require_admin(request)
    if denied:
        return denied

    form = await request.form()
    if not check_csrf(request, form.get("csrf")):
        return RedirectResponse("/admin/users", status_code=303)

    with db() as conn:
        target = get_user(conn, user_id)
        if target is None:
            flash(request, "Пользователь не найден.", "error")
            return RedirectResponse("/admin/users", status_code=303)

        if target["id"] == admin["id"]:
            flash(request, "Нельзя заблокировать самого себя.", "error")
            return RedirectResponse("/admin/users", status_code=303)

        if target["is_active"]:
            problem = _last_admin_problem(conn, target)
            if problem:
                flash(request, problem, "error")
                return RedirectResponse("/admin/users", status_code=303)

        update_user(conn, user_id, is_active=not target["is_active"])

    action = "разблокирован" if not target["is_active"] else "заблокирован"
    flash(request, f"Пользователь {target['email']} {action}.")
    return RedirectResponse("/admin/users", status_code=303)


@router.post("/users/{user_id}/delete")
async def remove_user(request: Request, user_id: int):
    admin, denied = require_admin(request)
    if denied:
        return denied

    form = await request.form()
    if not check_csrf(request, form.get("csrf")):
        return RedirectResponse("/admin/users", status_code=303)

    with db() as conn:
        target = get_user(conn, user_id)
        if target is None:
            flash(request, "Пользователь не найден.", "error")
            return RedirectResponse("/admin/users", status_code=303)
        if target["id"] == admin["id"]:
            flash(request, "Нельзя удалить самого себя.", "error")
            return RedirectResponse("/admin/users", status_code=303)

        problem = _last_admin_problem(conn, target)
        if problem:
            flash(request, problem, "error")
            return RedirectResponse("/admin/users", status_code=303)

        delete_user(conn, user_id)

    flash(request, f"Пользователь {target['email']} удалён.")
    return RedirectResponse("/admin/users", status_code=303)


@router.get("/requests", response_class=HTMLResponse)
def requests_page(request: Request):
    admin, denied = require_admin(request)
    if denied:
        return denied

    q = str(request.query_params.get("q", "")).strip()
    page = page_number(request)
    with db() as conn:
        data = list_requests(conn, q=q, page=page, per_page=config.PER_PAGE)

    return render(
        request,
        "admin/requests.html",
        q=q,
        page=data["page"],
        pages=data["pages"],
        total=data["total"],
        items=data["items"],
    )
