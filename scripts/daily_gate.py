#!/usr/bin/env python3
"""Ворота ежедневной подборки: три независимых пункта.

Пункты:
  podcast    подкаст (Listening)           — ответы в Обучение/Ответы.md, колонка 3
  article    статья (Reading)              — ответы в Обучение/Ответы.md, колонка 4
  shadowing  shadowing + тезис (Speaking+Writing) — Обучение/Shadowing/Тезисы.md, колонка «Тезис»

Выдачи: HTML-экзамены, описанные в Обучение/spec/YYYY-MM-DD <тема>.json (пункты — sections[].item)
и Обучение/Shadowing/spec/…json; прежние MD-заметки с датой в имени тоже учитываются (пункты — в шапке
`items: [podcast, article]`, без поля — оба). Формат описаний: scripts/exam_assets/SPEC.md.
`sync` также собирает HTML из описаний (exam_build.py) и принимает скачанные результаты из Результаты/inbox/.
Скрипт только ДОПИСЫВАЕТ недостающие строки и заполняет пустые ячейки; ничего не стирает.

Каждый пункт проверяется отдельно: пункт закрыт, если в его ячейке что-то записано (в т.ч. `пропуск`)
или в колонке «Отметка» строки стоит `пропуск`. Незакрытый пункт не выдаётся SKIP_DAYS дней, остальные идут
как обычно. Потом он отпускается сам: пункт снова OK, но с пометкой LIGHT (короткая версия). Если подряд не
выполнены две выдачи или больше, срок растёт до SKIP_DAYS_LONG. В таблицу ничего не пишется: ячейка остаётся
пустой, поздний ответ в неё по-прежнему запишется.

Команды:
  sync     собрать HTML-экзамены, добавить недостающие строки в таблицы, принять результаты из inbox
  check    sync + решение. Вывод:
             GATE: OK | BLOCK | DONE_TODAY | SKIP (пункт не входит в направление ученика)       (сводка: OK, если хоть один пункт можно выдавать)
             GATE_PODCAST: ...   GATE_ARTICLE: ...   GATE_SHADOWING: ...
             LIGHT: пункты, которые сегодня выдаются в короткой версии (или «нет»)
             далее сообщения по отпущенным и заблокированным пунктам
  --hook   для хуков Claude Code: sync; при заблокированных пунктах печатает напоминания, иначе тишина
"""
import json
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIR = ROOT / "Обучение"
SH_DIR = DIR / "Shadowing"
TABLE = DIR / "Ответы.md"
SH_TABLE = SH_DIR / "Тезисы.md"
SKIP_DAYS = 3        # через столько дней невыполненный пункт отпускается сам
SKIP_DAYS_LONG = 7   # то же, если подряд не выполнены две выдачи или больше
NOTE_RE = re.compile(r"^(\d{4}-\d{2}-\d{2}) (.+)\.md$")
HEADER = ["| Дата | Документ | Ответы: подкаст | Ответы: статья | Отметка |", "|---|---|---|---|---|"]
SH_HEADER = ["| Дата | Документ | Shadowing: повторил (✓ / раз) | Тезис (на английском) | Отметка |", "|---|---|---|---|---|"]
INTRO = """---
tags: [ielts/обучение]
---
# Ответы к ежедневным заданиям

Здесь **ваши ответы** к подкасту (Listening) и статье (Reading). Пройдите HTML-экзамен дня через «Открыть экзамен.cmd» — ответы запишутся в пустые ячейки сами (можно вписать и вручную). Строку добавляет хук (`scripts/daily_gate.py`), заполненные ячейки он не трогает. `н/в` — пункт в этот день не выдавался.

**Правило (для каждого пункта отдельно):** пока за предыдущую выдачу нет ответа, пункт ждёт **3 дня** (7 дней, если подряд не выполнены две выдачи), затем приходит новое задание в короткой версии. Старое можно сделать и позже. Чтобы не ждать, напишите `пропуск` в его ячейке; `пропуск` в колонке «Отметка» закрывает всю строку. Ключи — в конце заметки дня; проверить ответы можно по просьбе («проверь ответы за дату»). Третий пункт (shadowing + тезис) — в [[Shadowing/Тезисы]].

Связано: [[Лента]] · [[README|Обучение]]

"""
SH_INTRO = """---
tags: [ielts/обучение, ielts/speaking, ielts/writing]
---
# Shadowing и тезисы

Сюда вписывается результат пункта «shadowing + тезис». **Главное здесь — тезис на английском** (3–4 предложения, 50–80 слов о главной мысли видео, своими словами, с новыми словами из списка); shadowing — короткая разминка, в колонке отметьте, сколько раз повторили за спикером (произношение не оценивается). Строку для новой заметки добавляет хук (`scripts/daily_gate.py`), существующие строки он не трогает.

**Правило:** пока за предыдущую выдачу нет тезиса, пункт ждёт **3 дня** (7 дней, если подряд не выполнены две выдачи), затем приходит новое задание в короткой версии. Чтобы не ждать: `пропуск` в ячейке тезиса или в «Отметке». Новые слова из видео автоматически идут в [[Обучение/Лексика|Лексику]]. Тезис можно отдать на проверку по просьбе («проверь тезис за дату»).

Связано: [[Обучение/Ответы|Ответы]] · [[Обучение/README|Обучение]]

"""
RULES = ("[ielts] Правила проекта: на любой запрос по IELTS сначала загрузи скилл ielts-tutor. Задания Reading, Listening и "
         "Writing — только JSON-описание по scripts/exam_assets/SPEC.md (HTML руками не писать, вопросы и ключи в чат не "
         "выводить). «Дай материал на сегодня» — агент ielts-daily, «дай shadowing» — агент ielts-shadowing.")
