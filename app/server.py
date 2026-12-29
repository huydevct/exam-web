"""Small website for the mock exams. Standard library only."""
import json
import re
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from . import cleanup, core

INDEX = Path(__file__).parent / "static" / "index.html"
LOCAL = {"localhost", "127.0.0.1"}


def need_open(n):
    if core.solution_locked(n):
        raise core.ExamError("Đang ở chế độ thi thử: nộp bài xong mới xem được.")


def exam(n):
    core.load(n)
    p = core.paper(n)
    return {"intro": p[0], "tasks": {k: v for k, v in p.items() if k}, "attempt": core.attempt(n)}


def solution(n, k):
    core.task_or_error(n, k)
    need_open(n)
    return {"markdown": core.solutions(n)[k]}


def start(b):
    core.start(b["exam"], b["mode"])
    return {}


def redo(b):
    core.redo(b["exam"], b["task"])
    return {}


def grade_task(b):
    need_open(b["exam"])
    return core.grade(b["exam"], b["task"])[0]


def clean(b):
    """One exam, or all practice data when no exam is given."""
    if "exam" in b:
        cleanup.clean_exam(b["exam"])
        return {}
    return {"deleted": cleanup.sweep(keep_done=0, keep_open=0)}


GET = [
    (r"/api/state", lambda: {**core.overview(), "keep_done": cleanup.KEEP_DONE, "keep_open": cleanup.KEEP_OPEN}),
    (r"/api/guide", lambda: {"markdown": (core.ROOT / "docs/ON-TAP.md").read_text()}),
    (r"/api/exam/(\d+)", exam),
    (r"/api/solution/(\d+)/(\d+)", solution),
]
POST = {
    "/api/run": lambda b: core.run_user_sql(b["sql"]),
    "/api/start": start,
    "/api/redo": redo,
    "/api/clean": clean,
    "/api/grade": grade_task,
    "/api/submit": lambda b: core.submit(b["exam"]),
}


class Handler(BaseHTTPRequestHandler):
    def reply(self, code, body, kind="application/json; charset=utf-8"):
        data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def trusted(self):
        """Only pages opened from this machine may call us, not other websites in the browser."""
        host = self.headers.get("Host", "")
        origin = self.headers.get("Origin")
        return urlparse("//" + host).hostname in LOCAL and (not origin or urlparse(origin).netloc == host)

    def handle_call(self, fn, *args):
        try:
            self.reply(200, fn(*args))
        except core.ExamError as e:
            self.reply(400, {"error": str(e)})
        except (KeyError, TypeError, ValueError) as e:
            traceback.print_exc()
            self.reply(400, {"error": f"bad request: {e}"})
        except BrokenPipeError:
            pass
        except Exception as e:
            traceback.print_exc()
            self.reply(500, {"error": str(e)})

    def do_GET(self):
        if not self.trusted():
            return self.reply(403, {"error": "forbidden"})
        path = urlparse(self.path).path
        if path == "/":
            return self.reply(200, INDEX.read_bytes(), "text/html; charset=utf-8")
        for pattern, fn in GET:
            m = re.fullmatch(pattern, path)
            if m:
                return self.handle_call(fn, *map(int, m.groups()))
        self.reply(404, {"error": "not found"})

    def do_POST(self):
        if not self.trusted() or not self.headers.get("Content-Type", "").startswith("application/json"):
            return self.reply(403, {"error": "forbidden"})
        fn = POST.get(urlparse(self.path).path)
        if not fn:
            return self.reply(404, {"error": "not found"})
        raw = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        self.handle_call(lambda: fn(json.loads(raw)))

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    print("Website is ready")
    cleanup.run_in_background()
    ThreadingHTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
