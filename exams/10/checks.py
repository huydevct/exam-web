"""Exam 10 checks. Each check is (points, description, function)."""
TITLE = "Observability platform"
LEVEL = "Khó nhất"
LAB_DB, WORK_DB = "lab10", "obs"

S3 = "s3('http://s3:9000/exam/obs/spans/spans_{eu,us,ap}.parquet', 'examuser', 'exampass123', 'Parquet')"
STR = ["LowCardinality(String)", "Enum8*"]
LINE = r"^(\\S+) \\[(\\w+)\\] (\\S+) (\\S+) ([^ ?]+)\\S* status=(\\d+) took=([\\d.]+)(ms|s)$"
QUERY_D = "SELECT ts, service, level, duration_ms FROM obs.logs WHERE trace_id = 620467858130116264"
QUERY_C = "service = 'checkout' AND level = 'error' AND ts >= '2025-03-12 08:00:00' AND ts < '2025-03-12 12:00:00'"
SPIKES = ("SELECT toStartOfInterval(ts, INTERVAL 5 MINUTE), toString(service), count() AS n, countIf(status >= 500) AS e, round(e / n * 100, 2) "
          "FROM lab10.http_requests GROUP BY 1, 2 HAVING n >= 50 AND e * 10 > n")
HOSTS = ("SELECT host_id, argMax(hostname, lsn), if(argMax(team_id, lsn) IN (SELECT team_id FROM lab10.teams), "
         "arrayElement((SELECT groupArray(team_name) FROM (SELECT * FROM lab10.teams ORDER BY team_id)), argMax(team_id, lsn)), 'unassigned'), argMax(cores, lsn) "
         "FROM lab10.host_cdc GROUP BY host_id HAVING argMax(op, lsn) != 'd'")
# one row per incident: closed_at is NULL while it is open
INCIDENTS = ("SELECT incident_id, toString(service) AS service, opened_at, if(incident_id IN (SELECT incident_id FROM lab10.incidents_closed), c.at, NULL) AS closed_at "
             "FROM lab10.incidents_opened AS o LEFT JOIN (SELECT incident_id, min(closed_at) AS at FROM lab10.incidents_closed GROUP BY incident_id) AS c USING (incident_id)")
COUNTERS = ("SELECT host, hour, last, multiIf(rn = 1, 0, last < prev, toInt64(last), toInt64(last) - toInt64(prev)) FROM (SELECT host, hour, last, "
            "row_number() OVER w AS rn, any(last) OVER (PARTITION BY host ORDER BY hour ROWS BETWEEN 1 PRECEDING AND 1 PRECEDING) AS prev FROM "
            "(SELECT toString(host) AS host, toStartOfHour(ts) AS hour, argMax(requests_total, ts) AS last FROM lab10.counters GROUP BY 1, 2) "
            "WINDOW w AS (PARTITION BY host ORDER BY hour))")
TENANT = ("SELECT count(), sum(cityHash64(ts, tenant, message)) FROM (SELECT toDateTime('2025-03-04 00:00:00', 'UTC') + number AS ts, "
          "['acme','acme-dev','globex','initech'][cityHash64(number,1)%4+1] AS tenant, concat('event ', toString(number)) AS message FROM numbers(259200) "
          "UNION ALL SELECT toDateTime('2025-03-04 23:00:00', 'UTC') + number*43200, 'acme', concat('edge ', toString(number)) FROM numbers(2)) "
          "WHERE NOT (tenant = 'acme' AND ts >= toDateTime('2025-03-04 23:00:00', 'UTC') AND ts < toDateTime('2025-03-05 11:00:00', 'UTC'))")


def loaded(c, table, rows):
    return c.one(f"SELECT count() FROM {table}") == rows


def reads(c, view, *words):
    """The definition of the view mentions one of the words."""
    sql = c.table(view)["as_select"].lower()
    if not any(w in sql for w in words):
        raise RuntimeError(f"{view} does not use {' or '.join(words)}")
    return True


def quantile_state(c, table):
    if not any(t.startswith("AggregateFunction(quantileExact(0.95)") for t in c.types(table).values()):
        raise RuntimeError(f"{table} has no column with states of quantileExact(0.95)")
    return True


def p_trace_reads_little(c):
    if not c.uses(QUERY_D, "p_trace"):
        raise RuntimeError("query D does not use p_trace")
    m = c.marks(QUERY_D)
    if m > 10:
        raise RuntimeError(f"query D reads {m} granules")
    return True


