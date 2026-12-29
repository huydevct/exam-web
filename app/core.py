"""Exam logic shared by the website and the command line."""
import contextlib
import fcntl
import importlib.util
import json
import os
import re
import subprocess
import threading
import time
from pathlib import Path

from .checks import CH

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("EXAM_DATA", "/data"))
FILES_DIR = "/var/lib/clickhouse/user_files"
DURATION = 2 * 3600
PASS_MARK = 70
MAX_OUTPUT = 300_000
LOCK = threading.RLock()  # one setup or grading at a time


class ExamError(Exception):
    pass


# ---- content ------------------------------------------------------------
def exam_ids():
    return sorted(int(d.name) for d in (ROOT / "exams").iterdir() if d.name.isdigit())


def load(n):
    if n not in exam_ids():
        raise ExamError(f"there is no exam {n}")
    spec = importlib.util.spec_from_file_location(f"exam{n}", ROOT / f"exams/{n}/checks.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def sections(path, pattern):
    """Split a file into {task number: text}; key 0 is the text before the first task."""
    out, cur = {0: []}, 0
    for line in path.read_text().splitlines():
        m = re.match(pattern, line)
        if m:
            cur = int(m.group(1))
            out[cur] = []
        out[cur].append(line)
    return {k: "\n".join(v).strip() for k, v in out.items()}


def setup_sql(n): return sections(ROOT / f"exams/{n}/setup.sql", r"-- @task (\d+)")
def paper(n): return sections(ROOT / f"exams/{n}/EXAM.md", r"## Task (\d+)")
def solutions(n): return sections(ROOT / f"exams/{n}/SOLUTION.md", r"## Task (\d+)")


def task_or_error(n, k):
    mod = load(n)
    if k not in mod.TASKS:
        raise ExamError(f"exam {n} has no task {k}")
    return mod


# ---- running SQL --------------------------------------------------------
def client(sql, timeout=120, extra=()):
    """Run statements with clickhouse-client. Returns (ok, stdout, stderr)."""
    try:
        r = subprocess.run(
            ["clickhouse-client", "--host", "clickhouse", "--multiquery", *extra],
            input=sql.encode(), capture_output=True, cwd=FILES_DIR, timeout=timeout,
            env={**os.environ, "HOME": "/tmp"})
    except subprocess.TimeoutExpired:
        return False, "", f"Stopped after {timeout} seconds."
    return r.returncode == 0, r.stdout.decode(errors="replace"), r.stderr.decode(errors="replace")


def client_or_error(sql, what):
    ok, _, err = client(sql)
    if not ok:
        raise ExamError(f"{what} failed:\n{err.strip()[:1500]}")


def run_user_sql(sql):
    t = time.time()
    ok, out, err = client(sql, extra=["--format", "PrettyCompact", "--output_format_pretty_max_rows", "500",
                                      "--output_format_pretty_color", "0", "--output_format_pretty_row_numbers", "0"])
    if len(out) > MAX_OUTPUT:
        out = out[:MAX_OUTPUT] + "\n... output cut, add a LIMIT"
    return {"ok": ok, "output": out, "error": err.strip(), "seconds": round(time.time() - t, 2)}


# ---- attempts and results -----------------------------------------------
def _read(name, default):
    f = DATA / name
    return json.loads(f.read_text()) if f.exists() else default


def _write(name, value):
    DATA.mkdir(exist_ok=True)
    tmp = DATA / (name + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False))
    tmp.replace(DATA / name)


def attempts(): return _read("attempts.json", {})
def attempt(n): return attempts().get(str(n))
def results(): return _read("results.json", [])


@contextlib.contextmanager
def data_lock():
    """The website and ./exam are separate processes that change the same files."""
    DATA.mkdir(exist_ok=True)
    with open(DATA / "lock", "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def set_attempt(n, value):
    with data_lock():
        a = attempts()
        a.pop(str(n), None)
        if value:
            a[str(n)] = value
        _write("attempts.json", a)


def solution_locked(n):
    """In exam mode, solutions and single-task grading open after submitting."""
    a = attempt(n)
    return bool(a and a["mode"] == "exam" and not a["submitted"] and not a.get("cleaned"))


def need_data(n):
    a = attempt(n)
    if a and a.get("cleaned"):
        raise ExamError(f"Dữ liệu của đề {n} đã được dọn. Hãy bắt đầu lại đề này.")


def build(n):
    mod = load(n)
    head = [f"DROP DATABASE IF EXISTS {mod.WORK_DB} SYNC;", f"DROP DATABASE IF EXISTS {mod.LAB_DB} SYNC;",
            f"CREATE DATABASE {mod.LAB_DB};"]
    client_or_error("\n".join(head + list(setup_sql(n).values())), "Data setup")


def start(n, mode="exam"):
    if mode not in ("exam", "practice"):
        raise ExamError("mode must be exam or practice")
    with LOCK:
        build(n)
        set_attempt(n, {"started": time.time(), "mode": mode, "submitted": None})


def redo(n, k):
    mod = task_or_error(n, k)
    need_data(n)
    with LOCK:
        drops = "".join(s + ";\n" for s in mod.TASKS[k].get("drop", []))
        client_or_error(drops + setup_sql(n).get(k, ""), "Redo")


def grade(n, only=None):
    mod = task_or_error(n, only) if only else load(n)
    need_data(n)
    ch, out = CH(), []
    with LOCK:
        for num, task in mod.TASKS.items():
            if only and num != only:
                continue
            checks = []
            for pts, desc, fn in task["checks"]:
                err = ""
                try:
                    ok = bool(fn(ch))
                except Exception as e:  # a failed query is a failed check
                    ok, err = False, str(e).split("\n")[0][:200]
                checks.append({"points": pts, "text": desc, "ok": ok, "detail": err})
            out.append({"task": num, "title": task["title"], "checks": checks,
                        "score": sum(c["points"] for c in checks if c["ok"]),
                        "max": sum(c["points"] for c in checks)})
    return out


def submit(n):
    """Grade everything, store the result, stop the timer."""
    with LOCK:
        a = attempt(n)
        now = time.time()
        tasks = grade(n)
        score = sum(t["score"] for t in tasks)
        used = (a["submitted"] or now) - a["started"] if a else None
        res = {"exam": n, "at": now, "mode": a["mode"] if a else "practice", "seconds_used": used,
               "overtime": bool(a and a["mode"] == "exam" and used > DURATION),
               "score": score, "max": sum(t["max"] for t in tasks), "passed": score >= PASS_MARK, "tasks": tasks}
        if a and not a["submitted"]:
            set_attempt(n, {**a, "submitted": now})
        with data_lock():
            _write("results.json", (results() + [res])[-200:])
        return res


def overview():
    exams, done = [], results()
    for n in exam_ids():
        mod = load(n)
        scores = [r["score"] for r in done if r["exam"] == n]
        exams.append({"id": n, "title": mod.TITLE, "level": mod.LEVEL, "attempt": attempt(n), "best": max(scores) if scores else None,
                      "tasks": [{"id": k, "title": t["title"], "points": sum(c[0] for c in t["checks"])}
                                for k, t in mod.TASKS.items()]})
    return {"now": time.time(), "duration": DURATION, "pass_mark": PASS_MARK, "exams": exams, "results": done}
