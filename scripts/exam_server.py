#!/usr/bin/env python3
"""Локальный сервер HTML-тренажёра: открывает экзамены и записывает ответы в хранилище.

  python scripts/exam_server.py [--open] [--port 8765]

Слушает только 127.0.0.1. Отдаёт страницы экзаменов (exam_build.ROOTS) и PDF/аудио из books/.
Единственная операция записи — POST /api/submit (см. exam_build.save_result).
"""
import argparse
import html
import json
import shutil
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit
from urllib.request import urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent))
import exam_build as eb  # noqa: E402

MARK = "IELTS-EXAM-SERVER"
MAX_BODY = 300_000
BOOK_TYPES = {".pdf": "application/pdf", ".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".wav": "audio/wav",
              ".ogg": "audio/ogg"}


def allowed_file(url_path):
    """Путь из URL -> (файл, content-type) или None."""
    rel = unquote(url_path).lstrip("/")
    if not rel or "\\" in rel or ":" in rel or "\x00" in rel:
        return None
    target = (eb.ROOT / rel).resolve()
    if not target.is_file():
        return None
    suffix = target.suffix.lower()
    if suffix == ".html" and target.parent in [(eb.ROOT / r).resolve() for r in eb.ROOTS]:
        return target, "text/html; charset=utf-8"
    if suffix in BOOK_TYPES and (eb.ROOT / "books").resolve() in target.parents:
        return target, BOOK_TYPES[suffix]
    return None


def index_page():
    _, errors = eb.build_all()
    groups = {}
    for sp in eb.spec_files():
        out = eb.html_path(sp)
        if out.exists():
            groups.setdefault(sp.parent.parent.relative_to(eb.ROOT).as_posix(), []).append(out)
    names = {"Обучение": "Подкаст и статья дня", "Обучение/Shadowing": "Shadowing и тезис",
             "learner/exams": "Пробники и тренировки", "learner/diagnostic": "Входная диагностика"}
    body = [f"<!-- {MARK} --><h1>IELTS: экзамены</h1><p>Страницы открыты через локальный сервер: ответы после "
            "отправки записываются в хранилище сами. Окно сервера не закрывайте, пока решаете.</p>"]
    for key in eb.ROOTS:
        if key not in groups:
            continue
        body.append(f"<h2>{names.get(key, key)}</h2><ul>")
        for f in sorted(groups[key], reverse=True):
            href = "/" + quote(f.relative_to(eb.ROOT).as_posix())
            body.append(f'<li><a href="{href}">{html.escape(f.stem)}</a></li>')
        body.append("</ul>")
    if not groups:
        body.append("<p>Экзаменов пока нет.</p>")
    if errors:
        body.append("<h2>Не собраны</h2><ul>" + "".join(f"<li>{html.escape(e)}</li>" for e in errors) + "</ul>")
    return ("<!doctype html><html lang=ru><meta charset=utf-8><title>IELTS: экзамены</title>"
            "<style>body{font:17px/1.6 Arial,sans-serif;max-width:760px;margin:30px auto;padding:0 16px}</style>"
            "<body>" + "".join(body))


class Handler(BaseHTTPRequestHandler):
    server_version = "IELTSExam/1.0"

    def log_message(self, fmt, *args):
        pass

    def local_host(self):
        port = self.server.server_address[1]
        return self.headers.get("Host", "") in (f"127.0.0.1:{port}", f"localhost:{port}")

    def send_body(self, code, body, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def reply(self, code, obj):
        self.send_body(code, json.dumps(obj, ensure_ascii=False).encode("utf8"), "application/json; charset=utf-8")

    def do_GET(self):
        if not self.local_host():
            return self.reply(403, {"error": "только локальный доступ"})
        path = urlsplit(self.path).path
        if path == "/":
            return self.send_body(200, index_page().encode("utf8"), "text/html; charset=utf-8")
        found = allowed_file(path)
        if not found:
            return self.send_body(404, "Не найдено".encode("utf8"), "text/plain; charset=utf-8")
        target, ctype = found
        try:
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(target.stat().st_size))
            self.send_header("Cache-Control", "no-cache")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            with target.open("rb") as f:
                shutil.copyfileobj(f, self.wfile)
        except ConnectionError:
            pass

    def do_POST(self):
        port = self.server.server_address[1]
        origin_ok = self.headers.get("Origin", "") in (f"http://127.0.0.1:{port}", f"http://localhost:{port}")
        if not (self.local_host() and origin_ok):
            return self.reply(403, {"error": "запрос не со страницы экзамена"})
        if urlsplit(self.path).path != "/api/submit":
            return self.reply(404, {"error": "нет такого адреса"})
        if not self.headers.get("Content-Type", "").startswith("application/json"):
            return self.reply(415, {"error": "нужен JSON"})
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if not 0 < length <= MAX_BODY:
            return self.reply(413, {"error": "неверный размер запроса"})
        try:
            self.reply(200, eb.save_result(json.loads(self.rfile.read(length).decode("utf8"))))
        except PermissionError:
            self.reply(500, {"error": "файл занят другой программой, повторите"})
        except Exception as e:
            self.reply(400, {"error": str(e)})


def already_running(url):
    try:
        with urlopen(url, timeout=2) as r:
            return MARK in r.read().decode("utf8", "replace")
    except OSError:
        return False


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--open", action="store_true", help="открыть список экзаменов в браузере")
    args = ap.parse_args()
    import setup_learner
    setup_learner.ensure()
    url = f"http://127.0.0.1:{args.port}/"
    if already_running(url):
        print("Сервер уже запущен:", url)
        if args.open:
            webbrowser.open(url)
        return 0
    try:
        server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    except OSError as e:
        print(f"Не удалось занять порт {args.port}: {e}. Запустите с другим: --port 8766")
        return 1
    print(f"Экзамены: {url}\nНе закрывайте это окно, пока решаете. Остановить: Ctrl+C.", flush=True)
    if args.open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
