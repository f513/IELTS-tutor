#!/usr/bin/env python3
"""План входной диагностики: 3 мок-теста из частей Cambridge с минимумом повторов типов вопросов.

Мок = Listening (4 части) + Reading (3 текста) + Writing (Task 1 + Task 2). Части берутся из
question-bank/bank.json (только полностью проиндексированные, без типа «Не определён»), Writing — из
question-bank/writing-bank.json. Подбор: случайный поиск с фиксированным seed; цель — охватить как можно
больше разных типов и повторять как можно меньше (строго «без повторов» невозможно: в одной части 2–4 типа,
а всего типов 11–14).

Пишет в learner/diagnostic/ (данные ученика, не публиковать):
  План диагностики.md, plan.json, spec/Мок N.json -> HTML-экзамены «Мок N.html» (см. scripts/exam_assets/SPEC.md),
  README.md (хаб; только если нет)
Не перезаписывает существующий plan.json и описания моков без --force. Страницы строятся только в learner/diagnostic/
(для проверки скопируйте scripts/ и question-bank/ в черновую папку и запустите там).

Использование:
  python scripts/build_diagnostic.py [--module academic|gt] [--min-book 10] [--exclude-books 18,19] [--seed 7] [--force]
"""
import argparse
import collections
import json
import random
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BANK = ROOT / "question-bank" / "bank.json"
WBANK = ROOT / "question-bank" / "writing-bank.json"
OUT = ROOT / "learner" / "diagnostic"
TODAY = date.today().isoformat()
UNKNOWN = "Не определён"
MOCKS = 3
PARTS = {"Listening": 4, "Reading": 3}
FULL = {"Listening": (10,), "Reading": (13, 14)}
# Writing: типы по мокам (порядок = мок 1, 2, 3). Остальные типы в диагностику не входят (см. План).
W1_ACADEMIC = ["Task 1 · Mixed charts", "Task 1 · Process / diagram", "Task 1 · Map / plan"]
W1_GT = ["Task 1 GT · Letter"] * 3
W2 = ["Task 2 · Opinion (agree / disagree)", "Task 2 · Discuss both views + opinion", "Task 2 · Problem / causes / solutions"]


def units_for(skill, bank, min_book, excl):
    by = collections.defaultdict(list)
    for x in bank:
        if x["skill"] == skill and x.get("part") and x["book"] >= min_book and x["book"] not in excl:
            by[(x["book"], x["test"], x["part"])].append(x)
    out = {}
    for k, bl in by.items():
        if any(b["type"] == UNKNOWN for b in bl):
            continue
        if sum(b["q_to"] - b["q_from"] + 1 for b in bl) not in FULL[skill]:
            continue
        out[k] = sorted(bl, key=lambda b: b["q_from"])
    return out


def score(assign, units):
    types = collections.Counter()
    per_mock = collections.defaultdict(collections.Counter)
    tests = collections.Counter()
    for (m, p), k in assign.items():
        ts = {b["type"] for b in units[k]}
        for t in ts:
            types[t] += 1
            per_mock[m][t] += 1
        tests[(k[0], k[1])] += 1
    rep = sum(c - 1 for c in types.values())
    in_mock = sum(c - 1 for pm in per_mock.values() for c in pm.values())
    dup_tests = sum(c - 1 for c in tests.values())
    return 6 * len(types) - 3 * rep - 1 * in_mock - 50 * dup_tests


def search(skill, units, rng, restarts=40, steps=4000):
    parts = PARTS[skill]
    cand = {p: [k for k in units if k[2] == p] for p in range(1, parts + 1)}
    slots = [(m, p) for m in range(MOCKS) for p in range(1, parts + 1)]
    best, best_s = None, -10 ** 9
    for _ in range(restarts):
        cur = {s: rng.choice(cand[s[1]]) for s in slots}
        cs = score(cur, units)
        for _ in range(steps):
            s = rng.choice(slots)
            old = cur[s]
            cur[s] = rng.choice(cand[s[1]])
            ns = score(cur, units)
            if ns >= cs:
                cs = ns
            else:
                cur[s] = old
        if cs > best_s:
            best, best_s = dict(cur), cs
    return best


