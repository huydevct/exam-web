# Mock Exam 10: Observability platform

**Time:** 2 hours · **Tasks:** 12 · **Pass:** 70 of 100 points

- Everything you need is provided in the database `lab10`, in local files, or in cloud storage. First run `CREATE DATABASE obs;` and create your own objects there.
- Local files are in the working folder of the SQL editor and of `./exam client`, so both `FROM INFILE 'name.csv'` and `file('name.csv')` work with just the file name.
- Cloud storage uses access key `examuser` and secret key `exampass123`.
- Use the exact names given. Column order matters in views.
- "Create a view" means a normal view (`CREATE VIEW`): the grader reads it to see the result of your query.
- Allowed: anything on clickhouse.com. Not allowed: AI tools.

## Task 1 (9 points)

The local file `obs_gateway.tsv` has no header and only **one** column: a raw log line. Look at the file first. A line looks like this:

```
2025-03-01T00:01:40.123Z [ERROR] checkout GET /api/v1/orders/12?page=3 status=503 took=2.01s
```

Load it into a MergeTree table `obs.gateway_logs`, sorted by `(service, ts)`:

| Column | Type | Content |
|---|---|---|
| `ts` | `DateTime64(3)` | the time (UTC), with milliseconds |
| `level` | an efficient type | without the brackets, for example `ERROR` |
| `service` | an efficient type | `checkout` in the example |
| `method` | an efficient type | `GET` in the example |
| `path` | `String` | without the query string, so `/api/v1/orders/12` in the example |
| `status` | `UInt16` | `503` in the example |
| `duration_ms` | `UInt32` | whole milliseconds: the file has values such as `850ms`, and values such as `2.01s`, which is exactly `2010` |

Lines that start with `#` are comments: leave them out.

## Task 2 (8 points)

The bucket folder `http://s3:9000/exam/obs/spans/` holds one Parquet file per region: `spans_eu.parquet`, `spans_us.parquet` and `spans_ap.parquet`. It also holds `spans_canary.parquet`, which contains test data and must **not** be loaded.

Create a MergeTree table `obs.spans` and load the three regional files.

- `region`: `eu`, `us` or `ap`. The files have no such column, only the file name tells you the region.
- `span_id`: `UInt64`, as in the file.
- `service`: as in the file. There are only a few services.
- `started_at`: `DateTime64(6)`. The file has `start_us`, microseconds since the Unix epoch.
- `duration_us`: `UInt32`, whole microseconds, rounded down. The file has `duration_ns`, nanoseconds.
- `status`: an HTTP status code. Use the smallest suitable integer type.

Use efficient types for `region` and `service`. No column is `Nullable`.

## Task 3 (10 points)

Create `obs.logs` with the same columns as `lab10.logs` (2 million rows) and copy all rows into it. The table must serve four queries, and each one must read as little data as possible:

```sql
-- Query A
SELECT count(), avg(duration_ms) FROM obs.logs WHERE service = 'checkout';
-- Query B
SELECT max(duration_ms) FROM obs.logs WHERE service = 'checkout' AND level = 'error';
-- Query C
SELECT * FROM obs.logs
WHERE service = 'checkout' AND level = 'error' AND ts >= '2025-03-12 08:00:00' AND ts < '2025-03-12 12:00:00';
-- Query D
SELECT ts, service, level, duration_ms FROM obs.logs WHERE trace_id = 620467858130116264;
```

There are 8 services, 4 levels and 400,000 traces. No single primary key is good for all four. Choose the primary key for queries A, B and C, and add a projection named `p_trace` to `obs.logs` for query D. Every row of the table must be in the projection.

## Task 4 (7 points)

Create a view `obs.v_error_spikes` over `lab10.http_requests`. A request is an error if its `status` is 500 or higher. Return one row per service and 5-minute interval, but only for intervals in which the service had **at least 50** requests and an error rate **above 10** percent.

Columns: `bucket` (start of the interval), `service`, `requests`, `errors`, `error_rate` (in percent, rounded to 2 decimals). Compare the error rate before rounding.

## Task 5 (10 points)

Build a chain of two materialized views: raw data to minutes, and minutes to hours.

1. Create `obs.latency_1m`, an AggregatingMergeTree table sorted by `(service, minute)`, and `obs.latency_1h`, an AggregatingMergeTree table sorted by `(service, hour)`. They must keep what is needed for the views of step 4. For the quantile, use the function `quantileExact(0.95)` and its states.
2. Create a materialized view `obs.mv_latency_1m` that fills `obs.latency_1m` from `lab10.latency`, and a materialized view `obs.mv_latency_1h` that fills `obs.latency_1h` from **`obs.latency_1m`**. Load the existing data, so that both tables cover every row of `lab10.latency` exactly once.
3. Then simulate new traffic, exactly once: `INSERT INTO lab10.latency SELECT * FROM lab10.latency_new;`
4. Create two views, correct even before background merges:
   - `obs.v_latency_1m` over `obs.latency_1m`, with the columns `service`, `minute`, `requests`, `avg_ms`, `p95_ms`
   - `obs.v_latency_1h` over `obs.latency_1h`, with the columns `service`, `hour`, `requests`, `avg_ms`, `p95_ms`

