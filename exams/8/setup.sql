-- @task 1
INSERT INTO FUNCTION file('ship_scans.tsv', 'TSVWithNames') SELECT
    5000000000 + number AS scan_id, cityHash64(number,1)%900 + 1 AS depot_id,
    ['arrived','sorted','loaded','departed'][cityHash64(number,2)%4+1] AS event,
    toInt32(cityHash64(number,3)%96) - 35 AS temp_c,
    if(cityHash64(number,4)%12 = 0, concat('box dented, side ', toString(cityHash64(number,5)%6 + 1)), NULL) AS damage_note,
    toDateTime64('2025-03-01 00:00:00', 3) + toIntervalMillisecond(number*1371 + cityHash64(number,6)%1000) AS scanned_at
FROM numbers(80000) SETTINGS engine_file_truncate_on_insert=1;

-- @task 2
INSERT INTO FUNCTION file('ship_parcels.csv', 'CSVWithNames') SELECT
    number + 1 AS parcel_id,
    multiIf(cityHash64(number,1)%4 = 0, concat(toString(intDiv(w,1000)), '.', toString(intDiv(w%1000,100)), ' kg'),
            w >= 1000, concat(toString(intDiv(w,1000)), ',', leftPad(toString(w%1000), 3, '0'), ' g'),
            concat(toString(w), ' g')) AS weight,
    concat('$', if(v >= 100000, concat(toString(intDiv(v,100000)), ',', leftPad(toString(intDiv(v,100)%1000), 3, '0')), toString(intDiv(v,100))),
           '.', leftPad(toString(v%100), 2, '0')) AS declared_value,
    concat(toString(cityHash64(number,4)%60 + 10), 'x', toString(cityHash64(number,5)%50 + 5), 'x', toString(cityHash64(number,6)%40 + 2), ' cm') AS size
FROM (SELECT number, if(cityHash64(number,1)%4 = 0, (cityHash64(number,2)%300 + 1)*100, cityHash64(number,2)%30000 + 40) AS w, cityHash64(number,3)%500000 + 100 AS v FROM numbers(50000))
SETTINGS engine_file_truncate_on_insert=1;

-- @task 3
INSERT INTO FUNCTION s3('http://s3:9000/exam/ship/rates.csv', 'examuser', 'exampass123', 'TSVRaw', 'line String') SELECT
    concat(leftPad(toString(number*7 + 100), 5, '0'), ',"District ', toString(cityHash64(number,1)%24 + 1), ', ', ['Ha Noi','Da Nang','Hue','Can Tho'][cityHash64(number,2)%4+1], '",',
           ['A','B','C'][cityHash64(number,3)%3+1], ',', toString(cityHash64(number,4)%90 + 10), '.', leftPad(toString(cityHash64(number,5)%100), 2, '0'),
           ',', toString(toDate('2025-01-01') + cityHash64(number,6)%180)) AS line
FROM numbers(12000) SETTINGS s3_truncate_on_insert=1;

-- @task 4
CREATE OR REPLACE TABLE lab8.shipments (created_at DateTime, carrier_id UInt16, depot_id UInt16, weight_g UInt32, fee UInt32) ENGINE = MergeTree ORDER BY tuple();
INSERT INTO lab8.shipments SELECT
    toDateTime('2025-01-01 00:00:00') + intDiv(number*2592, 1000), cityHash64(number,1)%10 + 1, cityHash64(number,2)%300 + 1,
    cityHash64(number,3)%30000 + 1, cityHash64(number,4)%5000
FROM numbers(3000000);

-- @task 5
CREATE OR REPLACE TABLE lab8.scan_log (scanned_at DateTime64(3), parcel_id UInt32, depot_id UInt16, status LowCardinality(String)) ENGINE = MergeTree ORDER BY (depot_id, scanned_at);
INSERT INTO lab8.scan_log SELECT
    toDateTime64('2025-03-01 00:00:00', 3) + toIntervalMillisecond(p*61007 + k*if(p%3 = 0, 210, 13300123)),
    p, cityHash64(number,1)%200 + 1, ['arrived','sorted','loaded','delivered'][cityHash64(number,2)%4+1]
FROM (SELECT number, number%20000 + 1 AS p, intDiv(number,20000) AS k FROM numbers(120000)) WHERE cityHash64(number,3)%7 != 0 OR k = 0;

-- @task 6
CREATE OR REPLACE TABLE lab8.deliveries (parcel_id UInt32, route LowCardinality(String), picked_up_at DateTime, delivered_at Nullable(DateTime)) ENGINE = MergeTree ORDER BY parcel_id;
INSERT INTO lab8.deliveries SELECT
    number + 1, concat(['HAN','SGN','DAD','HPH'][cityHash64(number,1)%4+1], '-', ['VCA','HUI','CXR'][cityHash64(number,2)%3+1]),
    toDateTime('2025-01-01 00:00:00') + cityHash64(number,3)%23328000 AS p,
    if(cityHash64(number,4)%15 = 0, NULL, p + 3600 + cityHash64(number,5)%200000 + if(cityHash64(number,6)%20 = 0, cityHash64(number,7)%600000, 0))
FROM numbers(120000);

