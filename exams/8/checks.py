"""Exam 8 checks. Each check is (points, description, function)."""
import re

TITLE = "Logistics and delivery"
LEVEL = "Khá khó"
LAB_DB, WORK_DB = "lab8", "ship"

STR = ["LowCardinality(String)", "Enum8*"]
DT = ["DateTime", "DateTime('UTC')"]
DT3 = ["DateTime64(3)", "DateTime64(3, 'UTC')"]
S3 = ("s3('http://s3:9000/exam/ship/rates.csv', 'examuser', 'exampass123', 'CSV', "
      "'postal_code String, district String, zone String, price Decimal(8,2), valid_from Date')")
MANIFEST = ("SELECT parcel_id, argMax(status, v), argMax(depot_id, v) FROM ("
            "SELECT parcel_id, toString(status) AS status, depot_id, exported_at AS v, 0 AS del FROM lab8.manifest_dump UNION ALL "
            "SELECT parcel_id, toString(status), depot_id, changed_at, op = 'D' FROM lab8.manifest_changes) GROUP BY parcel_id HAVING argMax(del, v) = 0")
WHERE_B = "carrier_id = 3 AND created_at >= '2025-02-01 00:00:00' AND created_at < '2025-03-01 00:00:00'"


def groups_on_read(c, view):
    """A window function alone does not add up rows that are not merged yet."""
    sql = c.table(view)["as_select"].lower()
    if not re.search(r"\bgroup by\b|\bfinal\b", sql):
        raise RuntimeError("the view relies on background merges: a depot and day can appear in several rows")
    return True


def mv_uses_dict(c):
    if "dictget" not in c.table("ship.mv_arrivals")["as_select"].lower():
        raise RuntimeError("ship.mv_arrivals does not use the dictionary")
    return c.mv_into("ship.mv_arrivals", "ship.arrivals", "lab8.arrivals")


def without_raw_label(c):
    cols = [r[0] for r in c.rows("SELECT DISTINCT column FROM system.projection_parts_columns WHERE active AND database='lab8' AND table='tracking' AND name='p_code'")]
    if not cols:
        raise RuntimeError("projection p_code holds no data")
    return "raw_label" not in cols


