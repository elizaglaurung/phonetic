# -*- coding: utf-8 -*-
"""Фонетический разбор русского слова по техническому заданию (вер. 4).

Правила:
- алфавит только русский, длина 1–30 букв (настраивается APP_MAX_WORD_LENGTH);
- ударение — индекс ударной гласной буквы; если гласных несколько,
  вызывается StressRequired и сайт/CLI просит выбрать слог;
- транскрипция и подсчёт звуков — по пп. 7.1–7.4 ТЗ;
- ь и ъ звуками не считаются, апостроф мягкости — тоже.

Контракт analyze(word, stress=None) -> dict:
    word             str        слово в нижнем регистре
    transcription    str        строка в квадратных скобках
    letters_count    int        количество букв
    sounds_count     int        количество звуков
    syllables        list[dict] {"text", "vowel_index"}
    stress_index     int        индекс ударной буквы
    stress_syllable  int        номер ударного слога с 0
    sounds           list[dict] {"letter", "sound", "display", "count",
                                 "description", "kind", "stressed"}
    notes            list[str]

Исключения:
    PhoneticsError   — ошибка ввода с понятным пользователю текстом;
    StressRequired   — нужно выбрать ударение (содержит options).
"""
from __future__ import annotations

import sys

from . import config

# ---------------------------------------------------------------- справочники

VOWELS = "аиоуыэ"            # простые гласные (п. 5)
DIPHTHONGS = "еёюя"          # «дифтонги» в терминологии ТЗ
VOWEL_LETTERS = VOWELS + DIPHTHONGS
CONSONANTS = "бвгджзйклмнпрстфхцчшщ"
SIGNS = "ьъ"
ALPHABET = "абвгдеёжзийклмнопрстуфхцчшщъыьэюя"

VOICED_PAIRED = "бвгджз"
VOICED_UNPAIRED = "лмнрй"
VOICELESS_PAIRED = "кпстф"
VOICELESS_UNPAIRED = "хчшщц"
VOICELESS_ALL = VOICELESS_PAIRED + VOICELESS_UNPAIRED

ALWAYS_SOFT = "йчщ"
ALWAYS_HARD = "жшц"

# Правила 4–7: в перечисленных лексемах согласный не произносится.
# Второй элемент — какая именно буква выпадает.
# «Шефствовать», «агентство», «братство» не включены: сочетания «вст» там
# нет (стоит «ств»), и «в» произносится. «Солнечный» — «лнч», а не «лнц».
SILENT_STEMS = (
    ("лестниц", "т"),
    ("участник", "т"),
    ("гигантск", "т"),
    ("шестнадцат", "т"),
    ("шестнадцат", "д"),   # д перед ц
    ("прелестн", "т"),
    ("бескорыстн", "т"),
    ("безжалостн", "т"),
    ("праздник", "д"),
    ("уездн", "д"),
    ("двадцат", "д"),      # в списке к п. 5, хотя сочетания «здн» здесь нет
    ("тринадцат", "д"),
    ("чувств", "в"),       # чувство, чувствовать
    ("солнц", "л"),        # солнце, солнца, солнцем
)

DEVOICE = {"б": "п", "в": "ф", "г": "к", "д": "т", "ж": "ш", "з": "с"}

DIPHTHONG_BASE = {"е": "э", "ё": "о", "ю": "у", "я": "а"}

APOSTROPHE = "’"

MAX_WORD_LENGTH = config.MAX_WORD_LENGTH


class PhoneticsError(ValueError):
    """Ошибка, текст которой можно показать пользователю."""


class StressRequired(PhoneticsError):
    """В слове несколько гласных — нужно выбрать ударный слог."""

    def __init__(self, word: str, options: list[dict]):
        super().__init__("Выберите ударный слог: в слове несколько гласных.")
        self.word = word
        self.options = options


# ------------------------------------------------------------------ служебное

def vowel_positions(text: str) -> list[int]:
    return [i for i, char in enumerate(text) if char in VOWEL_LETTERS]


def syllabify(text: str) -> list[dict]:
    """Делит слово на слоги: согласные отходят к следующей гласной."""
    syllables: list[dict] = []
    buffer = ""
    for index, char in enumerate(text):
        if char in VOWEL_LETTERS:
            syllables.append({"text": buffer + char, "vowel_index": index})
            buffer = ""
        else:
            buffer += char
    if buffer:
        if syllables:
            syllables[-1]["text"] += buffer
        else:
            syllables.append({"text": buffer, "vowel_index": None})
    return syllables


def _silent_indices(text: str) -> set[int]:
    """Индексы букв, которые не дают звука (правила 3–7)."""
    silent: set[int] = set()

    for stem, letter in SILENT_STEMS:
        start = text.find(stem)
        if start < 0:
            continue
        if letter == "д" and stem in {"шестнадцат", "двадцат", "тринадцат"}:
            position = text.find("дц", start, start + len(stem) + 1)
            if position >= 0:
                silent.add(position)
            continue
        position = text.find(letter, start, start + len(stem))
        if position >= 0:
            silent.add(position)

    # Правило 3: нн и мм дают один звук — вторая буква не произносится.
    for index in range(1, len(text)):
        if text[index] == text[index - 1] and text[index] in "нм":
            silent.add(index)

    return silent


