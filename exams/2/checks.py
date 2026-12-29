"""Exam 2 checks. Each check is (points, description, function)."""
TITLE = "IoT telemetry"
LEVEL = "Trung bình"
LAB_DB, WORK_DB = "lab2", "iot"

S3 = "s3('http://s3:9000/exam/iot/usage_2025_0{1..3}.csv', 'examuser', 'exampass123', 'CSVWithNames', 'day Date, device_id UInt32, wh UInt32')"
STR = ["LowCardinality(String)", "Enum8*"]
CUR = ("SELECT i.device_id, if(c.device_id = 0, toString(i.status), toString(c.status)), if(c.device_id = 0, i.battery, c.battery) "
       "FROM lab2.state_initial i LEFT JOIN lab2.state_changes c ON c.device_id = i.device_id")
OVER = "SELECT ts, device_id, round(temp_c * 9 / 5 + 32, 1) AS temp_f, trim(note) AS note FROM lab2.stream WHERE temp_c >= 80"

TASKS = {
    1: dict(title="Match a Parquet file and load it", drop=["DROP TABLE IF EXISTS iot.devices SYNC"], checks=[
        (3, "column types follow the requirements",
         lambda c: c.typed("iot.devices", device_id="UInt16", name="String", model=STR, battery="Float32",
                           installed_on="Date", retired_on="Nullable(Date)")),
        (4, "all rows of devices.parquet are loaded",
         lambda c: c.same("SELECT device_id, name, toString(model), battery, installed_on, retired_on FROM iot.devices",
                          "SELECT * FROM file('devices.parquet', 'Parquet')")),
    ]),
    2: dict(title="Load a headerless TSV with transformations", drop=["DROP TABLE IF EXISTS iot.temperatures SYNC"], checks=[
        (3, "columns and types are as requested",
         lambda c: c.typed("iot.temperatures", device_id="UInt32", measured_at=["DateTime", "DateTime('UTC')"],
                           temp_c="Float32", humidity="Int8")),
        (5, "the data matches the file after the transformations",
         lambda c: c.same_data(("toUInt64(device_id), toInt64(toUnixTimestamp(measured_at)), toInt64(round(temp_c * 10)), toInt64(humidity)", "iot.temperatures"),
                               ("toUInt64(substring(device, 5)), toInt64(toUnixTimestamp(parseDateTimeBestEffort(at, 'UTC'))), "
                                "toInt64(round(toFloat32(round((temp_f - 32) * 5 / 9, 1)) * 10)), toInt64(ifNull(humidity, -1))",
                                "file('temperatures.tsv', 'TSV', 'device String, at String, temp_f Float64, humidity Nullable(Int32)')"))),
    ]),
    3: dict(title="Load several files from cloud storage", drop=["DROP TABLE IF EXISTS iot.usage SYNC"], checks=[
        (3, "only the files of January to March 2025 are loaded",
         lambda c: c.same("SELECT count(), min(day), max(day) FROM iot.usage", "SELECT 63000, '2025-01-01', '2025-03-31'")),
        (3, "day, device_id and wh match the files",
         lambda c: c.same_data(("toString(toDate(day)), toUInt64(device_id), toUInt64(wh)", "iot.usage"),
                               ("toString(day), toUInt64(device_id), toUInt64(wh)", S3))),
        (2, "source_file holds the file name",
         lambda c: c.same("SELECT toString(source_file), count() FROM iot.usage GROUP BY 1", f"SELECT _file, count() FROM {S3} GROUP BY 1")),
    ]),
    4: dict(title="Primary key and partitioning", drop=["DROP TABLE IF EXISTS iot.metrics SYNC"], checks=[
        (2, "iot.metrics holds the same data as lab2.metrics",
         lambda c: c.same_data(("ts, site_id, toString(metric), device_id, value", "iot.metrics"),
                               ("ts, site_id, toString(metric), device_id, value", "lab2.metrics"))),
        (2, "the table is partitioned by month",
         lambda c: c.same("SELECT count(), countIf(toYYYYMM(min_time) != toYYYYMM(max_time)) FROM (SELECT partition, min(min_time) AS min_time, max(max_time) AS max_time "
                          "FROM system.parts WHERE active AND database='iot' AND table='metrics' GROUP BY partition)",
                          "SELECT uniqExact(toYYYYMM(ts)), 0 FROM lab2.metrics")),
        (3, "query A skips most of the table", lambda c: c.reads_at_most("iot.metrics", "site_id = 3", 0.45)),
        (3, "query B reads only a few granules",
         lambda c: c.reads_at_most("iot.metrics", "site_id = 3 AND metric = 'power' AND ts >= '2025-02-10' AND ts < '2025-02-12'", 0, floor=5)),
    ]),
    5: dict(title="Copy a table and parse JSON on the way", drop=["DROP TABLE IF EXISTS iot.alerts SYNC"], checks=[
        (2, "test alerts are left out",
         lambda c: c.same("SELECT count() FROM iot.alerts", "SELECT countIf(NOT JSONExtractBool(payload, 'test')) FROM lab2.raw_alerts")),
        (6, "all columns hold the right values",
         lambda c: c.same_data(("toDateTime(received_at), toUInt64(device_id), toString(severity), toString(code)", "iot.alerts"),
                               ("received_at, toUInt64(JSONExtractUInt(payload, 'device')), upper(JSONExtractString(payload, 'severity')), JSONExtractString(payload, 'info', 'code')",
                                "lab2.raw_alerts WHERE NOT JSONExtractBool(payload, 'test')"))),
    ]),
    6: dict(title="15-minute time buckets", drop=["DROP VIEW IF EXISTS iot.v_temp_15m"], checks=[
        (5, "iot.v_temp_15m returns the right rows",
         lambda c: c.same("SELECT * FROM iot.v_temp_15m",
                          "SELECT toStartOfFifteenMinutes(ts), round(avg(temp), 2), max(temp), count() FROM lab2.temps "
                          "WHERE device_id = 42 AND toDate(ts) = '2025-02-10' GROUP BY 1")),
        (2, "rows are in time order",
         lambda c: c.same("SELECT bucket FROM iot.v_temp_15m",
                          "SELECT DISTINCT toStartOfFifteenMinutes(ts) AS b FROM lab2.temps WHERE device_id = 42 AND toDate(ts) = '2025-02-10' ORDER BY b", ordered=True)),
    ]),
    7: dict(title="Conditional aggregates, top 5", drop=["DROP VIEW IF EXISTS iot.v_worst_devices"], checks=[
        (8, "iot.v_worst_devices returns the right 5 rows in the right order",
         lambda c: c.same("SELECT * FROM iot.v_worst_devices",
                          "SELECT device_id, countIf(ok = 0) AS f, round(f / count(), 4), quantileExactIf(0.99)(latency_ms, ok = 1), argMax(latency_ms, ts) "
                          "FROM lab2.pings GROUP BY device_id ORDER BY f DESC, device_id LIMIT 5", ordered=True)),
    ]),
    8: dict(title="Materialized view without aggregation",
            drop=["DROP VIEW IF EXISTS iot.mv_overheat SYNC", "DROP TABLE IF EXISTS iot.overheat SYNC"], checks=[
        (3, "iot.mv_overheat writes from lab2.stream to iot.overheat",
         lambda c: c.mv_into("iot.mv_overheat", "iot.overheat", "lab2.stream")),
        (1, "lab2.stream_new was inserted into lab2.stream once", lambda c: c.one("SELECT count() FROM lab2.stream") == 110000),
        (4, "iot.overheat holds old and new rows, transformed",
         lambda c: c.one("SELECT count() FROM lab2.stream") == 110000 and
         c.same("SELECT ts, device_id, temp_f, note FROM iot.overheat", OVER)),
    ]),
    9: dict(title="Materialized view with SummingMergeTree",
            drop=["DROP VIEW IF EXISTS iot.mv_energy_hourly SYNC", "DROP VIEW IF EXISTS iot.v_energy_hourly",
                  "DROP TABLE IF EXISTS iot.energy_hourly SYNC"], checks=[
        (3, "iot.energy_hourly is a SummingMergeTree ordered by (site_id, hour)",
         lambda c: c.engine("iot.energy_hourly") == "SummingMergeTree" and c.key("iot.energy_hourly") == ["site_id", "hour"]),
        (2, "iot.mv_energy_hourly writes from lab2.energy to it",
         lambda c: c.mv_into("iot.mv_energy_hourly", "iot.energy_hourly", "lab2.energy")),
        (1, "lab2.energy_new was inserted into lab2.energy once", lambda c: c.one("SELECT count() FROM lab2.energy") == 215000),
        (4, "iot.v_energy_hourly returns one correct row per site and hour",
         lambda c: c.one("SELECT count() FROM lab2.energy") == 215000 and
         c.same("SELECT * FROM iot.v_energy_hourly", "SELECT site_id, toStartOfHour(ts), sum(wh), count() FROM lab2.energy GROUP BY 1, 2")),
    ]),
    10: dict(title="Add a set skipping index", checks=[
        (3, "index idx_error of type set exists", lambda c: c.index("lab2.gateway_logs", "idx_error", "set")),
        (5, "it prunes granules of the existing data",
         lambda c: c.reads_at_most("lab2.gateway_logs", "error_code = 240", 0.35)),
    ]),
    11: dict(title="Frequent updates with CollapsingMergeTree",
             drop=["DROP VIEW IF EXISTS iot.v_device_state", "DROP TABLE IF EXISTS iot.device_state SYNC"], checks=[
        (3, "iot.device_state is a CollapsingMergeTree(sign) ordered by device_id",
         lambda c: "CollapsingMergeTree(sign)" in c.table("iot.device_state")["engine_full"] and c.key("iot.device_state") == ["device_id"]),
        (3, "old states are cancelled by rows with sign = -1 and the same values",
         lambda c: c.same("SELECT device_id, toString(status), battery FROM iot.device_state GROUP BY device_id, status, battery HAVING sum(sign) != 0", CUR)),
        (4, "iot.v_device_state returns the current states",
         lambda c: c.same("SELECT device_id, toString(status), battery FROM iot.v_device_state", CUR)),
    ]),
    12: dict(title="Dictionary with a composite key",
             drop=["DROP VIEW IF EXISTS iot.v_over_limit", "DROP DICTIONARY IF EXISTS iot.dict_limits"], checks=[
        (4, "iot.dict_limits returns max_value by (site, kind)",
         lambda c: c.same("SELECT dictGet('iot.dict_limits', 'max_value', ('S3', 'power'))",
                          "SELECT max_value FROM lab2.limits WHERE site = 'S3' AND kind = 'power'")),
        (4, "iot.v_over_limit returns the right rows",
         lambda c: c.same("SELECT site, over_limit FROM iot.v_over_limit",
                          "SELECT s.site, count() FROM lab2.samples s INNER JOIN lab2.limits l ON l.site = s.site AND l.kind = s.kind "
                          "WHERE s.value > l.max_value GROUP BY s.site")),
    ]),
}
