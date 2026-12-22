#!/usr/bin/env python3
"""Карта сильных и слабых типов вопросов Listening и Reading по результатам экзаменов.

  python scripts/skill_map.py                                   пересобрать карты (это же делает daily_gate.py sync)
  python scripts/skill_map.py check "<результат.json>" --wrong 3,7
        бланк без ключа (книга ученика): записать проверку тьютора; --wrong "" = всё верно

Пишет learner/карты/Listening.md и Reading.md. Считается только первая сдача каждого экзамена.
"""
import argparse
import json
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import exam_build as eb  # noqa: E402

OUT = eb.ROOT / "learner" / "карты"
MIN_DATA, FIRM = 4, 8  # меньше 4 вопросов — вывода нет, меньше 8 — вывод предварительный
STRONG, WEAK = 80, 60


def attempts():
    """Первые сдачи: [(когда, навык, (экзамен, раздел), marks)] по времени сдачи."""
    seen, out = set(), []
    for r in eb.ROOTS:
        for f in (eb.ROOT / r / "Результаты").glob("*.json"):
            try:
                d = json.loads(f.read_text(encoding="utf-8-sig"))
                when = str(d.get("submitted_at") or f.stat().st_mtime_ns)
                out.append((when, d["skill"], (d["exam_id"], d["section_id"]), d["marks"]))
            except (OSError, ValueError, KeyError, TypeError):
                continue
    out.sort(key=lambda x: x[0])
    return [x for x in out if x[3] and not (x[2] in seen or seen.add(x[2]))]


def status(got, total):
    if total < MIN_DATA:
        return "мало данных"
    p = 100 * got / total
    s = "сильный" if p >= STRONG else "слабый" if p < WEAK else "средний"
    return s if total >= FIRM else s + " (предв.)"


def table(skill, rows):
    per = defaultdict(list)  # тип -> [(верно, всего) за экзамен]
    for _, _, _, marks in rows:
        one = defaultdict(lambda: [0, 0])
        for m in marks:
            t = m.get("type") or "Тип не указан"
            one[t][0] += m["got"]
            one[t][1] += m["max"]
        for t, (g, n) in one.items():
            per[t].append((g, n))
    data = []
    for t, xs in per.items():
        g, n = sum(x[0] for x in xs), sum(x[1] for x in xs)
        last = xs[-2:]
        ok = len(last) == 2 and all(x[1] >= MIN_DATA and x[0] / x[1] >= STRONG / 100 for x in last)
        data.append((n < MIN_DATA, g / n, t, g, n, ", ".join(f"{a}/{b}" for a, b in last), "освоен" if ok else status(g, n)))
    data.sort()
    L = ["---", "type: map", f"skill: {skill}", f"updated: {date.today().isoformat()}", "tags: [ielts/learner]", "---",
         f"# Карта {skill.title()}: типы вопросов", "",
         "Строится автоматически по сданным экзаменам, руками не править. Слабые сверху.", "",
         "| Тип вопроса | Верно | % | Последние две | Вывод |", "|---|---|---|---|---|"]
    L += [f"| {t} | {g}/{n} | {round(100 * p)} | {last} | {s} |" for _, p, t, g, n, last, s in data]
    rest = [t for t in eb.IELTS_TYPES[skill] if t not in per]
    if rest:
        L += ["", "**Ещё не проверялись:** " + ", ".join(rest) + "."]
    L += ["", f"Сильный — от {STRONG}%, слабый — ниже {WEAK}%. «Предв.» — меньше {FIRM} вопросов. "
          f"Освоен — две последние проверки от {STRONG}%. Это тренировочная статистика, не балл IELTS."]
    return "\n".join(L) + "\n"


def same(a, b):
    drop = lambda s: [x for x in s.splitlines() if not x.startswith("updated:")]
    return drop(a) == drop(b)


def build():
    rows, made = attempts(), []
    for skill in eb.IELTS_TYPES:
        mine = [r for r in rows if r[1] == skill]
        if not mine:
            continue
        p, text = OUT / f"{skill.title()}.md", table(skill, mine)
        if not p.exists() or not same(p.read_text(encoding="utf8"), text):
            OUT.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf8")
            made.append(p.relative_to(eb.ROOT).as_posix())
    return made


def check(path, wrong):
    p = Path(path)
    p = p if p.is_absolute() else eb.ROOT / p
    res = json.loads(p.read_text(encoding="utf-8-sig"))
    sp, spec = eb.find_spec(res["exam_id"])
    if sp is None:
        raise SystemExit("не найдено описание экзамена " + str(res["exam_id"]))
    sec = next(s for s in eb.prepare(spec, sp)["sections"] if s["id"] == res["section_id"])
    numbers = {q["n"] for part in sec["parts"] for g in part["groups"] for q in g["questions"]}
    bad = {int(x) for x in wrong.split(",") if x.strip()}
    if bad - numbers:
        raise SystemExit(f"таких номеров нет в разделе: {sorted(bad - numbers)}")
    res["skill"], res["marks"] = sec["skill"], eb.grade(sec, res, bad)
    p.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf8")
    print(f"Верно: {sum(m['got'] for m in res['marks'])} из {sum(m['max'] for m in res['marks'])}")


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    cmd = ap.add_subparsers(dest="cmd")
    c = cmd.add_parser("check")
    c.add_argument("result")
    c.add_argument("--wrong", required=True)
    a = ap.parse_args()
    if a.cmd == "check":
        check(a.result, a.wrong)
    print("Обновлено:", ", ".join(build()) or "изменений нет")


if __name__ == "__main__":
    main()