def _normalize(raw: str) -> str:
    if not isinstance(raw, str):
        raise PhoneticsError("Слово должно быть текстом.")

    text = raw.strip().lower()
    if not text:
        raise PhoneticsError("Введите слово.")

    if len(text) > MAX_WORD_LENGTH:
        raise PhoneticsError(
            f"Слишком длинное слово: максимум {MAX_WORD_LENGTH} букв, "
            f"а введено {len(text)}."
        )

    invalid = [char for char in text if char not in ALPHABET]
    if invalid:
        shown = ", ".join(f"«{char}»" for char in dict.fromkeys(invalid))
        raise PhoneticsError(
            f"Недопустимые символы: {shown}. "
            "Разрешены только русские буквы, без пробелов и дефисов."
        )

    if not vowel_positions(text):
        raise PhoneticsError("Ударение невозможно определить: в слове нет гласных.")

    return text


# ------------------------------------------------------------------ описание

def _voice_description(sound: str) -> str:
    base = sound.replace(APOSTROPHE, "")
    if base in VOICED_PAIRED:
        return "звонкий парный"
    if base in VOICELESS_PAIRED:
        return "глухой парный"
    if base in VOICED_UNPAIRED:
        return "звонкий непарный"
    return "глухой непарный"


def _hardness_description(sound: str) -> str:
    base = sound.replace(APOSTROPHE, "")
    if base in ALWAYS_SOFT:
        return "мягкий непарный"
    if base in ALWAYS_HARD:
        return "твёрдый непарный"
    if sound.endswith(APOSTROPHE):
        return "мягкий парный"
    return "твёрдый парный"


def _consonant_sound(text: str, index: int) -> tuple[str, bool]:
    """Возвращает (звук, мягкость) с учётом оглушения и смягчения."""
    char = text[index]

    # --- смягчение (п. 7.4)
    if char in ALWAYS_SOFT:
        soft = True
    elif char in ALWAYS_HARD:
        soft = False
    else:
        following = text[index + 1] if index + 1 < len(text) else ""
        soft = (bool(following) and following in "еёиюя") or following == "ь"

    # --- оглушение (п. 7.3): ищем ближайший следующий звук, пропуская ь/ъ
    next_index = index + 1
    while next_index < len(text) and text[next_index] in SIGNS:
        next_index += 1
    at_end = next_index >= len(text)
    next_letter = "" if at_end else text[next_index]

    sound = char
    if char in DEVOICE and (at_end or next_letter in VOICELESS_ALL):
        sound = DEVOICE[char]

    return sound, soft


def resolve_stress(
    text: str,
    stress: int | None = None,
    *,
    vowels: list[int] | None = None,
    syllables: list[dict] | None = None,
) -> int:
    """Определяет ударение: «ё», единственная гласная или выбор пользователя.

    Вынесено отдельно, чтобы адаптер своего фонетического кода мог
    пользоваться той же логикой, что и основной разбор.
    """
    vowels = vowel_positions(text) if vowels is None else vowels
    syllables = syllabify(text) if syllables is None else syllables

    if stress is None:
        # «ё» всегда ударная — спрашивать пользователя не нужно
        if "ё" in text:
            stress = text.index("ё")
        elif len(vowels) == 1:
            stress = vowels[0]
        else:
            raise StressRequired(text, syllables)

    if (
        not isinstance(stress, int)
        or stress < 0
        or stress >= len(text)
        or text[stress] not in VOWEL_LETTERS
    ):
        raise PhoneticsError("Ударение можно поставить только на гласную букву.")
    return stress


def _diphthong_sound(
    char: str,
    *,
    two_sounds: bool,
    stressed: bool,
    previous: str = "",
    pretonic: bool = False,
) -> str:
    base = DIPHTHONG_BASE[char]
    if two_sounds:
        # Гласная составляющая в позиции «два звука» не редуцируется:
        # ё → [й’о], я → [й’а] (см. примеры ТЗ).
        return "й" + APOSTROPHE + base
    if char == "е" and not stressed:
        # безударное «е»: после мягкого — [и] (семья),
        # после ж/ш/ц в предударном слоге — [ы] (шестнадцать, цена),
        # после ж/ш/ц в остальных слогах — [э] (солнце).
        if previous in ALWAYS_HARD:
            return "ы" if pretonic else "э"
        return "и"
    return base


# --------------------------------------------------------------------- разбор

