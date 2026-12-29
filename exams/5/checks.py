"""Exam 5 checks. Each check is (points, description, function)."""
TITLE = "Ride hailing"
LEVEL = "Trung bình"
LAB_DB, WORK_DB = "lab5", "ride"

STR = ["LowCardinality(String)", "Enum8*"]
TSV = "file('ride_drivers.tsv', 'TSVWithNames', 'driver_id UInt64, phone String, vehicle String, rating String, total_km String, joined String')"
S3 = ("s3('http://s3:9000/exam/ride/trips_*_2025.csv', 'examuser', 'exampass123', 'CSVWithNames', "
      "'trip_id UInt64, started_at DateTime, distance_m UInt64, fare_vnd UInt64') WHERE _file NOT LIKE '%sandbox%'")
SECS = "(toUnixTimestamp(assumeNotNull(finished_at)) - toUnixTimestamp(started_at))"
CANCELLED = ("toUnixTimestamp(ts), ride_id, lower(splitByChar(':', note)[1]), arrayStringConcat(splitByChar(' ', lower(splitByChar(':', note)[2])), '_')",
             "lab5.ride_stream WHERE status ILIKE 'cancelled'")
CURRENT = ("(SELECT s.driver_id AS driver_id, if(c.driver_id = 0, toString(s.status), toString(c.new_status)) AS st "
           "FROM lab5.shift_start s LEFT JOIN lab5.shift_changes c ON c.driver_id = s.driver_id) WHERE st != ''")


def nets_signs(c, view):
    sql = c.table(view)["as_select"].lower()
    if "sign" not in sql and "final" not in sql:
        raise RuntimeError("the view relies on background merges: cancelled rows can be counted at any time")
    if not any(x in sql for x in ("final", "having", "where")):
        raise RuntimeError("the view can return a status with 0 drivers until background merges have run")
    return True


def one_index(c, table):
    db, t = table.split(".")
    n = c.one(f"SELECT count() FROM system.data_skipping_indices WHERE database='{db}' AND table='{t}'")
    if n > 1:
        raise RuntimeError(f"the table has {n} skipping indexes")
    return True


