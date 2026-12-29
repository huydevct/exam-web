# Mock Exam 8: Logistics and delivery

**Time:** 2 hours · **Tasks:** 12 · **Pass:** 70 of 100 points

- Everything you need is provided in the database `lab8`, in local files, or in cloud storage. First run `CREATE DATABASE ship;` and create your own objects there.
- Local files are in the working folder of the SQL editor and of `./exam client`, so both `FROM INFILE 'name.csv'` and `file('name.csv')` work with just the file name.
- Cloud storage uses access key `examuser` and secret key `exampass123`.
- Use the exact names given. Column order matters in views.
- "Create a view" means a normal view (`CREATE VIEW`): the grader reads it to see the result of your query.
- Allowed: anything on clickhouse.com. Not allowed: AI tools.

## Task 1 (8 points)

The local file `ship_scans.tsv` is tab separated and has a header. Create a MergeTree table `ship.scans` with the same columns, sorted by `scan_id`, and load the file.

- `scan_id` is above 5 billion. `depot_id` is from 1 to 900.
- `event` has 4 distinct values.
- `temp_c` holds whole degrees from -35 to 60.
- `damage_note` is often missing, and a missing value must stay `NULL`. No other column is `Nullable`.
- `scanned_at` has milliseconds. They are needed later to put scans in order, so keep them, but do not store more precision than that.
- Use the smallest suitable types.

## Task 2 (9 points)

The local file `ship_parcels.csv` (with header) was written for people, not for machines. Look at it first. Load it into a MergeTree table `ship.parcels`:

| Column | Type | Content |
|---|---|---|
| `parcel_id` | `UInt32` | as in the file |
| `weight_g` | `UInt32` | the weight in grams: `1,250 g` becomes `1250`, and `2.3 kg` becomes exactly `2300` |
| `declared_value` | `Decimal(10,2)` | `$1,234.50` becomes `1234.50` |
| `volume_cm3` | `UInt32` | the product of the three numbers in `size`: `30x20x10 cm` becomes `6000` |

## Task 3 (7 points)

The file `http://s3:9000/exam/ship/rates.csv` has **no header**. Its columns are, in this order: postal code, district, zone, price, first valid day.

Load it into a MergeTree table `ship.rates` with the columns `postal_code` (`String`), `district` (`String`), `zone` (an efficient type for 3 distinct values), `price` (`Decimal(8,2)`) and `valid_from` (`Date`). All postal codes have 5 digits, and many start with `0`: `00107` must stay `00107`.

## Task 4 (10 points)

Create `ship.shipments` with the same columns as `lab8.shipments` (3 million rows, January to March 2025) and copy all rows into it. Old data will be dropped one month at a time, so partition the table by the month of `created_at`. Choose the primary key so that both queries read as little data as possible:

```sql
-- Query A
SELECT count(), sum(fee) FROM ship.shipments
WHERE carrier_id = 3 AND weight_g >= 20000 AND weight_g < 23000;
-- Query B
SELECT sum(fee) FROM ship.shipments
WHERE carrier_id = 3 AND created_at >= '2025-02-01' AND created_at < '2025-03-01';
```

There are 10 carriers. `weight_g` is spread evenly from 1 to 30,000.

## Task 5 (8 points)

`lab8.scan_log` holds all scans of all parcels. Some scans of a parcel are only a few hundred milliseconds apart, but no two scans of the same parcel have the same time.

Create a view `ship.v_open_parcels` with one row for each parcel whose **last** scan does not have the status `delivered`.

Columns: `parcel_id`, `first_depot` (`depot_id` of the first scan), `last_depot` (`depot_id` of the last scan), `last_status`, `duration_ms` (milliseconds between the first and the last scan), `scans` (number of scans).

## Task 6 (8 points)

Create a view `ship.v_route_times` over `lab8.deliveries` with one row per quarter of `picked_up_at` and route. Ignore parcels that are not delivered yet (`delivered_at` is `NULL`). The delivery time is the number of seconds from `picked_up_at` to `delivered_at`.

