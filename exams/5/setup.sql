-- @task 1
INSERT INTO FUNCTION file('ride_drivers.tsv', 'TSVWithNames') SELECT
    number + 1 AS driver_id,
    concat(['+84 ','84-','(84) ','+84.'][cityHash64(number,1)%4+1], toString(900 + cityHash64(number,2)%100), ['-',' ','.'][cityHash64(number,3)%3+1], toString(100000 + cityHash64(number,4)%900000)) AS phone,
    ['bike','Bike','BIKE ','car','Car',' suv','SUV'][cityHash64(number,5)%7+1] AS vehicle,
    multiIf(cityHash64(number,6)%15 = 0, 'n/a', cityHash64(number,6)%15 = 1, '', concat(toString(1 + cityHash64(number,7)%4), '.', leftPad(toString(cityHash64(number,8)%100), 2, '0'))) AS rating,
    replaceRegexpAll(reverse(replaceRegexpAll(reverse(toString(cityHash64(number,9)%300000)), '(\\d{3})', '\\1,')), '^,', '') AS total_km,
    formatDateTime(toDate('2019-01-01') + cityHash64(number,10)%2000, '%d.%m.%Y') AS joined
FROM numbers(40000) SETTINGS engine_file_truncate_on_insert=1;

-- @task 2
INSERT INTO FUNCTION s3('http://s3:9000/exam/ride/trips_hanoi_2025.csv', 'examuser', 'exampass123', 'CSVWithNames') SELECT number + 1 AS trip_id, toDateTime('2025-01-01 00:00:00') + cityHash64(number,1)%5000000 AS started_at, cityHash64(number,2)%25000 + 500 AS distance_m, cityHash64(number,3)%300 * 1000 + 12000 AS fare_vnd FROM numbers(20000) SETTINGS s3_truncate_on_insert=1;
INSERT INTO FUNCTION s3('http://s3:9000/exam/ride/trips_danang_2025.csv', 'examuser', 'exampass123', 'CSVWithNames') SELECT number + 100001 AS trip_id, toDateTime('2025-01-01 00:00:00') + cityHash64(number,4)%5000000 AS started_at, cityHash64(number,5)%25000 + 500 AS distance_m, cityHash64(number,6)%300 * 1000 + 12000 AS fare_vnd FROM numbers(12000) SETTINGS s3_truncate_on_insert=1;
INSERT INTO FUNCTION s3('http://s3:9000/exam/ride/trips_saigon_2025.csv', 'examuser', 'exampass123', 'CSVWithNames') SELECT number + 200001 AS trip_id, toDateTime('2025-01-01 00:00:00') + cityHash64(number,7)%5000000 AS started_at, cityHash64(number,8)%25000 + 500 AS distance_m, cityHash64(number,9)%300 * 1000 + 12000 AS fare_vnd FROM numbers(30000) SETTINGS s3_truncate_on_insert=1;
INSERT INTO FUNCTION s3('http://s3:9000/exam/ride/trips_sandbox_2025.csv', 'examuser', 'exampass123', 'CSVWithNames') SELECT number + 900001 AS trip_id, toDateTime('2025-01-01 00:00:00') + number AS started_at, 1 AS distance_m, 1 AS fare_vnd FROM numbers(5000) SETTINGS s3_truncate_on_insert=1;

-- @task 3
CREATE OR REPLACE TABLE lab5.trip_log (requested_at DateTime, zone_id UInt16, driver_id UInt32, distance_m UInt32, fare_vnd UInt32) ENGINE = MergeTree ORDER BY tuple();
INSERT INTO lab5.trip_log SELECT
    toDateTime('2025-01-01 00:00:00') + number*2, cityHash64(number,1)%40 + 1, cityHash64(number,2)%5000 + 1,
    cityHash64(number,3)%25000 + 500, cityHash64(number,4)%300 * 1000 + 12000
FROM numbers(3000000);

