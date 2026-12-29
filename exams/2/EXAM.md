# Mock Exam 2: IoT telemetry

**Time:** 2 hours · **Tasks:** 12 · **Pass:** 70 of 100 points

- Everything you need is provided in the database `lab2`, in local files, or in cloud storage. First run `CREATE DATABASE iot;` and create your own objects there.
- Local files are in the working folder of the SQL editor and of `./exam client`, so both `FROM INFILE 'name.csv'` and `file('name.csv')` work with just the file name.
- Cloud storage uses access key `examuser` and secret key `exampass123`.
- Use the exact names given. Column order matters in views.
- "Create a view" means a normal view (`CREATE VIEW`): the grader reads it to see the result of your query.
- Allowed: anything on clickhouse.com. Not allowed: AI tools.

## Task 1 (7 points)

Create a MergeTree table `iot.devices` that matches the local file `devices.parquet`, sorted by `device_id`, and load the file.

- `device_id` never exceeds 50,000: use the smallest suitable integer type.
- `model` has 5 distinct values: use an efficient type.
- `battery` needs only single precision (32 bits).
- `installed_on` and `retired_on` are dates. Only `retired_on` may be empty, and an empty value must stay `NULL`.

## Task 2 (8 points)

The local file `temperatures.tsv` is tab separated and has **no header**. Its columns are: device code, time, temperature in Fahrenheit, humidity. Look at the file first.

Load it into a MergeTree table `iot.temperatures`:

| Column | Type | Content |
|---|---|---|
| `device_id` | `UInt32` | the number in the device code, so `DEV-00012` becomes `12` |
| `measured_at` | `DateTime` | the time (UTC) |
| `temp_c` | `Float32` | Celsius, `(F - 32) * 5 / 9`, rounded to 1 decimal |
| `humidity` | `Int8` | as in the file; a missing value becomes `-1` |

## Task 3 (8 points)

The bucket folder `http://s3:9000/exam/iot/` holds monthly CSV files with a header: `usage_2024_12.csv`, `usage_2025_01.csv`, `usage_2025_02.csv`, `usage_2025_03.csv`. The columns are `day`, `device_id`, `wh`.

With a **single** INSERT statement, load only the three files of 2025 into a MergeTree table `iot.usage`. Columns: `day Date`, `device_id UInt32`, `wh UInt32`, and `source_file`, which holds the name of the file each row came from (for example `usage_2025_01.csv`).

## Task 4 (10 points)

Create `iot.metrics` with the same columns as `lab2.metrics` and copy all rows into it. Old data will be dropped one month at a time, so partition the table by month. Choose the primary key so that both queries read as little data as possible:

```sql
-- Query A
SELECT avg(value) FROM iot.metrics WHERE site_id = 3;
-- Query B
SELECT * FROM iot.metrics
WHERE site_id = 3 AND metric = 'power' AND ts >= '2025-02-10' AND ts < '2025-02-12';
```

There are 3 million rows, 4 sites, 5 metrics and 3,000 devices.

## Task 5 (8 points)

`lab2.raw_alerts` stores alerts as JSON text in `payload`, for example:

```json
{"device":17,"severity":"Medium","info":{"code":"E120"},"test":false}
```

Create a MergeTree table `iot.alerts` with the columns `received_at DateTime`, `device_id UInt32`, `severity` (in upper case) and `code`. Fill it from `lab2.raw_alerts`, without the alerts where `test` is true.

## Task 6 (7 points)

Create a view `iot.v_temp_15m` over `lab2.temps` for device 42 on 2025-02-10. Return one row per 15-minute interval, in time order.

Columns: `bucket` (start of the interval), `avg_temp` (rounded to 2 decimals), `max_temp`, `samples` (number of rows).

## Task 7 (8 points)

Create a view `iot.v_worst_devices` over `lab2.pings` with the 5 devices that have the most failed pings (`ok = 0`), most failures first. Break ties by lower `device_id`.

Columns: `device_id`, `failures`, `failure_rate` (failures / all pings, rounded to 4 decimals), `p99_latency` (exact 0.99 quantile of `latency_ms` over **successful** pings), `last_latency` (`latency_ms` of the device's most recent ping).

## Task 8 (8 points)

Create a MergeTree table `iot.overheat` and a materialized view `iot.mv_overheat` that fills it from `lab2.stream` with readings where `temp_c` is 80 or more.

Columns: `ts`, `device_id`, `temp_f` (`temp_c * 9 / 5 + 32`, rounded to 1 decimal), `note` (without leading and trailing spaces).

Rows that already exist in `lab2.stream` must be included. After that, simulate new traffic, exactly once: `INSERT INTO lab2.stream SELECT * FROM lab2.stream_new;`

## Task 9 (10 points)

Pre-compute the hourly energy use of each site from `lab2.energy`:

1. Create `iot.energy_hourly`, a SummingMergeTree table sorted by `(site_id, hour)`, with the columns `site_id`, `hour`, `wh` (total) and `samples` (number of rows).
2. Create a materialized view `iot.mv_energy_hourly` that fills it from `lab2.energy`, and load the existing data.
3. Then simulate new traffic, exactly once: `INSERT INTO lab2.energy SELECT * FROM lab2.energy_new;`
4. Create a view `iot.v_energy_hourly` over **`iot.energy_hourly`** that always returns exactly one correct row per site and hour. Columns: `site_id`, `hour`, `wh`, `samples`.

## Task 10 (8 points)

`lab2.gateway_logs` is sorted by `ts`. `error_code` has a few dozen distinct values in total, and any short period contains only a few of them. Add a data skipping index named `idx_error` of type `set` that speeds up searches such as `WHERE error_code = 240`, also for existing data.

## Task 11 (10 points)

Device states change all the time. Store them with a CollapsingMergeTree:

1. Create `iot.device_state` with the columns `device_id`, `status`, `battery` and `sign`, sorted by `device_id`.
2. Load `lab2.state_initial` as the first states.
3. `lab2.state_changes` holds the new state of some of the devices. Apply these changes using inserts only (no `ALTER TABLE ... UPDATE`, no deletes).
4. Create a view `iot.v_device_state` that returns the current state of each device, correct even before background merges. Columns: `device_id`, `status`, `battery`.

## Task 12 (8 points)

1. Create a dictionary `iot.dict_limits` on `lab2.limits`, which is identified by `site` **and** `kind`, with the attribute `max_value`.
2. Create a view `iot.v_over_limit` that uses the dictionary to count, per site, the rows of `lab2.samples` whose `value` is above the limit for their `site` and `kind`. Some sites have no limits: leave them out. Columns: `site`, `over_limit`.