TASKS = {
    1: dict(title="Efficient types, milliseconds and NULLs", drop=["DROP TABLE IF EXISTS ship.scans SYNC"], checks=[
        (4, "column types follow the requirements",
         lambda c: c.typed("ship.scans", scan_id="UInt64", depot_id="UInt16", event=STR, temp_c="Int8",
                           damage_note=["Nullable(String)", "LowCardinality(Nullable(String))"], scanned_at=DT3)
         and c.key("ship.scans") == ["scan_id"]),
        (4, "all rows of ship_scans.tsv are loaded",
         lambda c: c.same_data(("toUInt64(scan_id), toInt64(depot_id), toString(event), toInt64(temp_c), ifNull(toString(damage_note), 'NULL'), toString(scanned_at)", "ship.scans"),
                               ("scan_id, depot_id, event, temp_c, ifNull(damage_note, 'NULL'), scanned_at",
                                "file('ship_scans.tsv', 'TSVWithNames', 'scan_id UInt64, depot_id Int64, event String, temp_c Int64, damage_note Nullable(String), scanned_at String')"))),
    ]),
    2: dict(title="Clean up numbers with units and separators", drop=["DROP TABLE IF EXISTS ship.parcels SYNC"], checks=[
        (2, "columns and types are as requested",
         lambda c: c.typed("ship.parcels", parcel_id="UInt32", weight_g="UInt32", declared_value="Decimal(10, 2)", volume_cm3="UInt32")),
        (3, "weight_g is right for grams and kilograms",
         lambda c: c.same_data(("toUInt64(parcel_id), toUInt64(weight_g)", "ship.parcels"),
                               ("parcel_id, if(endsWith(weight, 'kg'), toUInt64(replaceRegexpAll(weight, '[^0-9]', '')) * 100, toUInt64(replaceRegexpAll(weight, '[^0-9]', '')))", "file('ship_parcels.csv', 'CSVWithNames', 'parcel_id UInt64, weight String')"))),
        (2, "declared_value is right",
         lambda c: c.same_data(("toUInt64(parcel_id), toUInt64(declared_value * 100)", "ship.parcels"),
                               ("parcel_id, toUInt64(replaceRegexpAll(declared_value, '[^0-9]', ''))", "file('ship_parcels.csv', 'CSVWithNames', 'parcel_id UInt64, declared_value String')"))),
        (2, "volume_cm3 is right",
         lambda c: c.same_data(("toUInt64(parcel_id), toUInt64(volume_cm3)", "ship.parcels"),
                               ("parcel_id, toUInt64(arrayProduct(arrayMap(x -> toUInt64(x), extractAll(size, '[0-9]+'))))", "file('ship_parcels.csv', 'CSVWithNames', 'parcel_id UInt64, size String')"))),
    ]),
    3: dict(title="A cloud file without a header", drop=["DROP TABLE IF EXISTS ship.rates SYNC"], checks=[
        (3, "columns and types are as requested",
         lambda c: c.typed("ship.rates", postal_code="String", district="String", zone=STR, price="Decimal(8, 2)", valid_from="Date")),
        (4, "all rows are loaded, with the leading zeros",
         lambda c: c.same_data(("toString(postal_code), district, toString(zone), toUInt64(price * 100), toString(valid_from)", "ship.rates"),
                               ("postal_code, district, zone, toUInt64(price * 100), toString(valid_from)", S3))),
    ]),
    4: dict(title="Partition by month, key for equality and range", drop=["DROP TABLE IF EXISTS ship.shipments SYNC"], checks=[
        (2, "ship.shipments holds the same data as lab8.shipments",
         lambda c: c.same_data(("toDateTime(created_at), carrier_id, depot_id, weight_g, fee", "ship.shipments"),
                               ("created_at, carrier_id, depot_id, weight_g, fee", "lab8.shipments"))),
        (2, "the table is partitioned by month",
         lambda c: c.table("ship.shipments")["partition_key"] != "" and
         c.same("SELECT uniqExact(p), max(n) FROM (SELECT _partition_id AS p, uniqExact(toYYYYMM(created_at)) AS n FROM ship.shipments GROUP BY p)", "SELECT 3, 1")),
        (3, "query A reads only the needed weights of one carrier",
         lambda c: c.reads_at_most("ship.shipments", "carrier_id = 3 AND weight_g >= 20000 AND weight_g < 23000", 0.06)),
        (3, "query B reads one carrier in one month", lambda c: c.reads_at_most("ship.shipments", WHERE_B, 0.06)),
    ]),
    5: dict(title="First and last scan of each parcel", drop=["DROP VIEW IF EXISTS ship.v_open_parcels"], checks=[
        (8, "ship.v_open_parcels returns the right rows",
         lambda c: c.same("SELECT * FROM ship.v_open_parcels",
                          "SELECT parcel_id, argMin(depot_id, scanned_at), argMax(depot_id, scanned_at), argMax(status, scanned_at), "
                          "toUnixTimestamp64Milli(max(scanned_at)) - toUnixTimestamp64Milli(min(scanned_at)), count() "
                          "FROM lab8.scan_log GROUP BY parcel_id HAVING argMax(status, scanned_at) != 'delivered'")),
    ]),
    6: dict(title="Delivery time quantiles per quarter and route", drop=["DROP VIEW IF EXISTS ship.v_route_times"], checks=[
        (4, "quarter, route, deliveries and late are right",
         lambda c: c.same("SELECT quarter, route, deliveries, late FROM ship.v_route_times",
                          "SELECT toStartOfQuarter(picked_up_at), route, count(), countIf(delivered_at - picked_up_at > 259200) FROM lab8.deliveries WHERE delivered_at IS NOT NULL GROUP BY 1, 2")),
        (4, "median_s and p95_s are right",
         lambda c: c.same("SELECT quarter, route, median_s, p95_s FROM ship.v_route_times",
                          "SELECT toStartOfQuarter(picked_up_at), route, quantileExact(0.5)(delivered_at - picked_up_at), quantileExact(0.95)(delivered_at - picked_up_at) "
                          "FROM lab8.deliveries WHERE delivered_at IS NOT NULL GROUP BY 1, 2")),
    ]),
    7: dict(title="Daily depot balance with SummingMergeTree",
            drop=["DROP VIEW IF EXISTS ship.mv_depot_daily SYNC", "DROP VIEW IF EXISTS ship.v_depot_daily",
                  "DROP TABLE IF EXISTS ship.depot_daily SYNC"], checks=[
        (2, "ship.depot_daily is a SummingMergeTree ordered by (depot_id, day)",
         lambda c: c.engine("ship.depot_daily") == "SummingMergeTree" and c.key("ship.depot_daily") == ["depot_id", "day"]),
        (2, "ship.mv_depot_daily writes from lab8.movements to it",
         lambda c: c.mv_into("ship.mv_depot_daily", "ship.depot_daily", "lab8.movements")),
        (1, "lab8.movements_new was inserted into lab8.movements once", lambda c: c.one("SELECT count() FROM lab8.movements") == 218000),
        (3, "ship.v_depot_daily has one row per depot and day, with old and new data",
         lambda c: c.one("SELECT count() FROM lab8.movements") == 218000 and groups_on_read(c, "ship.v_depot_daily") and
         c.same("SELECT depot_id, day, arrived, departed FROM ship.v_depot_daily",
                "SELECT depot_id, toDate(moved_at), sumIf(parcels, direction = 'in'), sumIf(parcels, direction = 'out') FROM lab8.movements GROUP BY 1, 2")),
        (2, "balance is right",
         lambda c: c.one("SELECT count() FROM lab8.movements") == 218000 and groups_on_read(c, "ship.v_depot_daily") and
         c.same("SELECT * FROM ship.v_depot_daily",
                "SELECT depot_id, day, a, d, sum(toInt64(a) - toInt64(d)) OVER (PARTITION BY depot_id ORDER BY day) FROM ("
                "SELECT depot_id, toDate(moved_at) AS day, sumIf(parcels, direction = 'in') AS a, sumIf(parcels, direction = 'out') AS d FROM lab8.movements GROUP BY 1, 2)")),
    ]),
    8: dict(title="Enrich rows on insert with a dictionary",
            drop=["DROP VIEW IF EXISTS ship.mv_arrivals SYNC", "DROP TABLE IF EXISTS ship.arrivals SYNC", "DROP DICTIONARY IF EXISTS ship.dict_depots"], checks=[
        (3, "ship.dict_depots returns city and region by code",
         lambda c: c.same("SELECT dictGet('ship.dict_depots', 'city', tuple('SGN-07')), dictGet('ship.dict_depots', 'region', tuple('SGN-07'))",
                          "SELECT city, region FROM lab8.depots WHERE code = 'SGN-07'")),
        (2, "ship.mv_arrivals uses it and writes from lab8.arrivals to ship.arrivals", mv_uses_dict),
        (1, "lab8.arrivals_new was inserted into lab8.arrivals once", lambda c: c.one("SELECT count() FROM lab8.arrivals") == 109000),
        (3, "ship.arrivals holds old and new rows with city and region",
         lambda c: c.one("SELECT count() FROM lab8.arrivals") == 109000 and
         c.same_data(("toDateTime(arrived_at), toUInt32(parcel_id), toString(depot_code), toString(city), toString(region)", "ship.arrivals"),
                     ("a.arrived_at, a.parcel_id, a.depot_code, if(d.code = '', 'unknown', d.city), if(d.code = '', 'unknown', d.region)",
                      "lab8.arrivals a LEFT JOIN lab8.depots d ON d.code = a.depot_code"))),
    ]),
    9: dict(title="Merge a dump and a change log",
            drop=["DROP VIEW IF EXISTS ship.v_manifest", "DROP TABLE IF EXISTS ship.manifest SYNC"], checks=[
        (3, "ship.manifest is a ReplacingMergeTree(version, is_deleted) ordered by parcel_id",
         lambda c: "ReplacingMergeTree(version, is_deleted)" in c.table("ship.manifest")["engine_full"] and c.key("ship.manifest") == ["parcel_id"]
         and c.typed("ship.manifest", version=DT3, is_deleted="UInt8")),
        (3, "both sources are loaded, with the right version and is_deleted",
         lambda c: c.same("SELECT parcel_id, toString(status), depot_id FROM ship.manifest FINAL WHERE is_deleted = 0", MANIFEST)),
        (3, "ship.v_manifest returns the parcels that still exist",
         lambda c: c.dedups_on_read("ship.v_manifest") and c.same("SELECT * FROM ship.v_manifest", MANIFEST)),
    ]),
    10: dict(title="Lightweight delete on two columns", checks=[
        (4, "exactly the labels of the cancelled boxes are gone",
         lambda c: c.same_data(("order_id, box_no, label", "lab8.labels"),
                               ("toUInt32(intDiv(number,4) + 1), toUInt8(number%4 + 1), concat('LBL-', toString(number))",
                                "numbers(200000) WHERE (intDiv(number,4) + 1, number%4 + 1) NOT IN (SELECT number*17 + 3, cityHash64(number)%4 + 1 FROM numbers(2500))"))),
        (3, "a lightweight delete was used, not a heavy mutation",
         lambda c: c.same("SELECT countIf(command LIKE '%_row_exists%') > 0, countIf(command ILIKE '%DELETE WHERE%') "
                          "FROM system.mutations WHERE database='lab8' AND table='labels'", "SELECT 1, 0")),
    ]),
    11: dict(title="Projection without the large column", checks=[
        (3, "projection p_code is materialized for the existing data", lambda c: c.projection_complete("lab8.tracking", "p_code")),
        (2, "it does not store raw_label", without_raw_label),
        (3, "the query uses it and reads only a few granules",
         lambda c: c.uses("SELECT scanned_at, depot_id, status FROM lab8.tracking WHERE tracking_code = 'VN00077777' ORDER BY scanned_at", "p_code")
         and c.marks("SELECT scanned_at, depot_id, status FROM lab8.tracking WHERE tracking_code = 'VN00077777' ORDER BY scanned_at") <= 12),
    ]),
    12: dict(title="Skipping index on growing text codes", checks=[
        (3, "index idx_batch of type minmax exists", lambda c: c.index("lab8.pallets", "idx_batch", "minmax")),
        (4, "the query skips most granules of the existing data",
         lambda c: c.reads_at_most("lab8.pallets", "batch_code = 'B00123456'", 0.1)),
    ]),
}
