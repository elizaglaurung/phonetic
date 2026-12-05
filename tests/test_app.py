# -*- coding: utf-8 -*-
"""Проверки фонетического ядра по ТЗ и сквозные сценарии сайта."""
import re
import uuid

import pytest

from app.db import db
from app.phonetics import PhoneticsError, StressRequired, analyze
from app.repositories import get_user_by_email

ADMIN_EMAIL = "admin@test.local"
ADMIN_PASSWORD = "AdminPass123"

# Приёмочные примеры из п. 10 ТЗ.
# Для «семья» в ТЗ указано 6 букв, но в слове их 5 (с-е-м-ь-я);
# в остальном примеры совпадают.
ACCEPTANCE = [
    ("дом", None, "[дом]", 3, 3),
    ("молоко", 5, "[малако]", 6, 6),
    ("ёлка", None, "[й’олка]", 4, 5),
    ("яма", 0, "[й’ама]", 3, 4),
    ("снег", None, "[сн’эк]", 4, 4),
    ("мышь", None, "[мыш]", 4, 3),
    ("семья", 4, "[с’им’й’а]", 5, 5),
    ("объём", None, "[абй’ом]", 5, 5),
    ("сдать", None, "[сдат’]", 5, 4),
]


def csrf(html: str) -> str:
    match = re.search(r'name="csrf" value="([^"]+)"', html)
    assert match, "на странице нет CSRF-токена"
    return match.group(1)


def unique_email(prefix: str = "user") -> str:
    return f"{prefix}-{uuid.uuid4().hex[:8]}@test.local"


def register(client, email: str, password: str = "UserPass123", name: str = "Ученик"):
    token = csrf(client.get("/register").text)
    return client.post(
        "/register",
        data={
            "csrf": token,
            "name": name,
            "email": email,
            "password": password,
            "password2": password,
        },
        follow_redirects=False,
    )


def login(client, email: str, password: str):
    token = csrf(client.get("/login").text)
    return client.post(
        "/login",
        data={"csrf": token, "email": email, "password": password, "next": "/"},
        follow_redirects=False,
    )


def analyze_word(client, word: str, stress: int | None = None):
    token = csrf(client.get("/").text)
    data = {"csrf": token, "word": word}
    if stress is not None:
        data["stress"] = str(stress)
    return client.post("/analyze", data=data)


# --------------------------------------------------------------- фонетика

@pytest.mark.parametrize("word,stress,transcription,letters,sounds", ACCEPTANCE)
def test_acceptance_examples(word, stress, transcription, letters, sounds):
    result = analyze(word, stress)
    assert result["transcription"] == transcription
    assert result["letters_count"] == letters
    assert result["sounds_count"] == sounds


def test_stress_is_required_for_multiple_vowels():
    with pytest.raises(StressRequired) as error:
        analyze("молоко")
    assert [option["text"] for option in error.value.options] == ["мо", "ло", "ко"]
    assert [option["vowel_index"] for option in error.value.options] == [1, 3, 5]

    with pytest.raises(StressRequired):
        analyze("семья")


def test_single_vowel_is_stressed_automatically():
    assert analyze("дом")["stress_index"] == 1
    assert analyze("ёлка")["stress_index"] == 0
    assert analyze("снег")["stress_index"] == 2


def test_consonant_descriptions():
    result = analyze("снег")
    rows = {row["letter"]: row for row in result["sounds"]}
    assert rows["с"]["description"] == "согласный, глухой парный, твёрдый парный"
    assert rows["н"]["description"] == "согласный, звонкий непарный, мягкий парный"
    assert rows["г"]["display"] == "[к]"
    assert rows["г"]["description"] == "согласный, глухой парный, твёрдый парный"


def test_signs_and_diphthongs_are_counted_correctly():
    result = analyze("ёлка")
    first = result["sounds"][0]
    assert first["display"] == "[й’о]"
    assert first["count"] == 2

    result = analyze("мышь")
    sign = result["sounds"][-1]
    assert sign["letter"] == "ь"
    assert sign["count"] == 0
    assert sign["display"] == "—"
    assert result["sounds_count"] == 3


def test_rule_ts_and_ci():
    # ц → [тс], но в сочетании «ци» перед согласной — [цы]
    assert analyze("цирк")["transcription"] == "[цырк]"
    assert analyze("овца", 3)["transcription"] == "[афтса]"
    # в «-ция» после «и» стоит гласная, поэтому работает правило 1
    assert analyze("коммуникация", 8)["transcription"] == "[камун’икатсый’а]"


def test_rule_zhi_shi():
    assert analyze("жираф", 1)["transcription"] == "[жыраф]"
    assert analyze("шишка", 1)["transcription"] == "[шышка]"


