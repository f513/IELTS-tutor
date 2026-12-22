#!/usr/bin/env python3
"""Создаёт личные файлы ученика из templates/ (только недостающие, ничего не перезаписывает).

  python scripts/setup_learner.py

Вызывается сам при старте занятия (daily_gate.py) и сервера экзаменов. Все созданные файлы — в .gitignore.
"""
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COPY = {"templates/learner": "learner", "templates/learning": "Обучение"}
DIRS = ["learner/sessions", "learner/exams/spec", "Обучение/spec", "Обучение/Shadowing/spec"]


def ensure():
    made = []
    for src, dst in COPY.items():
        for p in sorted((ROOT / src).rglob("*")):
            target = ROOT / dst / p.relative_to(ROOT / src)
            if p.is_file() and not target.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(p, target)
                made.append(target.relative_to(ROOT).as_posix())
    for d in DIRS:
        (ROOT / d).mkdir(parents=True, exist_ok=True)
    return made


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    new = ensure()
    print("Создано файлов:", len(new)) if new else print("Всё уже на месте.")
