#!/usr/bin/env python3
"""Мобильная версия: файлы для обычного приложения Claude и колоды для Anki на телефоне.

  python scripts/build_mobile.py          -> Мобильная версия/IELTS <Навык>.md
  python scripts/build_mobile.py --anki   -> ещё и Мобильная версия/Anki/*.apkg (нужен пакет: pip install anki)

Методика и критерии берутся из основных файлов: правьте их и запускайте сборку, а не правьте результат.
Личные данные из learner/ сюда не попадают.
"""
import hashlib
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import anki_export as ax  # noqa: E402

ROOT = ax.ROOT
OUT = ROOT / "Мобильная версия"
REF = ".claude/skills/ielts-tutor/references/"
SKILLS = {  # навык: (раздел сценария в tracks.md, файлы)
    "Listening": ("## 2.", [REF + "listening.md", "assessment/listening.md", "templates/learner/errors/listening.md", "2-Listening/Словарь.md"]),
    "Reading": ("## 2.", [REF + "reading.md", "assessment/reading.md", "templates/learner/errors/reading.md", "3-Reading/Словарь.md"]),
    "Speaking": ("## 3.", [REF + "speaking.md", "assessment/speaking.md", "templates/learner/errors/speaking.md"]),
    "Writing": ("## 4.", [REF + "writing-trainer.md", REF + "writing.md", "assessment/writing.md", "templates/learner/errors/writing.md",
                         "5-Writing/Карта улучшений.md", "5-Writing/Улучшения из видео.md", "5-Writing/Словарь.md"]),
}


def read(path):
    """Текст без служебной шапки; ссылки — обычным текстом."""
    t = (ROOT / path).read_text(encoding="utf-8-sig")
    t = re.sub(r"\A---\n.*?\n---\n", "", t, flags=re.S)
    t = re.sub(r"\[\[(?:[^\]|]*\\?\|)?([^\]]+)\]\]", r"\1", t)
    return re.sub(r"\]\(<?(?!https?:)[^)]*>?\)", "]", t).strip()


def section(text, start):
    i = text.index(start)
    j = text.find("\n## ", i + 3)
    return text[i:j if j > 0 else len(text)].strip()


def speaking_extra():
    words = [f"- {r['key']} — {r['перевод']} ({r.get('ур.', '')})" for r in ax.rows("4-Speaking/Лексика Speaking.md")]
    q = read("4-Speaking/Вопросы по типам.md")
    q = re.sub(r"\s*\[[^\]]*\]\(https?://[^)]*\),?", "", q)
    q = re.sub(r"\s+—\s*$", "", q, flags=re.M)
    out, n = [], 0  # на телефон — не больше 15 вопросов в каждом разделе
    for line in q.splitlines():
        n = 0 if line.startswith("#") else n + bool(re.match(r"\s*([-*|]|\d+\.)", line))
        if n <= 15:
            out.append(line)
    q = "\n".join(out)
    return "# Лексика Speaking\n" + "\n".join(words) + "\n\n" + q


def build():
    OUT.mkdir(exist_ok=True)
    rules = read("templates/mobile/Правила.md")
    tracks = read(REF + "tracks.md")
    for skill, (start, files) in SKILLS.items():
        parts = [rules.replace("{НАВЫК}", skill), "# Сценарий занятий\n" + section(tracks, start)]
        parts += [read(f) for f in files] + ([speaking_extra()] if skill == "Speaking" else [])
        text = "\n\n---\n\n".join(parts) + "\n"
        (OUT / f"IELTS {skill}.md").write_text(text, encoding="utf-8", newline="\n")
        print(f"IELTS {skill}.md: {len(text)} знаков")


def build_anki():
    from anki.collection import Collection, DeckIdLimit, ExportAnkiPackageOptions
    (OUT / "Anki").mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        for skill in ax.DECKS:
            col = Collection(str(Path(tmp) / f"{skill}.anki2"))
            model, deck = col.models.by_name("Basic"), col.decks.id(f"IELTS::{skill.title()}")
            cs = ax.cards(skill, personal=False)
            for front, back, tags in cs:
                n = col.new_note(model)
                n.guid = "ielts-" + hashlib.sha1(front.encode()).hexdigest()[:16]  # постоянный: новая версия обновит карточку
                n["Front"], n["Back"], n.tags = front, back, tags.split()
                col.add_note(n, deck)
            p = OUT / "Anki" / f"IELTS-{skill.title()}.apkg"
            col.export_anki_package(out_path=str(p), limit=DeckIdLimit(deck),
                                    options=ExportAnkiPackageOptions(with_scheduling=False, with_deck_configs=False, with_media=False, legacy=True))
            col.close()
            print(f"{p.name}: карточек {len(cs)}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    build()
    if "--anki" in sys.argv:
        build_anki()
