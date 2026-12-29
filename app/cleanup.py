"""Deletes practice data that is no longer in use. Scores are never touched."""
import os
import re
import threading
import time
import traceback
from pathlib import Path

from . import core
from .checks import CH

KEEP_DONE = float(os.environ.get("KEEP_DONE_MINUTES", 30)) * 60   # submitted exams, study examples, anything else
KEEP_OPEN = float(os.environ.get("KEEP_OPEN_MINUTES", 180)) * 60  # exams that are not submitted yet
FOLDERS = [Path(core.FILES_DIR), Path("/s3/exam")]
SYSTEM = {"system", "information_schema", "INFORMATION_SCHEMA", "default"}
first_seen = {}


def last_used(ch):
    """{database: unix time of the last query that touched it}"""
    ch.raw("SYSTEM FLUSH LOGS")
    if not ch.one("SELECT count() FROM system.tables WHERE database='system' AND name='query_log'"):
        return {}
    return dict(ch.rows("SELECT arrayJoin(databases), toUnixTimestamp(max(event_time)) FROM system.query_log "
                        "WHERE query_kind != 'Drop' GROUP BY 1"))


def exam_files(n):
    """Paths, relative to FOLDERS, that belong to an exam."""
    sql = "\n".join(core.setup_sql(n).values())
    return set(re.findall(r"FUNCTION file\('([^']+)'", sql)) | set(re.findall(r"s3:9000/exam/([^']+)'", sql))


def delete_files(names=None, older_than=None, keep=()):
    n = 0
    for folder in FOLDERS:
        for f in folder.rglob("*") if folder.exists() else ():
            rel = str(f.relative_to(folder))
            if not f.is_file() or rel in keep or (names is not None and rel not in names):
                continue
            if older_than is None or f.stat().st_mtime < older_than:
                f.unlink()
                n += 1
    return n


def drop_databases(ch, names):
    for db in names:
        ch.raw(f"DROP DATABASE IF EXISTS `{db}` SYNC")
        first_seen.pop(db, None)


def clean_exam(n):
    """Delete the data of one exam now."""
    mod = core.load(n)
    with core.LOCK:
        drop_databases(CH(), [mod.WORK_DB, mod.LAB_DB])
        delete_files(names=exam_files(n))
        a = core.attempt(n)
        if a and not a.get("cleaned"):
            core.set_attempt(n, {**a, "cleaned": time.time()})


def sweep(keep_done=KEEP_DONE, keep_open=KEEP_OPEN):
    """Delete everything that has been idle for too long. Returns what was deleted."""
    ch, now, gone = CH(), time.time(), []
    with core.LOCK:
        used = last_used(ch)
        dbs = {r[0] for r in ch.rows("SELECT name FROM system.databases")} - SYSTEM
        for db in dbs:
            first_seen.setdefault(db, now)
        keep_files = set()
        for n in core.exam_ids():
            a, mod = core.attempt(n), core.load(n)
            mine = {mod.WORK_DB, mod.LAB_DB}
            if a and not a.get("cleaned"):
                last = max([a["started"], a["submitted"] or 0] + [used.get(d, 0) for d in mine])
                if now - last >= (keep_done if a["submitted"] else keep_open):
                    clean_exam(n)
                    gone.append(f"exam {n}")
                else:
                    keep_files |= exam_files(n)
                dbs -= mine
        # everything else: study examples and whatever was created by hand
        idle = [d for d in dbs if now - used.get(d, first_seen[d]) >= keep_done]
        drop_databases(ch, idle)
        gone += [f"database {d}" for d in idle]
        if now - used.get("default", 0) >= keep_done:
            for (t,) in ch.rows("SELECT name FROM system.tables WHERE database='default'"):
                ch.raw(f"DROP TABLE IF EXISTS default.`{t}` SYNC")
                gone.append(f"table default.{t}")
        files = delete_files(older_than=now - keep_done, keep=keep_files)
        if files:
            gone.append(f"{files} files")
        for (t,) in ch.rows("SELECT name FROM system.tables WHERE database='system' AND engine LIKE '%MergeTree' "
                            "AND name LIKE '%\\_log%' AND name != 'query_log'"):
            ch.raw(f"DROP TABLE IF EXISTS system.`{t}` SYNC")
            gone.append(f"system log {t}")
    return gone


def forever():
    while True:
        try:
            gone = sweep()
            if gone:
                print("Cleanup:", ", ".join(gone))
        except Exception:
            traceback.print_exc()
        time.sleep(60)


def run_in_background():
    threading.Thread(target=forever, daemon=True).start()