`requests` is the number of rows, `avg_ms` the average `latency_ms` (not rounded), and `p95_ms` its exact 0.95 quantile.

## Task 6 (8 points)

`lab10.agent_logs` is sorted by `log_id`. People search it in three ways:

```sql
SELECT * FROM lab10.agent_logs WHERE ingested_at >= '2025-03-15 00:00:00' AND ingested_at < '2025-03-15 01:00:00';
SELECT * FROM lab10.agent_logs WHERE host = 'node-14';
SELECT * FROM lab10.agent_logs WHERE status = 217;
```

For **two** of these columns a data skipping index helps a lot. For the third one, no skipping index would help. Study the data, find out which is which, and add exactly two indexes to the table:

- one of type `minmax` and one of type `set`, each on the column that it suits best
- named `idx_` plus the column name, for example `idx_status`

Existing data must benefit too.

## Task 7 (10 points)

`lab10.host_cdc` holds changes captured from another database, in random order. `op` is `c` (created), `u` (updated) or `d` (deleted). For each `host_id`, the row with the highest `lsn` is the current one. Some changes were delivered twice. A row with `op = 'd'` has only the `host_id`; its other columns are empty or 0.

1. Create `obs.hosts` with the columns `host_id`, `hostname`, `team_id`, `cores`, `lsn` and `is_deleted`. Use a ReplacingMergeTree that takes care of both the version and the deletions. Fill it with all changes; `is_deleted` is 1 for `op = 'd'`, otherwise 0.
2. Create a dictionary `obs.dict_teams` on the table `lab10.teams`, with key `team_id` and attributes `team_name` and `on_call`.
3. Create a view `obs.v_hosts` that returns only the current rows of hosts that still exist, correct even before background merges. Columns: `host_id`, `hostname`, `team` (the `team_name` from the dictionary, or `unassigned` if the team is not in it), `cores`.

## Task 8 (10 points)

Track incidents with a CollapsingMergeTree:

1. Create `obs.incidents` with the columns `incident_id`, `service`, `opened_at`, `closed_at` (`Nullable(DateTime)`, `NULL` while the incident is open) and `sign`, sorted by `incident_id`. Load all rows of `lab10.incidents_opened` as open incidents.
2. `lab10.incidents_closed` tells you which incidents were closed, and when. Some of them were reported more than once: the **earliest** `closed_at` counts. Apply this using inserts only.
3. Create a view `obs.v_incident_summary` over `obs.incidents` with one row per service, correct even before background merges. Columns:
   - `service`
   - `still_open`: number of incidents that are open
   - `closed`: number of incidents that are closed
   - `open_seconds`: total time that the incidents of this service were open, in seconds. An incident that is still open counts until `2025-04-01 00:00:00`.

## Task 9 (7 points)

The tenant `acme` sent personal data by mistake and asks you to remove it. Delete its rows from `lab10.tenant_logs` from 2025-03-05 06:00:00 (included) to 2025-03-05 18:00:00 (not included). These are **local times of the tenant**, in the time zone `Asia/Ho_Chi_Minh`. The column `ts` is in UTC. Other tenants must keep all their data.

Use a lightweight delete.

## Task 10 (8 points)

`lab10.counters` holds samples of a counter: `requests_total` only goes up, but starts again from a low value when a host restarts. The rows are not in time order. Create a view `obs.v_requests_hourly` with one row per host and hour that has samples.

Columns:
- `host`
- `hour`: start of the hour
- `last_total`: `requests_total` of the most recent sample in that hour
- `increase`: `last_total` minus the `last_total` of the **previous row of the same host** in time order, even if hours are missing in between. If `last_total` is lower than in the previous row, the host restarted, and `increase` equals `last_total`. In the first row of each host, `increase` is `0`.

## Task 11 (6 points)

Which errors are the most common? Messages in `lab10.error_logs` differ only by the numbers in them. Create a view `obs.v_top_errors` that replaces every group of consecutive digits by one `#`, so `Order 4711 has 3 missing items` becomes `Order # has # missing items`. Return the 5 patterns with the most rows, most frequent first. Break ties by `pattern` in alphabetical order.

Columns: `pattern`, `hits` (number of rows), `services` (an array with the distinct services, in alphabetical order), `last_seen` (the latest `ts`).

## Task 12 (7 points)

`lab10.span_stream` stores its tags as text, for example `region=eu;env=prod;endpoint=/pay/12`. The order of the tags varies, and `endpoint` may be missing. `lab10.slo` holds the slowest acceptable duration per service.

Create a MergeTree table `obs.slow_spans` and a materialized view `obs.mv_slow_spans` that fills it from `lab10.span_stream`. Keep only spans whose `env` is exactly `prod` and whose `duration_ms` is above the `max_ms` of their service. Services that are not in `lab10.slo` are left out.

Columns: `ts`, `service`, `endpoint` (an empty string if the tag is missing), `over_ms` (`duration_ms - max_ms`).

Rows that already exist in `lab10.span_stream` must be included. After that, simulate new traffic, exactly once: `INSERT INTO lab10.span_stream SELECT * FROM lab10.span_stream_new;`