ITEMS = {  # ключ: (название, где ответ, что именно не вписано)
    "podcast": ("подкаст", "Ответы", "ответов по подкасту"),
    "article": ("статья", "Ответы", "ответов по статье"),
    "shadowing": ("shadowing + тезис", "Shadowing/Тезисы", "тезиса"),
}


TRACKS = {  # направление (learner/profile.md, track): (название, пункты ежедневной подборки)
    "full": ("полная подготовка", ("podcast", "article", "shadowing")),
    "listening": ("Listening", ("podcast",)),
    "reading": ("Reading", ("article",)),
    "speaking": ("Speaking", ("shadowing",)),
    "writing": ("Writing", ("shadowing",)),
}


def profile_field(name):
    try:
        head = (ROOT / "learner" / "profile.md").read_text(encoding="utf-8-sig").split("\n---", 1)[0]
    except OSError:
        return ""
    m = re.search(rf"^{name}:[ \t]*([^#\n]*)", head, re.M)
    return m.group(1).strip().strip("\"'").lower() if m else ""


def track_line():
    track = profile_field("track")
    if track in TRACKS:
        return (f"[ielts] Направление ученика: {TRACKS[track][0]} (track: {track}), этап: {profile_field('stage') or 'не указан'}. "
                "Продолжай его сценарий из .claude/skills/ielts-tutor/references/tracks.md, выбор заново не предлагай.")
    return ("[ielts] Направление НЕ выбрано. Если ученик не назвал навык и не дал разовое задание, первым ответом предложи "
            "пять вариантов нумерованным списком: 1) полная подготовка к IELTS, 2) Listening, 3) Reading, 4) Speaking, 5) Writing — "
            "и дождись ответа. Если навык назван («готовимся к …»), сначала запиши track, stage и названные данные в learner/profile.md, "
            "потом выполняй просьбу. Сценарии: .claude/skills/ielts-tutor/references/tracks.md.")


def note_items(path):
    """Пункты, выданные заметкой: из шапки `items: [..]`; без поля — подкаст и статья."""
    try:
        head = path.read_text(encoding="utf8").split("\n---", 1)[0]
    except OSError:
        return ["podcast", "article"]
    m = re.search(r"^items:\s*\[?([^\]\n]*)\]?", head, re.M)
    if not m:
        return ["podcast", "article"]
    got = [x.strip().strip("'\"") for x in m.group(1).split(",")]
    return [x for x in got if x in ITEMS]


