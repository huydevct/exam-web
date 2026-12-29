# Mock Exam 5: Ride hailing

**Time:** 2 hours · **Tasks:** 12 · **Pass:** 70 of 100 points

- Everything you need is provided in the database `lab5`, in local files, or in cloud storage. First run `CREATE DATABASE ride;` and create your own objects there.
- Local files are in the working folder of the SQL editor and of `./exam client`, so both `FROM INFILE 'name.csv'` and `file('name.csv')` work with just the file name.
- Cloud storage uses access key `examuser` and secret key `exampass123`.
- Use the exact names given. Column order matters in views.
- "Create a view" means a normal view (`CREATE VIEW`): the grader reads it to see the result of your query.
- Allowed: anything on clickhouse.com. Not allowed: AI tools.

## Task 1 (9 points)

The local file `ride_drivers.tsv` is tab separated, with a header, and was typed in by hand. Look at the file first. Load it into a MergeTree table `ride.drivers`, sorted by `driver_id`:

| Column | Type | Content |
|---|---|---|
| `driver_id` | the smallest suitable integer | as in the file, never above 60,000 |
| `phone` | `String` | digits only, so `+84 912-345678` becomes `84912345678` |
| `vehicle` | an efficient type | in lower case, without leading and trailing spaces |
| `rating` | `Nullable(Float32)` | as in the file; an empty value or `n/a` becomes `NULL` |
| `total_km` | `UInt32` | the file uses commas between thousands, so `12,345` becomes `12345` |
| `joined` | `Date` | the file uses `day.month.year` |

## Task 2 (8 points)

The bucket folder `http://s3:9000/exam/ride/` holds one CSV file with header per city: `trips_hanoi_2025.csv`, `trips_danang_2025.csv` and `trips_saigon_2025.csv`. There is also `trips_sandbox_2025.csv` with test data, which must **not** be loaded. The columns are `trip_id`, `started_at`, `distance_m`, `fare_vnd`; the city is only in the file name.

Load the three city files into a MergeTree table `ride.city_trips` with the columns `trip_id UInt32`, `city` (`hanoi`, `danang` or `saigon`, in an efficient type), `started_at DateTime`, `distance_m UInt32`, `fare_vnd UInt32`. One INSERT statement is enough.

## Task 3 (9 points)

Create `ride.trip_log` with the same columns as `lab5.trip_log` (3 million rows) and copy all rows into it. The driver app runs only these two queries, for one driver at a time. Choose the primary key so that **both** read as little data as possible:

```sql
-- Query A
SELECT count(), sum(fare_vnd) FROM ride.trip_log WHERE driver_id = 1234;
-- Query B
SELECT * FROM ride.trip_log WHERE zone_id = 12 AND driver_id = 1234;
```

There are 40 zones and 5,000 drivers. Every driver works in all zones.

## Task 4 (8 points)

Create a view `ride.v_city_durations` over `lab5.rides`. Only rides with `status = 'completed'` count. Cancelled rides can have a `finished_at` too, and rides in progress have none. Return one row per city.

Columns:

- `city`
- `completed`: number of completed rides
- `avg_min`: average duration in minutes, calculated from the exact seconds (a ride of 90 seconds lasts 1.5 minutes), rounded to 2 decimals
- `avg_airport_min`: the same, only over completed rides with `to_airport = true`
- `overnight`: number of completed rides that finished on a later calendar day than they started

## Task 5 (8 points)

Create a view `ride.v_wait_times` over `lab5.ride_requests` for requests made on 2025-03-08. Return one row per 30-minute interval, in time order.

Columns: `bucket` (start of the interval), `requests` (all requests), `p50`, `p90`, `p99` (exact 0.5, 0.9 and 0.99 quantiles of `wait_s`, only over **accepted** requests, as three separate columns). Use `quantileExact` or `quantilesExact`.

## Task 6 (10 points)

Pre-compute daily figures per city from `lab5.finished_rides`. Fares are in dong, so totals get large.