TASKS = {
    1: dict(title="Clean a hand-typed TSV file", drop=["DROP TABLE IF EXISTS ride.drivers SYNC"], checks=[
        (3, "column types follow the requirements",
         lambda c: c.typed("ride.drivers", driver_id="UInt16", phone="String", vehicle=STR, rating="Nullable(Float32)", total_km="UInt32", joined="Date")),
        (3, "phone, vehicle and joined are cleaned",
         lambda c: c.same_data(("toUInt64(driver_id), phone, toString(vehicle), toString(joined)", "ride.drivers"),
                               ("driver_id, replaceRegexpAll(phone, '[^0-9]', ''), lower(trimBoth(vehicle)), "
                                "concat(substring(joined, 7, 4), '-', substring(joined, 4, 2), '-', substring(joined, 1, 2))", TSV))),
        (3, "rating and total_km are right",
         lambda c: c.same_data(("toUInt64(driver_id), toInt64(ifNull(round(rating * 100), -1)), toUInt64(total_km)", "ride.drivers"),
                               ("driver_id, if(rating IN ('', 'n/a'), toInt64(-1), toInt64OrZero(replaceOne(rating, '.', ''))), toUInt64(replaceAll(total_km, ',', ''))", TSV))),
    ]),
    2: dict(title="Take a column from the S3 file name", drop=["DROP TABLE IF EXISTS ride.city_trips SYNC"], checks=[
        (2, "columns and types are as requested",
         lambda c: c.typed("ride.city_trips", trip_id="UInt32", city=STR, started_at=["DateTime", "DateTime('UTC')"], distance_m="UInt32", fare_vnd="UInt32")),
        (3, "only the three city files are loaded, with the right city",
         lambda c: c.same("SELECT toString(city), count() FROM ride.city_trips GROUP BY 1", f"SELECT splitByChar('_', _file)[2], count() FROM {S3} GROUP BY 1")),
        (3, "all values match the files",
         lambda c: c.same_data(("toUInt64(trip_id), toString(city), toUnixTimestamp(started_at), toUInt64(distance_m), toUInt64(fare_vnd)", "ride.city_trips"),
                               ("trip_id, splitByChar('_', _file)[2], toUnixTimestamp(started_at), distance_m, fare_vnd", S3))),
    ]),
    3: dict(title="Primary key when every query has the same filter", drop=["DROP TABLE IF EXISTS ride.trip_log SYNC"], checks=[
        (2, "ride.trip_log holds the same data as lab5.trip_log",
         lambda c: c.same_data(("requested_at, zone_id, driver_id, distance_m, fare_vnd", "ride.trip_log"),
                               ("requested_at, zone_id, driver_id, distance_m, fare_vnd", "lab5.trip_log"))),
        (4, "query A reads only a few granules", lambda c: c.reads_at_most("ride.trip_log", "driver_id = 1234", 0, floor=10)),
        (3, "query B reads only a few granules",
         lambda c: c.reads_at_most("ride.trip_log", "driver_id = 1234", 0, floor=10) and
         c.reads_at_most("ride.trip_log", "zone_id = 12 AND driver_id = 1234", 0, floor=10)),
    ]),
    4: dict(title="Durations with conditional averages", drop=["DROP VIEW IF EXISTS ride.v_city_durations"], checks=[
        (5, "city, completed, avg_min and avg_airport_min are right",
         lambda c: c.same("SELECT city, completed, avg_min, avg_airport_min FROM ride.v_city_durations",
                          f"SELECT city, count(), round(avg({SECS}) / 60, 2), round(avgIf({SECS}, to_airport) / 60, 2) "
                          "FROM lab5.rides WHERE status = 'completed' GROUP BY city")),
        (3, "overnight is right",
         lambda c: c.same("SELECT city, overnight FROM ride.v_city_durations",
                          "SELECT city, countIf(toDate(assumeNotNull(finished_at)) > toDate(started_at)) FROM lab5.rides WHERE status = 'completed' GROUP BY city")),
    ]),
    5: dict(title="Exact quantiles per half hour", drop=["DROP VIEW IF EXISTS ride.v_wait_times"], checks=[
        (6, "ride.v_wait_times returns the right rows",
         lambda c: c.same("SELECT * FROM ride.v_wait_times",
                          "SELECT toStartOfInterval(requested_at, INTERVAL 30 MINUTE), count(), quantileExactIf(0.5)(wait_s, accepted), "
                          "quantileExactIf(0.9)(wait_s, accepted), quantileExactIf(0.99)(wait_s, accepted) "
                          "FROM lab5.ride_requests WHERE toDate(requested_at) = '2025-03-08' GROUP BY 1")),
        (2, "rows are in time order",
         lambda c: c.same("SELECT bucket FROM ride.v_wait_times",
                          "SELECT DISTINCT toStartOfInterval(requested_at, INTERVAL 30 MINUTE) AS b FROM lab5.ride_requests "
                          "WHERE toDate(requested_at) = '2025-03-08' ORDER BY b", ordered=True)),
    ]),
    6: dict(title="Several sums, averages derived on read",
            drop=["DROP VIEW IF EXISTS ride.mv_city_daily SYNC", "DROP VIEW IF EXISTS ride.v_city_daily", "DROP TABLE IF EXISTS ride.city_daily SYNC"], checks=[
        (2, "ride.city_daily is a SummingMergeTree ordered by (city, day)",
         lambda c: c.engine("ride.city_daily") == "SummingMergeTree" and c.key("ride.city_daily") == ["city", "day"]),
        (2, "ride.mv_city_daily writes from lab5.finished_rides to it",
         lambda c: c.mv_into("ride.mv_city_daily", "ride.city_daily", "lab5.finished_rides")),
        (1, "lab5.finished_rides_new was inserted into lab5.finished_rides once",
         lambda c: c.one("SELECT count() FROM lab5.finished_rides") == 330000),
        (2, "the totals in ride.city_daily are right",
         lambda c: c.one("SELECT count() FROM lab5.finished_rides") == 330000 and
         c.same("SELECT city, day, sum(rides), sum(distance_m), sum(fare_vnd) FROM ride.city_daily GROUP BY city, day",
                "SELECT city, toDate(finished_at), count(), sum(distance_m), sum(fare_vnd) FROM lab5.finished_rides GROUP BY 1, 2")),
        (3, "ride.v_city_daily returns one correct row per city and day",
         lambda c: c.one("SELECT count() FROM lab5.finished_rides") == 330000 and c.dedups_on_read("ride.v_city_daily") and
         c.same("SELECT * FROM ride.v_city_daily",
                "SELECT city, toDate(finished_at), count(), round(sum(fare_vnd) / count(), 2), round(sum(fare_vnd) / (sum(distance_m) / 1000), 2) "
                "FROM lab5.finished_rides GROUP BY 1, 2")),
    ]),
    7: dict(title="Route cancelled rides to their own table",
            drop=["DROP VIEW IF EXISTS ride.mv_cancellations SYNC", "DROP TABLE IF EXISTS ride.cancellations SYNC"], checks=[
        (3, "ride.mv_cancellations writes from lab5.ride_stream to ride.cancellations",
         lambda c: c.mv_into("ride.mv_cancellations", "ride.cancellations", "lab5.ride_stream")),
        (1, "lab5.ride_stream_new was inserted into lab5.ride_stream once", lambda c: c.one("SELECT count() FROM lab5.ride_stream") == 100000),
        (4, "ride.cancellations holds old and new cancelled rides, transformed",
         lambda c: c.one("SELECT count() FROM lab5.ride_stream") == 100000 and
         c.same_data(("toUnixTimestamp(ts), ride_id, toString(cancelled_by), toString(reason)", "ride.cancellations"), CANCELLED)),
    ]),
    8: dict(title="Projection with only the needed columns", checks=[
        (2, "projection p_rider stores exactly the three columns",
         lambda c: c.same("SELECT DISTINCT column FROM system.projection_parts_columns WHERE active AND database='lab5' AND table='payments' AND name='p_rider'",
                          "SELECT arrayJoin(['paid_at', 'rider_id', 'amount_vnd'])")),
        (3, "it is materialized for the existing data", lambda c: c.projection_complete("lab5.payments", "p_rider")),
        (3, "the query uses it and reads only a few granules",
         lambda c: c.uses("SELECT paid_at, amount_vnd FROM lab5.payments WHERE rider_id = 777 ORDER BY paid_at", "p_rider") and
         c.marks("SELECT paid_at, amount_vnd FROM lab5.payments WHERE rider_id = 777 ORDER BY paid_at") <= 8),
    ]),
    9: dict(title="Find the column that suits a minmax index", checks=[
        (3, "idx_search of type minmax is the only index",
         lambda c: c.index("lab5.invoices", "idx_search", "minmax") and one_index(c, "lab5.invoices")),
        (5, "it prunes granules of the existing data",
         lambda c: c.reads_at_most("lab5.invoices", "trace_id = 8500000", 0.1)),
    ]),
    10: dict(title="Status counts with CollapsingMergeTree",
             drop=["DROP VIEW IF EXISTS ride.v_status_count", "DROP TABLE IF EXISTS ride.driver_status SYNC"], checks=[
        (2, "ride.driver_status is a CollapsingMergeTree(sign) ordered by driver_id",
         lambda c: "CollapsingMergeTree(sign)" in c.table("ride.driver_status")["engine_full"] and c.key("ride.driver_status") == ["driver_id"]),
        (4, "after collapsing it holds the current status of each driver",
         lambda c: c.same("SELECT driver_id, toString(status), sum(sign) FROM ride.driver_status GROUP BY driver_id, status HAVING sum(sign) != 0",
                          f"SELECT driver_id, st, 1 FROM {CURRENT}")),
        (3, "ride.v_status_count returns the right rows",
         lambda c: nets_signs(c, "ride.v_status_count") and
         c.same("SELECT * FROM ride.v_status_count", f"SELECT st, count() FROM {CURRENT} GROUP BY st")),
    ]),
    11: dict(title="Dictionary with date ranges",
             drop=["DROP VIEW IF EXISTS ride.v_city_income", "DROP DICTIONARY IF EXISTS ride.dict_tariffs"], checks=[
        (3, "ride.dict_tariffs finds the price for a city and a date, both ends included",
         lambda c: c.same("SELECT dictGet('ride.dict_tariffs', 'vnd_per_km', toUInt64(2), toDate(d)) FROM (SELECT arrayJoin(['2025-01-31', '2025-02-01', '2025-03-15', '2025-03-16']) AS d) ORDER BY d",
                          "SELECT t.vnd_per_km FROM (SELECT arrayJoin(['2025-01-31', '2025-02-01', '2025-03-15', '2025-03-16']) AS d) x CROSS JOIN lab5.tariffs t "
                          "WHERE t.city_id = 2 AND toDate(x.d) BETWEEN t.valid_from AND t.valid_to ORDER BY d", ordered=True)),
        (5, "ride.v_city_income returns the right rows",
         lambda c: c.same("SELECT * FROM ride.v_city_income",
                          "SELECT c.city_id, sum(c.km * if(t.valid_from <= c.trip_date AND c.trip_date <= t.valid_to, t.vnd_per_km, 0)), "
                          "uniqExact(c.trip_id) - countIf(t.valid_from <= c.trip_date AND c.trip_date <= t.valid_to) "
                          "FROM lab5.city_trips c INNER JOIN lab5.tariffs t ON t.city_id = c.city_id GROUP BY c.city_id")),
    ]),
    12: dict(title="Lightweight delete of broken records", checks=[
        (4, "broken records are gone, all others remain",
         lambda c: c.same("SELECT count(), sum(ride_id) FROM lab5.meter_readings",
                          "SELECT count(), sum(number + 1) FROM numbers(150000) WHERE NOT ((cityHash64(number,1)%10 != 0 AND cityHash64(number,2)%3600 < 300) "
                          "OR (cityHash64(number,3)%8 = 0 AND cityHash64(number,5)%6 != 0))")),
        (3, "a lightweight delete was used, not a heavy mutation",
         lambda c: c.same("SELECT countIf(command LIKE '%_row_exists%') > 0, countIf(command ILIKE '%DELETE WHERE%') "
                          "FROM system.mutations WHERE database='lab5' AND table='meter_readings'", "SELECT 1, 0")),
    ]),
}