def pick_writing(wbank, module, min_book, excl, rng):
    t1 = W1_GT if module == "gt" else W1_ACADEMIC
    used, out = set(), []
    for m in range(MOCKS):
        pair = {}
        for key, want in (("task1", t1[m]), ("task2", W2[m])):
            pool = [x for x in wbank if x["type"] == want and x["book"] >= min_book and x["book"] not in excl
                    and (x["book"], x["test"]) not in used]
            if not pool:
                pool = [x for x in wbank if x["type"] == want and x["book"] not in excl and (x["book"], x["test"]) not in used]
            if not pool:
                raise SystemExit(f"Нет заданий Writing типа «{want}» при текущих ограничениях")
            x = rng.choice(pool)
            used.add((x["book"], x["test"]))
            pair[key] = x
        out.append(pair)
    return out


def build(args):
    bank = json.loads(BANK.read_text(encoding="utf8"))
    wbank = json.loads(WBANK.read_text(encoding="utf8"))
    excl = {int(x) for x in args.exclude_books.split(",") if x.strip()}
    rng = random.Random(args.seed)
    plan = {"created": TODAY, "module": args.module, "seed": args.seed, "min_book": args.min_book,
            "exclude_books": sorted(excl), "mocks": [{} for _ in range(MOCKS)], "coverage": {}}
    for skill in PARTS:
        units = units_for(skill, bank, args.min_book, excl)
        assign = search(skill, units, rng)
        types_all = sorted({b["type"] for bl in units.values() for b in bl})
        cnt = collections.Counter()
        for m in range(MOCKS):
            parts = []
            for p in range(1, PARTS[skill] + 1):
                k = assign[(m, p)]
                bl = units[k]
                parts.append({"book": k[0], "test": k[1], "part": k[2], "pdf": bl[0]["pdf"],
                              "blocks": [{"q_from": b["q_from"], "q_to": b["q_to"], "type": b["type"], "page": b["page"]} for b in bl]})
                for t in {b["type"] for b in bl}:
                    cnt[t] += 1
            plan["mocks"][m][skill.lower()] = parts
        plan["coverage"][skill] = {"types_total": types_all, "count": dict(cnt),
                                   "missing": [t for t in types_all if t not in cnt],
                                   "repeats": sum(c - 1 for c in cnt.values())}
    for m, pair in enumerate(pick_writing(wbank, args.module, args.min_book, excl, rng)):
        plan["mocks"][m]["writing"] = pair
    return plan