Columns: `quarter` (a `Date`, the first day of the quarter), `route`, `deliveries` (number of rows), `median_s` and `p95_s` (0.5 and 0.95 quantiles of the delivery time, computed with `quantileExact`), `late` (number of deliveries that took more than 72 hours).

## Task 7 (10 points)

Pre-compute what goes in and out of each depot per day from `lab8.movements`. The column `direction` is `in` or `out`, and `parcels` is the number of parcels moved.

1. Create `ship.depot_daily`, a SummingMergeTree table sorted by `(depot_id, day)`, with the columns `depot_id`, `day`, `arrived` (parcels in) and `departed` (parcels out).
2. Create a materialized view `ship.mv_depot_daily` that fills it from `lab8.movements`, and load the existing data.
3. Then simulate new traffic, exactly once: `INSERT INTO lab8.movements SELECT * FROM lab8.movements_new;`
4. Create a view `ship.v_depot_daily` over **`ship.depot_daily`** that returns exactly one row per depot and day, correct even before background merges. Columns: `depot_id`, `day`, `arrived`, `departed`, `balance` (`arrived` minus `departed`, summed over this day and all earlier days of the depot).

## Task 8 (9 points)

`lab8.arrivals` only has a depot code. New rows should get the city and region of the depot while they are inserted:

1. Create a dictionary `ship.dict_depots` on `lab8.depots`. The key is `code`, a string; the attributes are `city` and `region`.
2. Create a MergeTree table `ship.arrivals` with the columns `arrived_at`, `parcel_id`, `depot_code`, `city` and `region`.
3. Create a materialized view `ship.mv_arrivals` that fills it from `lab8.arrivals`, one row for each source row, and looks up `city` and `region` in the dictionary. Codes that are not in the dictionary get `unknown` in both columns.
4. Load the rows that already exist in `lab8.arrivals`, transformed in the same way.
5. Then simulate new traffic, exactly once: `INSERT INTO lab8.arrivals SELECT * FROM lab8.arrivals_new;`

## Task 9 (9 points)

The current manifest has to be built from two sources:

- `lab8.manifest_dump` is a full export. Every row is valid as of `exported_at`.
- `lab8.manifest_changes` is a change log. `op` is `I` (insert), `U` (update) or `D` (delete), valid as of `changed_at`. Some changes are **older** than the export and must not win over it.

For each `parcel_id`, the row with the latest time counts, whichever source it comes from. If it is a delete, the parcel no longer exists.

1. Create `ship.manifest`, a ReplacingMergeTree sorted by `parcel_id`, with the columns `parcel_id`, `status`, `depot_id`, `version` (`DateTime64(3)`) and `is_deleted` (`UInt8`). The engine must take care of both the version and the deletions.
2. Load both sources into it.
3. Create a view `ship.v_manifest` that returns the current rows of the parcels that still exist, correct even before background merges. Columns: `parcel_id`, `status`, `depot_id`.

## Task 10 (7 points)

An order consists of several boxes, and `lab8.labels` has one label per box. Delete the labels of exactly the boxes listed in `lab8.cancelled_boxes`; a box is identified by `order_id` **and** `box_no`. The other boxes of the same order stay. Use a lightweight delete.

## Task 11 (8 points)

`lab8.tracking` is sorted by `(depot_id, scanned_at)`, so the page "Where is my parcel?" scans the whole table:

```sql
SELECT scanned_at, depot_id, status
FROM lab8.tracking
WHERE tracking_code = 'VN00077777'
ORDER BY scanned_at;
```

Add a projection named `p_code` that makes this query fast, also for existing data. The column `raw_label` is large and the query does not need it, so the projection must not store it.

## Task 12 (7 points)

`lab8.pallets` is sorted by `seen_at`. `batch_code` is text: a `B` and a number that always has 8 digits, such as `B00123456`. New batches get higher numbers, so the codes grow roughly with time. This search scans the whole table:

```sql
SELECT * FROM lab8.pallets WHERE batch_code = 'B00123456';
```

Add **one** data skipping index named `idx_batch` that lets the query skip most granules, also for existing data. Any 8,192 neighbouring rows contain thousands of different codes, and the index must stay tiny: of the types `minmax` and `set`, choose the one that stores only two values per block.