1. Create `ride.city_daily`, a SummingMergeTree table sorted by `(city, day)`, with the columns `city`, `day`, `rides`, `distance_m` and `fare_vnd` (totals).
2. Create a materialized view `ride.mv_city_daily` that fills it from `lab5.finished_rides`, and load the existing data.
3. Then simulate new traffic, exactly once: `INSERT INTO lab5.finished_rides SELECT * FROM lab5.finished_rides_new;`
4. Create a view `ride.v_city_daily` over **`ride.city_daily`** that always returns exactly one correct row per city and day. Columns: `city`, `day`, `rides`, `avg_fare` (fare per ride), `fare_per_km` (total fare / total kilometres). Round both to 2 decimals.

## Task 7 (8 points)

Create a MergeTree table `ride.cancellations` and a materialized view `ride.mv_cancellations` that fills it from `lab5.ride_stream` with the cancelled rides only. `status` is not always written in the same letter case. For cancelled rides, `note` looks like `Driver:No show`.

Columns: `ts`, `ride_id`, `cancelled_by` (the part before the colon, in lower case), `reason` (the part after the colon, in lower case and with every space replaced by `_`, so `Too far away` becomes `too_far_away`).

Rows that already exist in `lab5.ride_stream` must be included. After that, simulate new traffic, exactly once: `INSERT INTO lab5.ride_stream SELECT * FROM lab5.ride_stream_new;`

## Task 8 (8 points)

`lab5.payments` is sorted by `payment_id`. The app shows the payments of one rider:

```sql
SELECT paid_at, amount_vnd FROM lab5.payments WHERE rider_id = 777 ORDER BY paid_at;
```

Add a projection named `p_rider` to the table that makes this query fast, also for existing data. To save disk space, the projection must store exactly the three columns that the query uses, and not the others.

## Task 9 (8 points)

`lab5.invoices` is sorted by `ride_id`. Support staff search it in three ways:

```sql
SELECT * FROM lab5.invoices WHERE driver_id = 555;
SELECT * FROM lab5.invoices WHERE coupon_id = 1234567;
SELECT * FROM lab5.invoices WHERE trace_id = 8500000;
```

A `minmax` data skipping index helps only one of these searches. Look at the data, find out which one, and add **one** index, named `idx_search`, for it. It must work for existing data too. Do not add other indexes.

## Task 10 (9 points)

Keep the current status of all drivers in a CollapsingMergeTree:

1. Create `ride.driver_status` with the columns `driver_id`, `status` and `sign`, sorted by `driver_id`. Load `lab5.shift_start` as the first states.
2. `lab5.shift_changes` has at most one row per driver, with the old and the new status. Apply the changes using inserts only. An empty `new_status` means that the driver has gone home: this driver no longer has a status.
3. Create a view `ride.v_status_count` over `ride.driver_status` that returns the number of drivers per current status, correct even before background merges. Columns: `status`, `drivers`. A status that no driver has any more must not appear.

## Task 11 (8 points)

`lab5.tariffs` holds the price per kilometre of each city. A price is valid from `valid_from` to `valid_to`, both days included.

1. Create a dictionary `ride.dict_tariffs` on `lab5.tariffs` that finds `vnd_per_km` for a `city_id` **and a date**, so that `dictGet('ride.dict_tariffs', 'vnd_per_km', city_id, date)` works.
2. Create a view `ride.v_city_income` over `lab5.city_trips` that uses the dictionary. Return one row per city. Columns: `city_id`, `income` (sum of `km` times the price that was valid on `trip_date`), `no_tariff` (number of trips on a date without a valid price; they add 0 to `income`).

## Task 12 (7 points)

`lab5.meter_readings` contains broken records. Delete the rows where at least one of these is true, and keep all others:

- the ride finished before it started
- the distance is 0, but the fare is more than 0

Rides that have not finished yet have `NULL` in `finished_at`; that alone is not an error. Use a lightweight delete.