def render_plan(plan):
    L = ["---", "tags: [ielts/диагностика]", f"updated: {TODAY}", "---", "# План входной диагностики: 3 мок-теста", "",
         f"Модуль: **{'General Training' if plan['module'] == 'gt' else 'Academic'}** · собрано {plan['created']} (seed {plan['seed']}, книги ≥ {plan['min_book']}"
         + (f", исключены {plan['exclude_books']}" if plan["exclude_books"] else "") + "). Хаб: [[README]].", "",
         "**Как проходить.** Каждый мок = Listening (4 части, ≈ 40 мин с переносом) + Reading (3 текста, 60 мин) + Writing (Task 1 + Task 2, 60 мин). "
         "Решайте сами, без подсказок и словарей; можно разбить по дням (L+R в один день, Writing в другой). Каждый мок — HTML-экзамен: "
         "откройте его через «Открыть экзамен.cmd» в корне хранилища (раздел «Входная диагностика»). Слева страница PDF из `books/`, справа бланк или редактор, таймер идёт сам, "
         "ответы после отправки сохраняются в папку `Результаты/` рядом с этим файлом. Для Listening нужны **аудиозаписи** соответствующих тестов Cambridge — проверьте, что они у вас есть; "
         "без аудио раздел Listening диагностику не даст (чтение скрипта — это Reading). Нумерация вопросов — как в книге (мок собран из частей разных книг).", ""]
    for m, mock in enumerate(plan["mocks"], 1):
        L += [f"## Мок {m}", ""]
        for skill, title in (("listening", "Listening"), ("reading", "Reading")):
            L += [f"### {title}", "", "| Часть | Книга · тест | Вопросы | Тип | Стр. PDF |", "|---|---|---|---|---|"]
            for part in mock[skill]:
                for b in part["blocks"]:
                    L.append(f"| {part['part']} | Cambridge {part['book']} · Test {part['test']} | {b['q_from']}–{b['q_to']} | {b['type']} | {b['page']} |")
            L.append("")
        w = mock["writing"]
        L += ["### Writing", "", "| Задание | Книга · тест | Тип | Стр. PDF |", "|---|---|---|---|",
              f"| Task 1 | Cambridge {w['task1']['book']} · Test {w['task1']['test']} | {w['task1']['type']} | {w['task1']['page']} |",
              f"| Task 2 | Cambridge {w['task2']['book']} · Test {w['task2']['test']} | {w['task2']['type']} | {w['task2']['page']} |", ""]
    L += ["## Охват типов вопросов", "",
          "Строго «без повторов» невозможно: в одной части 2–4 типа заданий, а всего типов 11–14. Подбор минимизирует повторы и стремится охватить все основные типы.", ""]
    for skill, c in plan["coverage"].items():
        L += [f"**{skill}:** типов в индексе — {len(c['types_total'])}, встретится — {len(c['count'])}, повторов суммарно — {c['repeats']}."]
        L += ["", "| Тип | Сколько раз в трёх моках |", "|---|---|"]
        L += [f"| {t} | {n} |" for t, n in sorted(c["count"].items(), key=lambda x: (-x[1], x[0]))]
        if c["missing"]:
            L += ["", "Не вошли (будут в программе тренировки): " + ", ".join(c["missing"]) + "."]
        L.append("")
    L += ["**Writing:** в трёх моках — разные типы Task 1 и Task 2 "
          + ("(Task 1 GT · Letter ×3)" if plan["module"] == "gt" else "(диаграммы / процесс / карта)")
          + "; не вошли: Advantages/disadvantages, Two-part question и прочие типы Task 2 — их проверит программа тренировки.", "",
          "> Индекс собран по OCR и может содержать неточности: тьютор сверяет номера вопросов со страницей PDF перед моком.", ""]
    return "\n".join(L)


def exam_spec(plan, m):
    """Описание HTML-экзамена одного мока (формат: scripts/exam_assets/SPEC.md).
    Текст заданий не копируется: страница показывает PDF из books/, ответы вписываются в бланк."""
    mock = plan["mocks"][m]
    sheet_note = ("**Уверенность:** `✓` уверен, `?` сомневался, `г` угадал. В «что помешало» пишите причину "
                  "(не нашёл место, не расслышал, не знал слово): так точнее находятся слабые места.")
    sections = []
    for skill, title, minutes in (("listening", "Listening", 40), ("reading", "Reading", 60)):
        numbers = [n for part in mock[skill] for b in part["blocks"] for n in range(b["q_from"], b["q_to"] + 1)]
        clash = len(numbers) != len(set(numbers))  # части из разных книг: номера могут совпасть
        parts = []
        for i, part in enumerate(mock[skill], 1):
            unit = "Part" if skill == "listening" else "Passage"
            p = {"part_title": f"{unit} {i}",
                 "banner": f"Cambridge {part['book']}, Test {part['test']}, {unit} {part['part']}. Номера вопросов — как в книге.",
                 "pdf": {"path": f"books/{part['pdf']}", "page": part["blocks"][0]["page"]},
                 "groups": [{"type": "sheet", "from": b["q_from"], "to": b["q_to"], "offset": 100 * i if clash else 0,
                             "title": f"Questions {b['q_from']}–{b['q_to']}", "ielts_type": b["type"] if b["type"] != "Не определён" else "",
                             "instructions": f"Тип: {b['type']} (стр. PDF {b['page']})."} for b in part["blocks"]]}
            if skill == "listening":
                p["audio"] = {"file": True}
            parts.append(p)
        intro = sheet_note + ("\n\nДля каждой части выберите **свой аудиофайл** Cambridge этой части. Без аудио раздел "
                              "не проходите: чтение скрипта — это уже Reading." if skill == "listening" else "")
        sections.append({"skill": skill, "title": title, "minutes": minutes, "intro": intro, "parts": parts})
    tasks = []
    for i, (key, words_min) in enumerate((("task1", 150), ("task2", 250)), 1):
        w = mock["writing"][key]
        tasks.append({"part_title": f"Task {i}", "banner": f"Cambridge {w['book']}, Test {w['test']}. "
                      f"You should spend about {20 * i} minutes on this task. Write at least {words_min} words.",
                      "pdf": {"path": f"books/{w['pdf']}", "page": w["page"]}, "min_words": words_min,
                      "prompt": f"**Writing Task {i}.** Задание на странице PDF {w['page']} ниже."})
    sections.append({"skill": "writing", "title": "Writing", "minutes": 60, "parts": tasks,
                     "intro": "Task 1 ≈ 20 минут, Task 2 ≈ 40 минут. Без словарей и подсказок."})
    return {"id": f"diagnostic-{plan['created']}-seed{plan['seed']}-mock{m + 1}", "date": plan["created"],
            "title": f"Входная диагностика: мок {m + 1}",
            "intro": "Решайте сами, без ключей и словарей; разделы можно проходить в разные дни. "
                     "Ключи не открывайте: ответы проверит тьютор.", "sections": sections}