def spec_items(path):
    """Пункты из описания HTML-экзамена: sections[].item. None — файл не читается (выдачей не считается)."""
    try:
        spec = json.loads(path.read_text(encoding="utf-8-sig"))
        return [x for x in ITEMS if any(s.get("item") == x for s in spec["sections"])]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def notes(folder, forced=None):
    """Выдачи за даты: HTML-экзамены (по spec/*.json) и прежние MD-заметки. -> (дата, тема, имя, пункты)."""
    found = {}  # имя без расширения -> кортеж
    for p in folder.glob("*.md"):
        m = NOTE_RE.match(p.name)
        if m:
            found[p.stem] = (m.group(1), m.group(2), p.stem, forced or note_items(p))
    for p in (folder / "spec").glob("*.json"):
        m = NOTE_RE.match(p.stem + ".md")
        items = spec_items(p) if m else None
        if items is None or p.stem in found:  # MD с тем же именем (переделанные задания) главнее
            continue
        if not (folder / f"{p.stem}.html").exists():  # страница не собралась — ученику ничего не выдано
            continue
        items = forced or items
        if not items:
            continue
        found[p.stem] = (m.group(1), m.group(2), p.stem, items)
    return sorted(found.values())


def doc_link(folder, stem):
    """Ссылка в таблице: на MD-заметку, а если её нет — на HTML-экзамен."""
    if (folder / f"{stem}.md").exists():
        return f"[[{stem}]]"
    return f"[{stem}]({stem.replace(' ', '%20')}.html)"


def exams(action):
    """Сборка HTML-экзаменов (build) и приём скачанных результатов (inbox). Ошибки не ломают ворота."""
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import exam_build
        if action == "build":
            built, errors = exam_build.build_all()
            return ([f"[exam] собрана страница: {b}" for b in built]
                    + [f"[exam] ОШИБКА сборки: {e}" for e in errors])
        done, errors = exam_build.import_inbox()
        return [f"[exam] принят результат: {d}" for d in done] + [f"[exam] ОШИБКА результата: {e}" for e in errors]
    except Exception as e:
        return [f"[exam] ОШИБКА: {type(e).__name__}: {e}"]


def read_rows(table):
    rows = {}
    if not table.exists():
        return rows
    for line in table.read_text(encoding="utf8").splitlines():
        if not line.startswith("|"):
            continue
        c = [x.strip() for x in line.strip().strip("|").split("|")]
        if c and re.fullmatch(r"\d{4}-\d{2}-\d{2}", c[0]):
            c += [""] * (5 - len(c))
            rows[c[0]] = c
    return rows


def append_rows(table, intro, header, lines):
    if not table.exists():
        table.parent.mkdir(parents=True, exist_ok=True)
        table.write_text(intro + "\n".join(header) + "\n", encoding="utf8")
    if lines:
        text = table.read_text(encoding="utf8").rstrip("\n") + "\n" + "\n".join(lines) + "\n"
        table.write_text(text, encoding="utf8")


def sync():
    report = exams("build")
    rows = read_rows(TABLE)
    new = []
    for d, _, stem, items in notes(DIR):
        if d not in rows:
            pc = "" if "podcast" in items else "н/в"
            ar = "" if "article" in items else "н/в"
            new.append(f"| {d} | {doc_link(DIR, stem)} | {pc} | {ar} |  |")
    append_rows(TABLE, INTRO, HEADER, new)
    rows = read_rows(SH_TABLE)
    new = [f"| {d} | {doc_link(SH_DIR, stem)} |  |  |  |"
           for d, _, stem, _ in notes(SH_DIR, ["shadowing"]) if d not in rows]
    append_rows(SH_TABLE, SH_INTRO, SH_HEADER, new)
    report += exams("inbox")  # после того как строки дат уже есть
    try:
        import anki_export
        import skill_map
        report += [f"[map] обновлена карта: {x}" for x in skill_map.build()]
        cards = anki_export.build()
        if cards:
            report.append("[anki] обновлены таблицы learner/anki/: " + ", ".join(f"{k} {n}" for k, n in cards.items()))
    except Exception as e:
        report.append(f"[map/anki] ОШИБКА: {type(e).__name__}: {e}")
    return report


def empty(x):
    return x.strip().strip("-—–_ ") == ""