-- @task 4
CREATE OR REPLACE TABLE lab5.rides (ride_id UInt32, city LowCardinality(String), to_airport Bool, status LowCardinality(String), started_at DateTime, finished_at Nullable(DateTime)) ENGINE = MergeTree ORDER BY ride_id;
INSERT INTO lab5.rides SELECT
    number + 1, ['hanoi','danang','saigon','hue'][cityHash64(number,1)%4+1], cityHash64(number,2)%6 = 0,
    ['completed','completed','completed','completed','cancelled','in_progress'][cityHash64(number,3)%6+1] AS st,
    toDateTime('2025-02-01 00:00:00') + (cityHash64(number,4)%40000) * 60 + 40 + cityHash64(number,5)%20 AS s,
    if(st = 'in_progress', NULL, s + if(st = 'cancelled', 30 + cityHash64(number,6)%300, 240 + cityHash64(number,6)%3600 + if(cityHash64(number,2)%6 = 0, 1200, 0)))
FROM numbers(80000);

-- @task 5
CREATE OR REPLACE TABLE lab5.ride_requests (requested_at DateTime, rider_id UInt32, accepted Bool, wait_s UInt32) ENGINE = MergeTree ORDER BY requested_at;
INSERT INTO lab5.ride_requests SELECT
    toDateTime('2025-03-07 00:00:00') + cityHash64(number,1)%259200, cityHash64(number,2)%20000 + 1,
    cityHash64(number,3)%5 != 0 AS ok, if(ok, 20 + cityHash64(number,4)%600, 600 + cityHash64(number,4)%300)
FROM numbers(60000);

-- @task 6
CREATE OR REPLACE TABLE lab5.finished_rides (finished_at DateTime, city LowCardinality(String), distance_m UInt32, fare_vnd UInt32) ENGINE = MergeTree ORDER BY finished_at;
INSERT INTO lab5.finished_rides SELECT toDateTime('2025-03-01 00:00:00') + cityHash64(number,1)%345600, ['hanoi','danang','saigon'][cityHash64(number,2)%3+1], cityHash64(number,3)%25000 + 500, cityHash64(number,4)%500 * 1000 + 12000 FROM numbers(300000);
CREATE OR REPLACE TABLE lab5.finished_rides_new AS lab5.finished_rides ENGINE = MergeTree ORDER BY finished_at;
INSERT INTO lab5.finished_rides_new SELECT toDateTime('2025-03-04 00:00:00') + cityHash64(number,5)%172800, ['hanoi','danang','saigon','hue'][cityHash64(number,6)%4+1], cityHash64(number,7)%15000 + 500, cityHash64(number,8)%900 * 1000 + 12000 FROM numbers(30000);

-- @task 7
CREATE OR REPLACE TABLE lab5.ride_stream (ts DateTime, ride_id UInt32, status String, note String) ENGINE = MergeTree ORDER BY ts;
INSERT INTO lab5.ride_stream SELECT
    toDateTime('2025-03-01 00:00:00') + number*4, number + 1, ['requested','completed','Cancelled','cancelled'][cityHash64(number,1)%4+1] AS st,
    if(lower(st) = 'cancelled', concat(['Rider','Driver','System'][cityHash64(number,2)%3+1], ':', ['Changed my mind','No show','Too far away','Timeout'][cityHash64(number,3)%4+1]), '')
FROM numbers(90000);
CREATE OR REPLACE TABLE lab5.ride_stream_new AS lab5.ride_stream ENGINE = MergeTree ORDER BY ts;
INSERT INTO lab5.ride_stream_new SELECT
    toDateTime('2025-03-10 00:00:00') + number*4, number + 90001, ['requested','completed','Cancelled','CANCELLED'][cityHash64(number,4)%4+1] AS st,
    if(lower(st) = 'cancelled', concat(['Rider','Driver','System'][cityHash64(number,5)%3+1], ':', ['Changed my mind','No show','Too far away','Flat tyre'][cityHash64(number,6)%4+1]), '')