def write_specs(plan, force=False):
    """Пишет описания моков и собирает HTML. Существующие описания не перезаписывает без --force."""
    spec_dir = OUT / "spec"
    spec_dir.mkdir(parents=True, exist_ok=True)
    made = []
    for m in range(MOCKS):
        p = spec_dir / f"Мок {m + 1}.json"
        if force or not p.exists():
            p.write_text(json.dumps(exam_spec(plan, m), ensure_ascii=False, indent=1), encoding="utf8")
            made.append(p.name)
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import exam_build
    _, errors = exam_build.build_all()
    for e in errors:
        print("ОШИБКА сборки:", e)
    return made


HUB = """---
tags: [ielts/диагностика, ielts/learner]
updated: {today}
---
# Входная диагностика

Три мок-теста (Listening + Reading + Writing), которые ученик проходит самостоятельно **до начала обучения**, чтобы построить индивидуальную программу. Speaking — отдельное направление: оценивается словарь, а обучение идёт через shadowing и word-лист (методика: `.claude/skills/ielts-tutor/references/diagnostic.md`).

**Как открыть:** «Открыть экзамен.cmd» в корне хранилища → «Входная диагностика» ([[Обучение/Тренажёр экзамена|как работает тренажёр]]). Ответы сохраняются в папку `Результаты/`.

| Мок | Экзамен | Listening | Reading | Writing | Дата |
|---|---|---|---|---|---|
| 1 | [Мок 1](<Мок 1.html>) | не пройден | не пройден | не пройден |  |
| 2 | [Мок 2](<Мок 2.html>) | не пройден | не пройден | не пройден |  |
| 3 | [Мок 3](<Мок 3.html>) | не пройден | не пройден | не пройден |  |

- План и охват типов вопросов: [[План диагностики]].
- Результаты и разбор ошибок: [[Результаты]] (создаёт тьютор после проверки).
- Индивидуальная программа: [[learner/program|Программа]] (создаёт тьютор по результатам).

← [[learner/README|Ученик]]
"""


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--module", choices=["academic", "gt"], default="academic")
    ap.add_argument("--min-book", type=int, default=10)
    ap.add_argument("--exclude-books", default="")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if (OUT / "plan.json").exists() and not args.force:
        made = write_specs(json.loads((OUT / "plan.json").read_text(encoding="utf8")))
        print("plan.json уже есть — план не пересобираю (нужен --force). Недостающие экзамены:", made or "не требуются")
        return 0
    plan = build(args)
    (OUT / "plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf8")
    (OUT / "План диагностики.md").write_text(render_plan(plan), encoding="utf8")
    made = write_specs(plan, force=args.force)
    hub = OUT / "README.md"
    if not hub.exists() or "<!-- stub" in hub.read_text(encoding="utf8"):
        hub.write_text(HUB.format(today=TODAY), encoding="utf8")
    print("План собран:", ", ".join(f"{s}: типов {len(c['count'])}/{len(c['types_total'])}, повторов {c['repeats']}" for s, c in plan["coverage"].items()))
    print("HTML-экзамены:", made or "уже были")
    return 0


if __name__ == "__main__":
    sys.exit(main())