TASKS = {
    1: dict(title="Parse raw log lines from a file", drop=["DROP TABLE IF EXISTS obs.gateway_logs SYNC"], checks=[
        (2, "column types and sorting key are as requested",
         lambda c: c.typed("obs.gateway_logs", ts="DateTime64(3*", level=STR, service=STR, method=STR, path="String", status="UInt16", duration_ms="UInt32")
         and c.key("obs.gateway_logs") == ["service", "ts"]),
        (2, "comments are left out, all log lines are loaded",
         lambda c: c.same("SELECT count() FROM obs.gateway_logs", "SELECT countIf(NOT startsWith(line, '#')) FROM file('obs_gateway.tsv', 'TSV', 'line String')")),
        (3, "ts, level, service, method, path and status hold the right values",
         lambda c: c.same_data(("toUnixTimestamp64Milli(ts), toString(level), toString(service), toString(method), path, toUInt64(status)", "obs.gateway_logs"),
                               ("toUnixTimestamp64Milli(parseDateTime64BestEffort(g[1], 3, 'UTC')), g[2], g[3], g[4], g[5], toUInt64(g[6])",
                                f"(SELECT extractGroups(line, '{LINE}') AS g FROM file('obs_gateway.tsv', 'TSV', 'line String') WHERE NOT startsWith(line, '#'))"))),
        (2, "duration_ms is right for both units",
         lambda c: c.same_data(("toUnixTimestamp64Milli(ts), toUInt64(duration_ms)", "obs.gateway_logs"),
                               ("toUnixTimestamp64Milli(parseDateTime64BestEffort(g[1], 3, 'UTC')), toUInt64(toDecimal64(g[7], 3) * if(g[8] = 's', 1000, 1))",
                                f"(SELECT extractGroups(line, '{LINE}') AS g FROM file('obs_gateway.tsv', 'TSV', 'line String') WHERE NOT startsWith(line, '#'))"))),
    ]),
    2: dict(title="Load all S3 files except one", drop=["DROP TABLE IF EXISTS obs.spans SYNC"], checks=[
        (3, "column types follow the requirements",
         lambda c: c.typed("obs.spans", region=STR, span_id="UInt64", service=STR, started_at="DateTime64(6*", duration_us="UInt32", status="UInt16")),
        (2, "exactly the three regional files are loaded, with the right region",
         lambda c: c.same("SELECT toString(region), count() FROM obs.spans GROUP BY 1", f"SELECT extract(_file, 'spans_(.+).parquet'), count() FROM {S3} GROUP BY 1")),
        (3, "all columns hold the right values",
         lambda c: c.same_data(("toString(region), toUInt64(span_id), toString(service), toUnixTimestamp64Micro(started_at), toUInt64(duration_us), toUInt64(status)", "obs.spans"),
                               ("extract(_file, 'spans_(.+).parquet'), toUInt64(assumeNotNull(span_id)), toString(assumeNotNull(service)), toInt64(assumeNotNull(start_us)), "
                                "toUInt64(intDiv(assumeNotNull(duration_ns), 1000)), toUInt64(assumeNotNull(status))", S3))),
    ]),
    3: dict(title="One table for four queries", drop=["DROP TABLE IF EXISTS obs.logs SYNC"], checks=[
        (1, "obs.logs holds the same data as lab10.logs",
         lambda c: c.same_data(("ts, toString(service), toString(level), trace_id, duration_ms", "obs.logs"),
                               ("ts, toString(service), toString(level), trace_id, duration_ms", "lab10.logs"))),
        (2, "query A skips most of the table", lambda c: c.reads_at_most("obs.logs", "service = 'checkout'", 0.2)),
        (2, "query B reads much less than query A", lambda c: c.reads_at_most("obs.logs", "service = 'checkout' AND level = 'error'", 0.08)),
        (2, "query C reads only a few granules", lambda c: c.reads_at_most("obs.logs", QUERY_C, 0, floor=5)),
        (1, "projection p_trace exists and covers every row", lambda c: c.projection_complete("obs.logs", "p_trace")),
        (2, "query D uses p_trace and reads only a few granules", p_trace_reads_little),
    ]),
    4: dict(title="Error rate above a threshold", drop=["DROP VIEW IF EXISTS obs.v_error_spikes"], checks=[
        (7, "obs.v_error_spikes returns the right rows", lambda c: c.same("SELECT * FROM obs.v_error_spikes", SPIKES)),
    ]),
    5: dict(title="A chain of two materialized views",
            drop=["DROP VIEW IF EXISTS obs.mv_latency_1m SYNC", "DROP VIEW IF EXISTS obs.mv_latency_1h SYNC", "DROP VIEW IF EXISTS obs.v_latency_1m",
                  "DROP VIEW IF EXISTS obs.v_latency_1h", "DROP TABLE IF EXISTS obs.latency_1m SYNC", "DROP TABLE IF EXISTS obs.latency_1h SYNC"], checks=[
        (2, "both tables are AggregatingMergeTree, sorted as requested, with states of quantileExact(0.95)",
         lambda c: all(c.engine(f"obs.latency_{x}") == "AggregatingMergeTree" and c.key(f"obs.latency_{x}") == ["service", k]
                       and quantile_state(c, f"obs.latency_{x}") for x, k in (("1m", "minute"), ("1h", "hour")))),
        (2, "the views form a chain: lab10.latency, obs.latency_1m, obs.latency_1h",
         lambda c: c.mv_into("obs.mv_latency_1m", "obs.latency_1m", "lab10.latency") and c.mv_into("obs.mv_latency_1h", "obs.latency_1h", "obs.latency_1m")),
        (1, "lab10.latency_new was inserted into lab10.latency once", lambda c: loaded(c, "lab10.latency", 170000)),
        (2, "obs.v_latency_1m covers old and new rows exactly once",
         lambda c: loaded(c, "lab10.latency", 170000) and reads(c, "obs.v_latency_1m", "latency_1m") and
         c.same("SELECT * FROM obs.v_latency_1m", "SELECT service, toStartOfMinute(ts), count(), avg(latency_ms), quantileExact(0.95)(latency_ms) FROM lab10.latency GROUP BY 1, 2")),
        (3, "obs.v_latency_1h covers old and new rows exactly once",
         lambda c: loaded(c, "lab10.latency", 170000) and reads(c, "obs.v_latency_1h", "latency_1h") and
         c.same("SELECT * FROM obs.v_latency_1h", "SELECT service, toStartOfHour(ts), count(), avg(latency_ms), quantileExact(0.95)(latency_ms) FROM lab10.latency GROUP BY 1, 2")),
    ]),
    6: dict(title="Two skipping indexes, and one column without", checks=[
        (1, "idx_ingested_at of type minmax exists", lambda c: c.index("lab10.agent_logs", "idx_ingested_at", "minmax")),
        (2, "idx_ingested_at prunes granules of the existing data",
         lambda c: c.reads_at_most("lab10.agent_logs", "ingested_at >= '2025-03-15 00:00:00' AND ingested_at < '2025-03-15 01:00:00'", 0.06)),
        (1, "idx_host of type set exists", lambda c: c.index("lab10.agent_logs", "idx_host", "set")),
        (2, "idx_host prunes granules of the existing data", lambda c: c.reads_at_most("lab10.agent_logs", "host = 'node-14'", 0.35)),
        (2, "the table has exactly these two indexes",
         lambda c: c.same("SELECT name FROM system.data_skipping_indices WHERE database='lab10' AND table='agent_logs'",
                          "SELECT arrayJoin(['idx_host', 'idx_ingested_at'])")),
    ]),
    7: dict(title="CDC feed with deletes and a dictionary",
            drop=["DROP VIEW IF EXISTS obs.v_hosts", "DROP DICTIONARY IF EXISTS obs.dict_teams", "DROP TABLE IF EXISTS obs.hosts SYNC"], checks=[
        (3, "obs.hosts is a ReplacingMergeTree(lsn, is_deleted) ordered by host_id",
         lambda c: "ReplacingMergeTree(lsn, is_deleted)" in c.table("obs.hosts")["engine_full"] and c.key("obs.hosts") == ["host_id"]),
        (2, "obs.dict_teams returns team_name and on_call",
         lambda c: c.same("SELECT dictGet('obs.dict_teams', 'team_name', toUInt64(3)), dictGet('obs.dict_teams', 'on_call', toUInt64(3))",
                          "SELECT team_name, on_call FROM lab10.teams WHERE team_id = 3")),
        (5, "obs.v_hosts returns the current, not deleted hosts with their team",
         lambda c: c.dedups_on_read("obs.v_hosts") and reads(c, "obs.v_hosts", "dict_teams") and c.same("SELECT * FROM obs.v_hosts", HOSTS)
         and c.right_before_merges("obs.v_hosts", "obs.hosts", "(SELECT host_id, hostname, team_id, cores, lsn, toUInt8(op = 'd') AS is_deleted FROM lab10.host_cdc)", HOSTS)),
    ]),
    8: dict(title="Open and closed incidents with CollapsingMergeTree",
            drop=["DROP VIEW IF EXISTS obs.v_incident_summary", "DROP TABLE IF EXISTS obs.incidents SYNC"], checks=[
        (2, "obs.incidents is a CollapsingMergeTree(sign) ordered by incident_id",
         lambda c: "CollapsingMergeTree(sign)" in c.table("obs.incidents")["engine_full"] and c.key("obs.incidents") == ["incident_id"]),
        (4, "one row per incident remains after collapsing, with the earliest closed_at",
         lambda c: c.same("SELECT incident_id, toString(service), opened_at, closed_at, sum(sign) FROM obs.incidents GROUP BY ALL HAVING sum(sign) != 0",
                          f"SELECT *, 1 FROM ({INCIDENTS})")),
        (4, "obs.v_incident_summary returns the right numbers",
         lambda c: reads(c, "obs.v_incident_summary", "sign", "final", "incident_id") and
         c.same("SELECT * FROM obs.v_incident_summary",
                "SELECT service, countIf(closed_at IS NULL), countIf(closed_at IS NOT NULL), "
                f"sum(dateDiff('second', opened_at, ifNull(closed_at, toDateTime('2025-04-01 00:00:00')))) FROM ({INCIDENTS}) GROUP BY service")),
    ]),
    9: dict(title="Lightweight delete in a local time window", checks=[
        (4, "the rows of acme in the window are gone, all others remain",
         lambda c: c.same("SELECT count(), sum(cityHash64(ts, toString(tenant), message)) FROM lab10.tenant_logs", TENANT)),
        (3, "a lightweight delete was used, not a heavy mutation",
         lambda c: c.same("SELECT countIf(command LIKE '%_row_exists%') > 0, countIf(command ILIKE '%DELETE WHERE%') "
                          "FROM system.mutations WHERE database='lab10' AND table='tenant_logs'", "SELECT 1, 0")),
    ]),
    10: dict(title="Hourly increase of a counter", drop=["DROP VIEW IF EXISTS obs.v_requests_hourly"], checks=[
        (3, "host, hour and last_total are right",
         lambda c: c.same("SELECT host, hour, last_total FROM obs.v_requests_hourly",
                          "SELECT host, toStartOfHour(ts), argMax(requests_total, ts) FROM lab10.counters GROUP BY 1, 2")),
        (5, "increase is right, also for restarts, gaps and first rows", lambda c: c.same("SELECT * FROM obs.v_requests_hourly", COUNTERS)),
    ]),
    11: dict(title="Group messages by pattern", drop=["DROP VIEW IF EXISTS obs.v_top_errors"], checks=[
        (6, "obs.v_top_errors returns the right 5 rows in the right order",
         lambda c: c.same("SELECT * FROM obs.v_top_errors",
                          "SELECT replaceRegexpAll(message, '[0-9]+', '#') AS p, count() AS n, arraySort(groupUniqArray(toString(service))), max(ts) "
                          "FROM lab10.error_logs GROUP BY p ORDER BY n DESC, p LIMIT 5", ordered=True)),
    ]),
    12: dict(title="Materialized view that filters and parses tags",
             drop=["DROP VIEW IF EXISTS obs.mv_slow_spans SYNC", "DROP TABLE IF EXISTS obs.slow_spans SYNC"], checks=[
        (2, "obs.mv_slow_spans writes from lab10.span_stream to obs.slow_spans",
         lambda c: c.mv_into("obs.mv_slow_spans", "obs.slow_spans", "lab10.span_stream")),
        (1, "lab10.span_stream_new was inserted into lab10.span_stream once", lambda c: loaded(c, "lab10.span_stream", 89960)),
        (4, "obs.slow_spans holds old and new spans, transformed",
         lambda c: loaded(c, "lab10.span_stream", 89960) and
         c.same_data(("toDateTime(ts), toString(service), toString(endpoint), toInt64(over_ms)", "obs.slow_spans"),
                     ("s.ts, toString(s.service), extract(s.tags, 'endpoint=([^;]*)'), toInt64(s.duration_ms) - toInt64(l.max_ms)",
                      "lab10.span_stream AS s INNER JOIN lab10.slo AS l ON l.service = s.service "
                      "WHERE has(splitByChar(';', s.tags), 'env=prod') AND s.duration_ms > l.max_ms"))),
    ]),
}
