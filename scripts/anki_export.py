#!/usr/bin/env python3
"""Таблицы Anki по направлениям: learner/anki/ielts-<навык>.txt (это же делает daily_gate.py sync).

  python scripts/anki_export.py

Источники: словари направлений (2-Listening, 3-Reading, 4-Speaking, 5-Writing), learner/wordlist.md, Обучение/Лексика.md.
Файл: UTF-8, табуляция, поля «лицевая · обратная · метки». Лицевая сторона постоянна и не повторяется:
по ней Anki при повторном импорте обновляет карточку, а не создаёт вторую.
"""
import html
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "learner" / "anki"
# навык: (готовый словарь, что на лицевой стороне готовых карточек)
DECKS = {"listening": ("2-Listening/Словарь.md", "ru"), "reading": ("3-Reading/Словарь.md", "en"),
         "speaking": ("4-Speaking/Лексика Speaking.md", "ru"), "writing": ("5-Writing/Словарь.md", "ru")}
SOURCES = {"l": "listening", "listening": "listening", "podcast": "listening", "подкаст": "listening",
           "r": "reading", "reading": "reading", "article": "reading", "статья": "reading",
           "w": "writing", "writing": "writing", "тезис": "writing"}  # остальное (speaking, shadowing) — speaking


def clean(s):
    s = s.replace("\\|", "|")
    s = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]+)\]\]", r"\1", s)
    s = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", s)
    s = re.sub(r"[*`★]+|\((?:пример)\)\s*", "", s)
    return html.escape(re.sub(r"\s+", " ", s).strip(), quote=False)


def rows(path):
    """Строки всех таблиц файла как словари по названиям колонок; первая колонка — ещё и 'key'."""
    head, out = None, []
    p = ROOT / path
    for line in p.read_text(encoding="utf-8-sig").splitlines() if p.exists() else []:
        if not line.lstrip().startswith("|"):
            head = None
            continue
        c = [x.strip() for x in re.split(r"(?<!\\)\|", line.strip())[1:-1]]
        if head is None:
            head = [x.lower() for x in c]
        elif c and not all(re.fullmatch(r":?-+:?", x) for x in c):
            r = {k: clean(v) for k, v in zip(head, c)}
            r["key"] = clean(c[0])
            if r["key"] and (r.get("перевод") or r.get("ответ")):
                out.append(r)
    return out


def tag(s):
    return re.sub(r"[^\w]+", "_", html.unescape(s).lower()).strip("_")


def hint(word):
    """accommodation -> a… : первые буквы, чтобы вспомнить именно это выражение."""
    return " ".join(w[0] + "…" if len(w) > 1 else w for w in re.findall(r"[\w'’-]+", html.unescape(word)))


def skill_of(r):
    first = re.split(r"[^\w]+", (r.get("источник") or r.get("навык") or "").lower())[0]
    return SOURCES.get(first, "speaking")


def cards(skill, personal=True):
    base, side = DECKS[skill]
    label, seen, out = skill.title(), set(), []

    def add(front, extra, back, tags):
        for note in (extra, f"{extra} · {len(html.unescape(re.sub('<[^>]+>', '', back)))} зн."):
            f = f"{front}<br><small>{note}</small>"
            if f.lower() not in seen:
                seen.add(f.lower())
                out.append((f, back, tags))
                return

    def word(r, sides, tags):
        ex = [x for x in (r.get("пример"), r.get("как использовать"), r.get("свой пример")) if x]
        tail = "".join(f"<br><i>{x}</i>" for x in ex)
        if "ru" in sides:
            add(r["перевод"], f"{label} · {html.escape(hint(r['key']), quote=False)}", f"<b>{r['key']}</b>{tail}", tags)
        if "en" in sides:
            add(r["key"], label, r["перевод"] + tail, tags)

    root = f"ielts::{skill}"
    own_rows = rows("learner/wordlist.md") + rows("Обучение/Лексика.md") if personal else []
    mine = [(r, f"{root}::мои_слова") for r in own_rows if skill_of(r) == skill]
    for r, t in mine:  # личные слова первыми: их карточка важнее готовой
        if r.get("перевод"):
            word(r, ("ru", "en"), t)
    own = {r["key"].lower() for r, _ in mine}
    for r in rows(base):
        group = tag(r.get("группа") or r.get("ур.") or "")
        tags = root + (f"::{group}" if group else "")
        if r.get("ответ"):
            add(r["key"], f"{label} · {r.get('группа', '')}", r["ответ"], tags + " ielts::вопросы")
        elif r["key"].lower() not in own:
            word(r, (side,), tags)
    return out


def build():
    """-> {навык: число карточек} для изменившихся файлов."""
    made = {}
    for skill in DECKS:
        cs = cards(skill)
        if not cs:
            continue
        text = "#separator:Tab\n#html:true\n#tags column:3\n" + "".join(
            "\t".join('"' + f.replace('"', '""') + '"' for f in c) + "\n" for c in cs)
        p = OUT / f"ielts-{skill}.txt"
        if p.exists() and p.read_text(encoding="utf8") == text:
            continue
        OUT.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf8", newline="\n")
        made[skill] = len(cs)
    return made


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    done = build()
    for s, n in done.items():
        print(f"learner/anki/ielts-{s}.txt: карточек {n}")
    if not done:
        print("Изменений нет.")