def analyze(word: str, stress: int | None = None) -> dict:
    """Разбирает слово по правилам ТЗ. См. контракт в начале файла."""
    text = _normalize(word)
    vowels = vowel_positions(text)
    syllables = syllabify(text)
    stress = resolve_stress(text, stress, vowels=vowels, syllables=syllables)

    rows: list[dict] = []
    parts: list[str] = []
    total_sounds = 0
    silent = _silent_indices(text)
    stress_order = vowels.index(stress)

    for index, char in enumerate(text):
        if index in silent:
            rows.append(
                {
                    "letter": char,
                    "sound": "",
                    "display": "—",
                    "count": 0,
                    "description": "не произносится",
                    "kind": "silent",
                    "stressed": False,
                }
            )
            continue

        if char in VOWEL_LETTERS:
            stressed = index == stress
            previous = text[index - 1] if index else ""
            order = vowels.index(index)
            pretonic = order == stress_order - 1

            if char in VOWELS:
                if char == "и" and previous in "жшц":
                    # правило 2: жи, ши, ци → [жы], [шы], [цы]
                    sound = "ы"
                elif char == "о":
                    sound = "о" if stressed else "а"
                else:
                    sound = char
                count = 1
            else:
                two_sounds = (
                    index == 0
                    or previous in SIGNS
                    or previous in VOWEL_LETTERS
                )
                sound = _diphthong_sound(
                    char,
                    two_sounds=two_sounds,
                    stressed=stressed,
                    previous=previous,
                    pretonic=pretonic,
                )
                count = 2 if two_sounds else 1

            total_sounds += count
            parts.append(sound)
            rows.append(
                {
                    "letter": char,
                    "sound": sound,
                    "display": f"[{sound}]",
                    "count": count,
                    "description": "гласный, " + ("ударный" if stressed else "безударный"),
                    "kind": "vowel",
                    "stressed": stressed,
                }
            )

        elif char == "ц":
            # правило 1: ц → [тс]; исключение «ци» — [цы] (правило 2).
            # Исключение действует, только если после «и» нет другой гласной:
            # цирк → [цырк], но коммуникация → [...тсый’а].
            following = text[index + 1] if index + 1 < len(text) else ""
            after = text[index + 2] if index + 2 < len(text) else ""
            if following == "и" and after not in VOWEL_LETTERS:
                display, count = "ц", 1
            else:
                display, count = "тс", 2
            total_sounds += count
            parts.append(display)
            rows.append(
                {
                    "letter": char,
                    "sound": display,
                    "display": f"[{display}]",
                    "count": count,
                    "description": "согласный, глухой непарный, твёрдый непарный",
                    "kind": "consonant",
                    "stressed": False,
                }
            )

        elif char in CONSONANTS:
            sound, soft = _consonant_sound(text, index)
            display = sound + (APOSTROPHE if soft else "")
            total_sounds += 1
            parts.append(display)
            rows.append(
                {
                    "letter": char,
                    "sound": display,
                    "display": f"[{display}]",
                    "count": 1,
                    "description": (
                        f"согласный, {_voice_description(display)}, "
                        f"{_hardness_description(display)}"
                    ),
                    "kind": "consonant",
                    "stressed": False,
                }
            )

        else:  # ь или ъ
            rows.append(
                {
                    "letter": char,
                    "sound": "",
                    "display": "—",
                    "count": 0,
                    "description": "не обозначает звука",
                    "kind": "sign",
                    "stressed": False,
                }
            )

    return {
        "word": text,
        "transcription": "[" + "".join(parts) + "]",
        "letters_count": len(text),
        "sounds_count": total_sounds,
        "syllables": syllables,
        "stress_index": stress,
        "stress_syllable": sum(1 for pos in vowels if pos < stress),
        "sounds": rows,
        "notes": [],
    }


# ------------------------------------------------------------------------ CLI

def _print_result(result: dict) -> None:
    print(f"Слово: {result['word']}")
    print(f"Транскрипция: {result['transcription']}")
    print(f"Количество букв: {result['letters_count']}")
    print(f"Количество звуков: {result['sounds_count']}")
    print()
    for row in result["sounds"]:
        print(f"  {row['letter']} — {row['display']:<8} {row['description']}")


def main(argv: list[str]) -> int:
    word = " ".join(argv).strip() or "молоко"
    try:
        result = analyze(word)
    except StressRequired as error:
        print("В слове несколько гласных. Выберите ударный слог:")
        for number, option in enumerate(error.options, 1):
            print(f"  {number}. {option['text']}")
        for _ in range(3):
            answer = input("Номер слога: ").strip()
            if answer.isdigit() and 1 <= int(answer) <= len(error.options):
                chosen = error.options[int(answer) - 1]["vowel_index"]
                result = analyze(word, chosen)
                break
            print("Неверный номер, попробуйте ещё раз.")
        else:
            print("Ударение не выбрано — разбор отменён.")
            return 1
    except PhoneticsError as error:
        print(f"Ошибка: {error}")
        return 1

    _print_result(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
