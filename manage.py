# -*- coding: utf-8 -*-
"""Команды управления сайтом.

Запускать из папки проекта:
    python manage.py init
    python manage.py create-admin --email admin@example.com
    python manage.py reset-password --email admin@example.com
    python manage.py stats
"""
from __future__ import annotations

import argparse
import secrets
import sys

from app import config
from app.db import db, init_db
from app.repositories import create_user, get_user_by_email, stats, update_user
from app.security import hash_password, password_problem


def _prompt_password() -> str:
    generated = secrets.token_urlsafe(9)
    print(f"Сгенерированный пароль: {generated}")
    return generated


def cmd_init(args: argparse.Namespace) -> int:
    init_db()
    print(f"База данных готова: {config.DB_PATH}")

    with db() as conn:
        count = conn.execute("SELECT COUNT(*) AS n FROM users").fetchone()["n"]
    if count:
        print("Пользователи уже существуют — администратор не создавался.")
        print("Нового админа можно добавить командой create-admin.")
        return 0

    email = (args.email or "admin@example.com").strip().lower()
    name = args.name or "Администратор"
    password = args.password or _prompt_password()
    problem = password_problem(password)
    if problem:
        print(f"Ошибка: {problem}", file=sys.stderr)
        return 1

    with db() as conn:
        create_user(
            conn,
            email=email,
            name=name,
            password_hash=hash_password(password),
            role="admin",
        )

    print("\nАдминистратор создан:")
    print(f"  email:  {email}")
    print(f"  пароль: {password}")
    print("\nСохраните пароль и смените его после первого входа.")
    return 0


def cmd_create_admin(args: argparse.Namespace) -> int:
    init_db()
    email = args.email.strip().lower()
    password = args.password or _prompt_password()
    problem = password_problem(password)
    if problem:
        print(f"Ошибка: {problem}", file=sys.stderr)
        return 1

    with db() as conn:
        if get_user_by_email(conn, email):
            print("Пользователь с таким email уже есть.", file=sys.stderr)
            return 1
        create_user(
            conn,
            email=email,
            name=args.name or "Администратор",
            password_hash=hash_password(password),
            role="admin",
        )
    print(f"Администратор {email} создан. Пароль: {password}")
    return 0


def cmd_reset_password(args: argparse.Namespace) -> int:
    password = args.password or _prompt_password()
    problem = password_problem(password)
    if problem:
        print(f"Ошибка: {problem}", file=sys.stderr)
        return 1

    with db() as conn:
        user = get_user_by_email(conn, args.email)
        if not user:
            print("Пользователь не найден.", file=sys.stderr)
            return 1
        update_user(conn, user["id"], password_hash=hash_password(password))
    print(f"Пароль для {args.email} обновлён: {password}")
    return 0


def cmd_stats(args: argparse.Namespace) -> int:
    with db() as conn:
        data = stats(conn)
    print(f"Пользователей:       {data['users_total']} (активных {data['users_active']})")
    print(f"Администраторов:     {data['admins']}")
    print(f"Разборов всего:      {data['requests_total']}")
    print(f"Разборов сегодня:    {data['requests_today']}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Управление сайтом «ФоноСайт»")
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="создать базу и первого администратора")
    p_init.add_argument("--email", help="email администратора")
    p_init.add_argument("--password", help="пароль (иначе будет сгенерирован)")
    p_init.add_argument("--name", help="имя администратора")
    p_init.set_defaults(func=cmd_init)

    p_admin = sub.add_parser("create-admin", help="добавить администратора")
    p_admin.add_argument("--email", required=True)
    p_admin.add_argument("--password")
    p_admin.add_argument("--name")
    p_admin.set_defaults(func=cmd_create_admin)

    p_reset = sub.add_parser("reset-password", help="сменить пароль пользователя")
    p_reset.add_argument("--email", required=True)
    p_reset.add_argument("--password")
    p_reset.set_defaults(func=cmd_reset_password)

    p_stats = sub.add_parser("stats", help="показать сводку")
    p_stats.set_defaults(func=cmd_stats)

    return parser


if __name__ == "__main__":
    args = build_parser().parse_args()
    raise SystemExit(args.func(args))