FROM numbers(10000);

-- @task 8
CREATE OR REPLACE TABLE lab5.payments (payment_id UInt64, paid_at DateTime, rider_id UInt32, amount_vnd UInt32, card_token String, receipt String) ENGINE = MergeTree ORDER BY payment_id;
INSERT INTO lab5.payments SELECT number + 1, toDateTime('2025-01-01 00:00:00') + number*5, cityHash64(number,1)%20000 + 1, cityHash64(number,2)%500 * 1000 + 12000, hex(cityHash64(number,3)), concat('receipt ', toString(cityHash64(number,4)))
FROM numbers(1000000);

-- @task 9
CREATE OR REPLACE TABLE lab5.invoices (ride_id UInt64, driver_id UInt32, coupon_id UInt32, trace_id UInt64, amount_vnd UInt32) ENGINE = MergeTree ORDER BY ride_id;
INSERT INTO lab5.invoices SELECT number + 1, cityHash64(number,1)%30000 + 1, cityHash64(number,2)%2000000, 7000000 + number*3 + cityHash64(number,3)%20000, cityHash64(number,4)%500 * 1000 + 12000
FROM numbers(1000000);

-- @task 10
CREATE OR REPLACE TABLE lab5.shift_start (driver_id UInt32, status LowCardinality(String)) ENGINE = MergeTree ORDER BY driver_id;
INSERT INTO lab5.shift_start SELECT number + 1, ['available','on_trip','break','training'][cityHash64(number,1)%4+1] FROM numbers(8000);
CREATE OR REPLACE TABLE lab5.shift_changes (driver_id UInt32, old_status LowCardinality(String), new_status LowCardinality(String)) ENGINE = MergeTree ORDER BY driver_id;
INSERT INTO lab5.shift_changes SELECT driver_id, status, if(cityHash64(driver_id,2)%5 = 0, '', arrayFilter(x -> x != status, ['available','on_trip','break','refuelling'])[cityHash64(driver_id,3)%3+1])
FROM lab5.shift_start WHERE status = 'training' OR driver_id%4 = 0;

-- @task 11
CREATE OR REPLACE TABLE lab5.tariffs (city_id UInt64, valid_from Date, valid_to Date, vnd_per_km UInt32) ENGINE = MergeTree ORDER BY (city_id, valid_from);
INSERT INTO lab5.tariffs SELECT intDiv(number,3) + 1 AS c, [toDate('2025-01-01'), toDate('2025-02-01'), toDate('2025-03-16')][number%3+1], [toDate('2025-01-31'), toDate('2025-03-15'), toDate('2025-04-30')][number%3+1], 9000 + cityHash64(number)%60 * 100
FROM numbers(18) WHERE NOT (c = 4 AND number%3 = 2);
CREATE OR REPLACE TABLE lab5.city_trips (trip_id UInt32, city_id UInt64, trip_date Date, km UInt16) ENGINE = MergeTree ORDER BY trip_id;
INSERT INTO lab5.city_trips SELECT number + 1, cityHash64(number,1)%6 + 1, toDate('2025-01-01') + cityHash64(number,2)%100, cityHash64(number,3)%40 + 1 FROM numbers(90000);

-- @task 12
CREATE OR REPLACE TABLE lab5.meter_readings (ride_id UInt32, started_at DateTime, finished_at Nullable(DateTime), distance_m UInt32, fare_vnd UInt32) ENGINE = MergeTree ORDER BY ride_id;
INSERT INTO lab5.meter_readings SELECT
    number + 1, toDateTime('2025-02-01 00:00:00') + number*20 AS s,
    if(cityHash64(number,1)%10 = 0, NULL, s + toInt32(cityHash64(number,2)%3600) - 300),
    if(cityHash64(number,3)%8 = 0, 0, cityHash64(number,4)%25000 + 1), if(cityHash64(number,5)%6 = 0, 0, cityHash64(number,6)%300 * 1000 + 12000)
FROM numbers(150000);
