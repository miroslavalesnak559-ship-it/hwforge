"""HWForge — запуск из папки или архива Python."""

import argparse
import json
import os
import re
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from importlib.resources import files
from forge.engine import Project, ollama
from functools import partial
from getpass import getpass


def startup():
    parser = argparse.ArgumentParser(description="Локальная мастерская HWForge")
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--data", type=Path)
    parser.add_argument(
        "--openrouter",
        action="store_true",
        help="Ввести ключ OpenRouter для этого сеанса",
    )
    args = parser.parse_args()
    key = (
        getpass("Ключ OpenRouter (ввод скрыт): ").strip()
        if args.openrouter
        else os.environ.pop("OPENROUTER_API_KEY", "").strip()
    )
    if key and not re.fullmatch("[A-Za-z0-9._-]+", key):
        parser.error("Недопустимые знаки в ключе")
    root = args.data or Path(sys.argv[0]).resolve().parent / "HWForge-projects"
    root.mkdir(parents=True, exist_ok=True)
    root = root.resolve()
    jobs = {}
    lock = threading.Lock()

    def state(directory):
        data = json.loads((directory / "state.json").read_text(encoding="utf-8"))
        if data["status"] == "running" and not jobs.get(data["id"], False):
            data.update(
                status="blocked",
                error="Предыдущий сеанс прерван. Запустите проект заново.",
            )
        return data

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, data, kind="application/json", status=200, download=None):
            if not isinstance(data, bytes):
                data = json.dumps(data, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; style-src 'self' 'unsafe-inline'; img-src 'self' data:",
            )
            self.send_header("X-Content-Type-Options", "nosniff")
            if download:
                self.send_header(
                    "Content-Disposition", f'attachment; filename="{download}"'
                )
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.headers.get("Host") != addr:
                return self.reply({}, status=403)
            path = self.path.split("?")[0]
            if path in ("/", "/app.js", "/style.css"):
                resource = "index.html" if path == "/" else path[1:]
                return self.reply(
                    files("forge").joinpath("ui").joinpath(resource).read_bytes(),
                    {
                        "/": "text/html",
                        "/app.js": "text/javascript",
                        "/style.css": "text/css",
                    }[path]
                    + "; charset=utf-8",
                )
            if path == "/api/projects":
                result = []
                for p in root.iterdir():
                    if not re.fullmatch("[0-9a-f]{32}", p.name) or p.is_symlink():
                        continue
                    try:
                        r = state(p)
                        result.append(
                            {k: r[k] for k in ["id", "created", "params", "status"]}
                        )
                    except (ValueError, OSError, KeyError):
                        continue
                return self.reply(
                    sorted(result, key=lambda x: x["created"], reverse=True)
                )
            m = re.fullmatch(
                r"/api/projects/([0-9a-f]{32})(?:/(download|file/([0-9]+)))?", path
            )
            if m:
                d = root / m[1]
                if d.is_symlink() or not (d / "state.json").is_file():
                    return self.reply({}, status=404)
                st = state(d)
                if not m[2]:
                    return self.reply(st)
                if m[2] == "download" and st["status"] == "done":
                    return self.reply(
                        (d / "project.zip").read_bytes(),
                        "application/zip",
                        download="HWForge-" + m[1][:8] + ".zip",
                    )
                if m[3] and len(m[3]) < 6 and int(m[3]) < len(st["files"]):
                    name = st["files"][int(m[3])]
                    f = (d / "project" / name).resolve()
                    if (d / "project") not in f.parents or not f.is_file():
                        return self.reply({}, status=404)
                    if f.suffix == ".stl":
                        return self.reply(
                            f.read_bytes(),
                            "application/octet-stream",
                            download="panel.stl",
                        )
                    return self.reply(
                        f.read_bytes(),
                        "image/svg+xml"
                        if f.suffix == ".svg"
                        else "text/plain; charset=utf-8",
                    )
            return self.reply({}, status=404)

        def do_POST(self):
            if (
                self.headers.get("Host") != addr
                or self.headers.get("Origin") != "http://" + addr
                or self.headers.get("X-HWForge") != "local"
            ):
                return self.reply({}, status=403)
            if self.path != "/api/projects":
                return self.reply({}, status=404)
            try:
                n = int(self.headers.get("Content-Length", "0"))
                if not 0 < n <= 20000:
                    raise ValueError("Проверьте объём запроса")
                request = json.loads(self.rfile.read(n))
                with lock:
                    if len(jobs) >= 3:
                        raise ValueError(
                            "Дождитесь завершения одного из трёх запусков."
                        )
                    provider = ollama
                    if isinstance(request, dict) and request.get("mode") == "router":
                        if not key:
                            raise ValueError(
                                "Запустите HWForge с параметром --openrouter и введите свой ключ в терминале."
                            )
                        provider = partial(ollama, router_key=key)
                    job = Project(root, request, provider)

                    def execute():
                        try:
                            job.run()
                        finally:
                            with lock:
                                jobs.pop(job.id, None)

                    jobs[job.id] = True
                    threading.Thread(target=execute, daemon=True).start()
                self.reply({"id": job.id}, status=201)
            except (ValueError, TypeError) as e:
                self.reply({"error": str(e)}, status=400)

    httpd = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    addr = f"127.0.0.1:{httpd.server_port}"
    print(f"HWForge   http://{addr}/\nПроекты: {root}\nОстановить: Ctrl+C", flush=True)
    if not args.no_browser:
        threading.Timer(0.4, webbrowser.open, args=("http://" + addr + "/",)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    startup()