def closed(item, row):
    if "пропуск" in row[4].lower():
        return True
    cell = {"podcast": row[2], "article": row[3], "shadowing": row[3]}[item]
    return not empty(cell) and cell.strip().lower() != "н/в"


def missed_in_row(item, pool, rows):
    """Сколько последних выдач пункта подряд не закрыто."""
    n = 0
    for d, *_ in reversed(pool):
        if closed(item, rows.get(d, [d, "", "", "", ""])):
            break
        n += 1
    return n


def decide():
    """-> {пункт: (состояние, сообщение, короткая ли версия)}"""
    today = date.today().isoformat()
    main, sh = notes(DIR), notes(SH_DIR, ["shadowing"])
    res = {}
    wanted = TRACKS.get(profile_field("track"), TRACKS["full"])[1]
    for item, (label, table_name, what) in ITEMS.items():
        if item not in wanted:
            res[item] = ("SKIP", f"{label}: не входит в направление ученика.", False)
            continue
        pool = [n for n in (sh if item == "shadowing" else main) if item in n[3]]
        if not pool:
            res[item] = ("OK", f"{label}: выдавалось ещё не было — можно выдавать.", False)
            continue
        d, title, stem, _ = pool[-1]
        if d >= today:
            res[item] = ("DONE_TODAY", f"{label}: за {d} уже выдано («{title}»), второй раз не создавать.", False)
            continue
        rows = read_rows(SH_TABLE if item == "shadowing" else TABLE)
        row = rows.get(d, [d, "", "", "", ""])
        if closed(item, row):
            res[item] = ("OK", f"{label}: предыдущая выдача ({d}) закрыта — можно выдавать.", False)
            continue
        gap = (date.fromisoformat(today) - date.fromisoformat(d)).days
        limit = SKIP_DAYS if missed_in_row(item, pool, rows) < 2 else SKIP_DAYS_LONG
        if gap >= limit:
            res[item] = ("OK", (
                f"{label}: задание за {d} («{title}») не выполнено, прошло дней: {gap}. Оно больше не держит очередь: "
                f"сегодня выдаётся короткая версия. К старому можно вернуться в любой момент, ответ запишется."), True)
            continue
        res[item] = ("BLOCK", (
            f"{label}: задание за {d} («{title}») не выполнено — в таблице [[{table_name}]] нет {what}. "
            f"Новое придёт само через {limit - gap} дн. в короткой версии. Чтобы не ждать, откройте «Открыть экзамен.cmd» и пройдите "
            f"страницу «{stem}» (ответы запишутся в таблицу сами; можно вписать вручную или написать «пропуск» "
            f"в ячейке), затем запустите подборку снова."), False)
    return res


def summary(res):
    states = [s for s, *_ in res.values() if s != "SKIP"]
    if "OK" in states:
        return "OK"
    return "BLOCK" if "BLOCK" in states else "DONE_TODAY"


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    arg = sys.argv[1] if len(sys.argv) > 1 else "check"
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import setup_learner
    created = setup_learner.ensure()
    if created and arg == "--hook":
        print(f"[setup] созданы личные файлы ученика из шаблона: {len(created)}")
    report = sync()
    if arg == "sync":
        for line in report:
            print(line)
        return 0
    res = decide()
    blocked = [m for s, m, _ in res.values() if s == "BLOCK"]
    light = [item for item, r in res.items() if r[2]]
    if arg == "--hook":
        print(RULES)
        print(track_line())
        for line in report:
            print(line)
        for m in blocked:
            print("[daily-gate] " + m)
        return 0
    for line in report:
        print(line)
    print(f"GATE: {summary(res)}")
    for item, (s, *_) in res.items():
        print(f"GATE_{item.upper()}: {s}")
    print(f"LIGHT: {', '.join(light) or 'нет'}")
    if light:
        print()
        print("ОТПУЩЕНО (выдать короткую версию):")
        for item in light:
            print("- " + res[item][1])
    if blocked:
        print()
        print("НАПОМИНАНИЯ (пункты не выдаются):")
        for m in blocked:
            print("- " + m)
    return 0


if __name__ == "__main__":
    sys.exit(main())