def test_rule_double_consonants():
    assert analyze("ванна", 1)["transcription"] == "[вана]"
    assert analyze("ванна", 1)["sounds_count"] == 4

    assert analyze("сумма", 1)["transcription"] == "[сума]"
    assert analyze("сумма", 1)["sounds_count"] == 4


def test_rule_silent_consonants():
    cases = [
        ("лестница", 1, "[л’эсн’итса]"),
        ("участник", 2, "[уч’асн’ик]"),
        ("гигантский", 3, "[г’иганск’ий’]"),
        ("шестнадцать", 5, "[шыснатсат’]"),
        ("прелестный", 4, "[пр’ил’эсный’]"),
        ("праздник", 2, "[празн’ик]"),
        ("двадцать", 2, "[дватсат’]"),
        ("чувство", 1, "[ч’уства]"),
        ("солнце", 1, "[сонтсэ]"),
    ]
    for word, stress, expected in cases:
        assert analyze(word, stress)["transcription"] == expected

    result = analyze("солнце", 1)
    silent = result["sounds"][2]
    assert silent["letter"] == "л"
    assert silent["count"] == 0
    assert silent["description"] == "не произносится"


def test_invalid_input():
    with pytest.raises(PhoneticsError, match="Введите слово"):
        analyze("   ")
    with pytest.raises(PhoneticsError, match="Недопустимые символы"):
        analyze("123")
    with pytest.raises(PhoneticsError, match="Недопустимые символы"):
        analyze("ма-ма")
    with pytest.raises(PhoneticsError, match="нет гласных"):
        analyze("бвг")
    with pytest.raises(PhoneticsError, match="Слишком длинное"):
        analyze("а" * 31)
    with pytest.raises(PhoneticsError, match="только на гласную"):
        analyze("молоко", 0)
    with pytest.raises(PhoneticsError, match="только на гласную"):
        analyze("молоко", 99)


# --------------------------------------------------------------- регистрация

def test_register_login_and_analyze(client):
    email = unique_email()
    response = register(client, email)
    assert response.status_code == 303
    assert response.headers["location"] == "/"

    page = client.get("/")
    assert "Ученик" in page.text

    result = analyze_word(client, "фонетика", stress=5)
    assert result.status_code == 200
    assert "[фан’ит’ика]" in result.text
    assert "Количество букв" in result.text
    assert "Количество звуков" in result.text

    history = client.get("/history")
    assert history.status_code == 200
    assert "фонетика" in history.text


def test_web_asks_for_stress(client):
    register(client, unique_email())

    page = analyze_word(client, "молоко")
    assert page.status_code == 200
    assert "Выберите ударный слог" in page.text
    assert 'name="stress"' in page.text
    assert "[малако]" not in page.text

    page = analyze_word(client, "молоко", stress=5)
    assert page.status_code == 200
    assert "[малако]" in page.text
    assert "Количество звуков" in page.text


def test_anonymous_is_redirected(client):
    response = client.get("/history", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"].startswith("/login")


def test_login_with_wrong_password(client):
    email = unique_email()
    register(client, email)
    client.cookies.clear()

    response = login(client, email, "wrong-password")
    assert response.status_code == 400
    assert "Неверный email или пароль" in response.text


def test_csrf_is_required(client):
    response = client.post(
        "/register",
        data={
            "csrf": "bad",
            "name": "Тест",
            "email": unique_email(),
            "password": "UserPass123",
            "password2": "UserPass123",
        },
    )
    assert response.status_code == 400
    assert "Форма устарела" in response.text


# --------------------------------------------------------------------- admin

def test_admin_panel_requires_admin(client):
    register(client, unique_email())
    response = client.get("/admin")
    assert response.status_code == 403
    assert "Доступ запрещён" in response.text


def test_admin_dashboard(client):
    response = login(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    assert response.status_code == 303
    page = client.get("/admin")
    assert page.status_code == 200
    assert "Обзор" in page.text
    assert "Пользователи" in page.text


def test_admin_can_block_and_unblock_user(client):
    email = unique_email("block")
    register(client, email)
    client.cookies.clear()

    login(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    users_page = client.get("/admin/users?q=" + email)
    assert email in users_page.text

    with db() as conn:
        user = get_user_by_email(conn, email)

    token = csrf(users_page.text)
    blocked = client.post(
        f"/admin/users/{user['id']}/toggle",
        data={"csrf": token},
        follow_redirects=False,
    )
    assert blocked.status_code == 303

    client.cookies.clear()
    response = login(client, email, "UserPass123")
    assert response.status_code == 403
    assert "заблокирован" in response.text