-- @task 7
CREATE OR REPLACE TABLE lab8.movements (moved_at DateTime, depot_id UInt16, direction LowCardinality(String), parcels UInt16) ENGINE = MergeTree ORDER BY moved_at;
INSERT INTO lab8.movements SELECT toDateTime('2025-03-01 00:00:00') + cityHash64(number,1)%1728000, cityHash64(number,2)%30 + 1, if(cityHash64(number,3)%100 < 53, 'in', 'out'), cityHash64(number,4)%50 + 1 FROM numbers(200000);
CREATE OR REPLACE TABLE lab8.movements_new AS lab8.movements ENGINE = MergeTree ORDER BY moved_at;
INSERT INTO lab8.movements_new SELECT toDateTime('2025-03-19 00:00:00') + cityHash64(number,5)%259200, cityHash64(number,6)%32 + 1, if(cityHash64(number,7)%100 < 53, 'in', 'out'), cityHash64(number,8)%50 + 1 FROM numbers(18000);

-- @task 8
CREATE OR REPLACE TABLE lab8.depots (code String, city String, region String) ENGINE = MergeTree ORDER BY code;
INSERT INTO lab8.depots SELECT concat(['HAN','SGN','DAD','HUI'][number%4+1], '-', leftPad(toString(intDiv(number,4) + 1), 2, '0')), ['Ha Noi','Ho Chi Minh City','Da Nang','Hue'][number%4+1], ['north','south','central','central'][number%4+1] FROM numbers(80);
CREATE OR REPLACE TABLE lab8.arrivals (arrived_at DateTime, parcel_id UInt32, depot_code String) ENGINE = MergeTree ORDER BY arrived_at;
INSERT INTO lab8.arrivals SELECT toDateTime('2025-03-01 00:00:00') + number*6, cityHash64(number,1)%90000 + 1, concat(['HAN','SGN','DAD','HUI'][cityHash64(number,2)%4+1], '-', leftPad(toString(cityHash64(number,3)%22 + 1), 2, '0')) FROM numbers(100000);
CREATE OR REPLACE TABLE lab8.arrivals_new AS lab8.arrivals ENGINE = MergeTree ORDER BY arrived_at;
INSERT INTO lab8.arrivals_new SELECT toDateTime('2025-03-09 00:00:00') + number*6, cityHash64(number,4)%90000 + 1, concat(['HAN','SGN','DAD','HUI'][cityHash64(number,5)%4+1], '-', leftPad(toString(cityHash64(number,6)%22 + 1), 2, '0')) FROM numbers(9000);

-- @task 9
CREATE OR REPLACE TABLE lab8.manifest_dump (parcel_id UInt32, status LowCardinality(String), depot_id UInt16, exported_at DateTime64(3)) ENGINE = MergeTree ORDER BY parcel_id;
INSERT INTO lab8.manifest_dump SELECT number + 1, ['new','stored','loaded'][cityHash64(number,1)%3+1], cityHash64(number,2)%200 + 1, toDateTime64('2025-03-10 00:00:00.000', 3) FROM numbers(20000);
CREATE OR REPLACE TABLE lab8.manifest_changes (changed_at DateTime64(3), op LowCardinality(String), parcel_id UInt32, status LowCardinality(String), depot_id UInt16) ENGINE = MergeTree ORDER BY tuple();
INSERT INTO lab8.manifest_changes SELECT
    toDateTime64('2025-03-09 12:00:00.001', 3) + toIntervalMillisecond(((number*7919)%30000)*4000), op, p,
    if(op = 'D', '', ['stored','loaded','sent','held'][cityHash64(number,3)%4+1]), if(op = 'D', 0, cityHash64(number,4)%200 + 1)
FROM (SELECT number, cityHash64(number,1)%21000 + 1 AS p, multiIf(p > 20000, 'I', cityHash64(number,2)%5 = 0, 'D', 'U') AS op FROM numbers(30000));

-- @task 10
CREATE OR REPLACE TABLE lab8.labels (order_id UInt32, box_no UInt8, printed_at DateTime, label String) ENGINE = MergeTree ORDER BY printed_at;
INSERT INTO lab8.labels SELECT intDiv(number,4) + 1, number%4 + 1, toDateTime('2025-03-01 00:00:00') + number*5, concat('LBL-', toString(number)) FROM numbers(200000);
CREATE OR REPLACE TABLE lab8.cancelled_boxes (order_id UInt32, box_no UInt8, cancelled_at DateTime) ENGINE = MergeTree ORDER BY (order_id, box_no);
INSERT INTO lab8.cancelled_boxes SELECT number*17 + 3, cityHash64(number)%4 + 1, toDateTime('2025-03-20 00:00:00') + number FROM numbers(2500);

-- @task 11
CREATE OR REPLACE TABLE lab8.tracking (scanned_at DateTime64(3), depot_id UInt16, tracking_code String, status LowCardinality(String), raw_label String) ENGINE = MergeTree ORDER BY (depot_id, scanned_at);
INSERT INTO lab8.tracking SELECT toDateTime64('2025-01-01 00:00:00', 3) + toIntervalMillisecond(number*5003), cityHash64(number,1)%200 + 1, concat('VN', leftPad(toString(cityHash64(number,2)%150000), 8, '0')),
    ['arrived','sorted','loaded','delivered'][cityHash64(number,3)%4+1], concat('^XA^FO50,50^FD', toString(cityHash64(number,4)), '^FS^XZ')
FROM numbers(1000000);

-- @task 12
CREATE OR REPLACE TABLE lab8.pallets (seen_at DateTime, port LowCardinality(String), batch_code String, weight_kg UInt32) ENGINE = MergeTree ORDER BY seen_at;
INSERT INTO lab8.pallets SELECT toDateTime('2025-01-01 00:00:00') + number*8, ['Hai Phong','Cat Lai','Da Nang'][cityHash64(number,1)%3+1],
    concat('B', leftPad(toString(intDiv(number,2) + cityHash64(number,2)%3000), 8, '0')), cityHash64(number,3)%28000 + 2000
FROM numbers(1000000);
