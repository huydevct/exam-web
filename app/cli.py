"""Command line version. Called through ./exam, runs inside the web container."""
import argparse
import re
import sys
import time

from . import cleanup, core

TTY = sys.stdout.isatty()
def color(code, s): return f"\033[{code}m{s}\033[0m" if TTY else s
def green(s): return color("32", s)
def red(s): return color("31", s)
def yellow(s): return color("33", s)


def hms(sec): return f"{int(abs(sec)) // 3600}h{int(abs(sec)) % 3600 // 60:02d}m"


def status_line(n):
    a = core.attempt(n)
    if not a:
        return f"Exam {n}: not started"
    if a.get("cleaned"):
        return f"Exam {n}: data was cleaned up, start it again to practice"
    if a["submitted"]:
        return f"Exam {n}: submitted after {hms(a['submitted'] - a['started'])}"
    used = time.time() - a["started"]
    if a["mode"] == "practice":
        return f"Exam {n}: practice, {hms(used)} so far"
    left = core.DURATION - used
    return f"Exam {n}: used {hms(used)}, " + (green(hms(left) + " left") if left >= 0 else red("over time by " + hms(left)))


def report(tasks):
    for t in tasks:
        mark = green("PASS") if t["score"] == t["max"] else yellow("PART") if t["score"] else red("FAIL")
        print(f"{mark}  Task {t['task']:>2}  {t['title']:<50} {t['score']:>3}/{t['max']}")
        for c in t["checks"]:
            if not c["ok"]:
                print(f"        x (-{c['points']}) {c['text']}" + (f"\n             {c['detail']}" if c["detail"] else ""))
    return sum(t["score"] for t in tasks), sum(t["max"] for t in tasks)


def confirm(a, question):
    if not a.yes and input(question + " [y/N] ").strip().lower() != "y":
        sys.exit("Cancelled.")


def cmd_start(a):
    if core.attempt(a.exam):
        confirm(a, f"This wipes your work in exam {a.exam} and restarts the timer. Go on?")
    print("Preparing data ...", flush=True)
    core.start(a.exam, "practice" if a.practice else "exam")
    print(f"Exam {a.exam} started. Tasks: exams/{a.exam}/EXAM.md, or ./exam task {a.exam} 1. Client: ./exam client")


def cmd_status(a):
    for n in core.exam_ids():
        print(status_line(n))


def cmd_task(a):
    core.task_or_error(a.exam, a.task)
    print(core.paper(a.exam)[a.task])


def cmd_solution(a):
    core.task_or_error(a.exam, a.task)
    print(core.solutions(a.exam)[a.task])


def cmd_redo(a):
    core.redo(a.exam, a.task)
    print(f"Task {a.task} is back to its initial state.")


def cmd_grade(a):
    if a.task:
        return report(core.grade(a.exam, a.task))
    r = core.submit(a.exam)
    report(r["tasks"])
    print("-" * 72)
    print(f"TOTAL {r['score']}/{r['max']}  " + (green("PASS") if r["passed"] else red("NOT PASSED")) + f"  (need {core.PASS_MARK})")
    if r["overtime"]:
        print(yellow("You went over the 2-hour limit."))
    print(f"Solutions: ./exam solution {a.exam} <task>")


def cmd_clean(a):
    if a.exam:
        core.load(a.exam)
        a_ = core.attempt(a.exam)
        if a_ and not a_["submitted"] and not a_.get("cleaned"):
            confirm(a, f"Exam {a.exam} is not submitted yet. Delete its data anyway?")
        cleanup.clean_exam(a.exam)
        return print(f"Data of exam {a.exam} deleted.")
    gone = cleanup.sweep(keep_done=0)
    print("Deleted: " + ", ".join(gone) if gone else "Nothing to delete.")


def cmd_verify(a):
    """An untouched exam must score 0 and the official solutions must score 100."""
    n = a.exam
    if core.attempt(n):
        confirm(a, f"This wipes your work in exam {n}. Go on?")
    core.set_attempt(n, None)
    core.build(n)
    zero = sum(t["score"] for t in core.grade(n))
    for k, text in core.solutions(n).items():
        for block in re.findall(r"^```sql\n(.*?)^```", text, re.S | re.M):
            core.client_or_error(block, f"Solution of task {k}")
    got, total = report([t for t in core.grade(n)])
    cleanup.clean_exam(n)
    print(f"Exam {n}: untouched = {zero}/{total}, with solutions = {got}/{total}")
    sys.exit(0 if zero == 0 and got == total == 100 else 1)


def main():
    p = argparse.ArgumentParser(prog="./exam", add_help=False)
    s = p.add_subparsers(dest="cmd", required=True)
    for name, fn, args in [("start", cmd_start, ["exam"]), ("status", cmd_status, []), ("task", cmd_task, ["exam", "task"]),
                           ("grade", cmd_grade, ["exam", "task?"]), ("solution", cmd_solution, ["exam", "task"]),
                           ("redo", cmd_redo, ["exam", "task"]), ("clean", cmd_clean, ["exam?"]), ("verify", cmd_verify, ["exam"])]:
        q = s.add_parser(name)
        q.set_defaults(fn=fn)
        for x in args:
            q.add_argument(x.rstrip("?"), type=int, nargs="?" if x.endswith("?") else None)
        q.add_argument("--yes", "-y", action="store_true")
        if name == "start":
            q.add_argument("--practice", action="store_true")
    a = p.parse_args()
    try:
        a.fn(a)
    except core.ExamError as e:
        sys.exit(red("Error: ") + str(e))
    except (KeyboardInterrupt, EOFError):
        sys.exit("\nCancelled.")


if __name__ == "__main__":
    main()
