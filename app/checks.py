"""Query helpers used by exams/*/checks.py."""
import json
import math
import re
import urllib.error
import urllib.parse
import urllib.request

SETTINGS = {
    "output_format_json_quote_64bit_integers": 0,
    "output_format_json_quote_decimals": 0,
    "max_execution_time": 60,
}


def readable(error):
    """Shorten a ClickHouse error so that it helps without showing the grader's query."""
    m = re.search(r"Unknown table expression identifier '([^']+)'", error)
    if m:
        return f"{m[1]} does not exist"
    m = re.search(r"Unknown (?:expression )?(?:or function )?identifier [`']([^`']+)[`']", error)
    if m:
        return f"column {m[1]} is missing"
    error = re.sub(r"^\W*Code: \d+\. DB::Exception: ", "", error)
    return re.split(r" In scope | in scope |: While |\(version ", error)[0].strip()


class CH:
    def __init__(self, host="clickhouse:8123"):
        self.url = f"http://{host}/?" + urllib.parse.urlencode(SETTINGS)

    def raw(self, sql):
        req = urllib.request.Request(self.url, data=sql.encode())
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                return r.read().decode()
        except urllib.error.HTTPError as e:
            raise RuntimeError(readable(e.read().decode().strip())) from None

    def rows(self, sql):
        return [json.loads(x) for x in self.raw(sql + "\nFORMAT JSONCompactEachRow").splitlines()]

    def one(self, sql):
        r = self.rows(sql)
        return r[0][0] if r else None

    # ---- metadata -------------------------------------------------------
    def table(self, name):
        db, t = name.split(".")
        cols = ["engine", "engine_full", "sorting_key", "partition_key", "as_select", "create_table_query"]
        r = self.rows(f"SELECT {', '.join(cols)} FROM system.tables WHERE database='{db}' AND name='{t}'")
        if not r:
            raise RuntimeError(f"{name} does not exist")
        return dict(zip(cols, r[0]))

    def engine(self, name):
        return self.table(name)["engine"]

    def types(self, name):
        self.table(name)
        db, t = name.split(".")
        return dict(self.rows(f"SELECT name, type FROM system.columns WHERE database='{db}' AND table='{t}'"))

    def typed(self, name, /, **want):
        """Every column has one of the accepted types."""
        have = self.types(name)
        for col, ok in want.items():
            ok = [ok] if isinstance(ok, str) else ok
            t = have.get(col)
            if t is None:
                raise RuntimeError(f"column {col} is missing")
            if not any(t == o or (o.endswith("*") and t.startswith(o[:-1])) for o in ok):
                raise RuntimeError(f"column {col} is {t}")
        return True

    def key(self, name):
        return [c.strip() for c in self.table(name)["sorting_key"].split(",")]

    def mv_into(self, mv, target, source):
        """mv is a materialized view that reads source and writes to target."""
        t = self.table(mv)
        if t["engine"] != "MaterializedView":
            raise RuntimeError(f"{mv} is a {t['engine']}, not a MaterializedView")
        ddl = t["create_table_query"].replace("`", "")
        return f" TO {target} " in ddl.replace("(", " (") and source in ddl

    def dedups_on_read(self, view):
        """The view does not rely on background merges. Merged data would hide this mistake."""
        sql = self.table(view)["as_select"].lower()
        if not re.search(r"\bfinal\b|\bargmax\w*\(|\bgroup by\b|\blimit 1 by\b|\bover\b|\bmax\(", sql):
            raise RuntimeError("the view relies on background merges: old versions can appear at any time")
        return True

    def right_before_merges(self, view, table, raw, reference):
        """An INSERT already removes old versions inside its block, which hides a filter that runs before the
        deduplication. So a view without FINAL must also be right when it reads the raw changes."""
        sql = self.table(view)["as_select"].replace("`", "")
        if re.search(r"\bfinal\b", sql.lower()):
            return True
        sql = re.sub(rf"\b{re.escape(table)}\b", raw, sql)
        try:
            self.rows(sql)
        except RuntimeError:
            return True  # the query cannot be moved to the raw table, for example because of qualified names
        return self.same(sql, reference)

    # ---- data -----------------------------------------------------------
    def same(self, a, b, ordered=False):
        """Both queries return the same rows (floats compared with a small tolerance)."""
        x, y = self.rows(a), self.rows(b)
        if len(x) != len(y):
            raise RuntimeError(f"got {len(x)} rows, expected {len(y)}")
        if not y:
            raise RuntimeError("the reference returned no rows")
        if not ordered:
            def k(r): return [f"{v:.3f}" if isinstance(v, float) else str(v) for v in r]
            x, y = sorted(x, key=k), sorted(y, key=k)
        for r, s in zip(x, y):
            if len(r) != len(s):
                raise RuntimeError(f"got {len(r)} columns, expected {len(s)}")
            for u, v in zip(r, s):
                num = all(isinstance(z, (int, float)) and not isinstance(z, bool) for z in (u, v))
                if not (math.isclose(u, v, rel_tol=1e-6, abs_tol=1e-4) if num else u == v):
                    raise RuntimeError(f"got {r}, expected {s}")
        return True

    def same_data(self, a, b):
        """Same rows for large sets: compares row count and an order-independent hash.
        a and b are (expression list, FROM clause) pairs."""
        def fp(x): return self.rows(f"SELECT count(), sum(cityHash64({x[0]})) FROM {x[1]}")[0]
        x, y = fp(a), fp(b)
        if x[0] != y[0]:
            raise RuntimeError(f"got {x[0]} rows, expected {y[0]}")
        if x[1] != y[1]:
            raise RuntimeError("row count is right, but some values differ")
        return True

    # ---- performance ----------------------------------------------------
    def marks(self, sql):
        """Granules the query would read."""
        return sum(r[4] for r in self.rows("EXPLAIN ESTIMATE " + sql))

    def reads_at_most(self, table, where, share, floor=4):
        """The filter reads at most `share` of the table's granules."""
        db, t = table.split(".")
        total = self.one(f"SELECT sum(marks) FROM system.parts WHERE active AND database='{db}' AND table='{t}'")
        if not total:
            raise RuntimeError(f"{table} is empty")
        m = self.marks(f"SELECT * FROM {table} WHERE {where}")
        if m > max(share * total, floor) and not self.one(
                f"SELECT count() FROM system.data_skipping_indices WHERE database='{db}' AND table='{t}'"):
            # Many small parts cost extra granules even with a good key. Merge them and measure again.
            # Not for tables with an index: a merge would build it and hide a missing MATERIALIZE INDEX.
            self.raw(f"OPTIMIZE TABLE {table} FINAL")
            m = self.marks(f"SELECT * FROM {table} WHERE {where}")
        if m > max(share * total, floor):
            raise RuntimeError(f"reads {m} of {total} granules for: {where}")
        return True

    def index(self, table, name, kind):
        db, t = table.split(".")
        r = self.rows("SELECT type FROM system.data_skipping_indices "
                      f"WHERE database='{db}' AND table='{t}' AND name='{name}'")
        if not r:
            raise RuntimeError(f"index {name} does not exist")
        if r[0][0] != kind:
            raise RuntimeError(f"index {name} has type {r[0][0]}")
        return True

    def projection_complete(self, table, name):
        """The projection exists and is materialized in every active part."""
        db, t = table.split(".")
        w = f"active AND database='{db}' AND table='{t}'"
        parts = self.one(f"SELECT count() FROM system.parts WHERE {w} AND rows > 0")
        done = self.one(f"SELECT uniqExact(parent_name) FROM system.projection_parts WHERE {w} AND name='{name}'")
        if done < parts:
            raise RuntimeError(f"projection {name} is built in {done} of {parts} parts")
        return parts > 0

    def uses(self, sql, name):
        return name in self.raw("EXPLAIN " + sql)
