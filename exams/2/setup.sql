-- @task 1
INSERT INTO FUNCTION file('devices.parquet', 'Parquet') SELECT
    toInt64(number + 1) AS device_id,
    concat('sensor-', toString(number + 1)) AS name,
    ['thermostat','camera','meter','gateway','lock'][cityHash64(number,1)%5+1] AS model,
    toFloat64(cityHash64(number,2)%1000)/10 AS battery,
    toDate('2023-01-01') + cityHash64(number,3)%700 AS installed_on,
    if(cityHash64(number,4)%10 = 0, toDate('2025-01-01') + cityHash64(number,5)%60, NULL) AS retired_on
FROM numbers(3000) SETTINGS engine_file_truncate_on_insert=1;

-- @task 2
INSERT INTO FUNCTION file('temperatures.tsv', 'TSV') SELECT
    concat('DEV-', leftPad(toString(cityHash64(number,1)%3000 + 1), 5, '0')) AS device,
    formatDateTime(toDateTime('2025-01-01 00:00:00') + number*10, '%Y-%m-%dT%H:%i:%SZ') AS at,
    toFloat64(cityHash64(number,2)%1000)/10 AS temp_f,
    if(cityHash64(number,3)%20 = 0, NULL, toInt32(cityHash64(number,4)%100)) AS humidity
FROM numbers(80000) SETTINGS engine_file_truncate_on_insert=1;

-- @task 3
INSERT INTO FUNCTION s3('http://s3:9000/exam/iot/usage_2025_01.csv', 'examuser', 'exampass123', 'CSVWithNames') SELECT toDate('2025-01-01') + number%31 AS day, number%700 + 1 AS device_id, cityHash64(number,1)%5000 AS wh FROM numbers(21700) SETTINGS s3_truncate_on_insert=1;
INSERT INTO FUNCTION s3('http://s3:9000/exam/iot/usage_2025_02.csv', 'examuser', 'exampass123', 'CSVWithNames') SELECT toDate('2025-02-01') + number%28 AS day, number%700 + 1 AS device_id, cityHash64(number,2)%5000 AS wh FROM numbers(19600) SETTINGS s3_truncate_on_insert=1;
INSERT INTO FUNCTION s3('http://s3:9000/exam/iot/usage_2025_03.csv', 'examuser', 'exampass123', 'CSVWithNames') SELECT toDate('2025-03-01') + number%31 AS day, number%700 + 1 AS device_id, cityHash64(number,3)%5000 AS wh FROM numbers(21700) SETTINGS s3_truncate_on_insert=1;
INSERT INTO FUNCTION s3('http://s3:9000/exam/iot/usage_2024_12.csv', 'examuser', 'exampass123', 'CSVWithNames') SELECT toDate('2024-12-01') + number%31 AS day, number%700 + 1 AS device_id, cityHash64(number,4)%5000 AS wh FROM numbers(21700) SETTINGS s3_truncate_on_insert=1;

-- @task 4
CREATE OR REPLACE TABLE lab2.metrics (ts DateTime, site_id UInt16, metric LowCardinality(String), device_id UInt32, value Float64) ENGINE = MergeTree ORDER BY tuple();
INSERT INTO lab2.metrics SELECT
    toDateTime('2025-01-01 00:00:00') + intDiv(number*2592, 1000), cityHash64(number,1)%4 + 1,
    ['temp','humidity','power','voltage','rssi'][cityHash64(number,2)%5+1], cityHash64(number,3)%3000 + 1, toFloat64(cityHash64(number,4)%10000)/100
FROM numbers(3000000);

-- @task 5
CREATE OR REPLACE TABLE lab2.raw_alerts (received_at DateTime, payload String) ENGINE = MergeTree ORDER BY received_at;
INSERT INTO lab2.raw_alerts SELECT
    toDateTime('2025-01-01 00:00:00') + number*30,
    concat('{"device":', toString(cityHash64(number,1)%3000 + 1), ',"severity":"', ['low','Medium','HIGH','critical'][cityHash64(number,2)%4+1],
           '","info":{"code":"E', toString(cityHash64(number,3)%50 + 100), '"},"test":', if(cityHash64(number,4)%8 = 0, 'true', 'false'), '}')
FROM numbers(50000);

-- @task 6
CREATE OR REPLACE TABLE lab2.temps (ts DateTime, device_id UInt32, temp Float64) ENGINE = MergeTree ORDER BY (device_id, ts);
INSERT INTO lab2.temps SELECT toDateTime('2025-02-09 00:00:00') + intDiv(number,50)*60, number%50 + 1, toFloat64(cityHash64(number)%5000)/100 FROM numbers(216000);

-- @task 7
CREATE OR REPLACE TABLE lab2.pings (ts DateTime, device_id UInt32, latency_ms UInt32, ok UInt8) ENGINE = MergeTree ORDER BY ts;
INSERT INTO lab2.pings SELECT toDateTime('2025-02-01 00:00:00') + number*7, cityHash64(number,1)%200 + 1, cityHash64(number,2)%2000, cityHash64(number,3)%(20 + cityHash64(number,1)%200) > 3 FROM numbers(200000);

-- @task 8
CREATE OR REPLACE TABLE lab2.stream (ts DateTime, device_id UInt32, temp_c Float64, note String) ENGINE = MergeTree ORDER BY ts;
INSERT INTO lab2.stream SELECT toDateTime('2025-03-01 00:00:00') + number*5, cityHash64(number,1)%500 + 1, toFloat64(cityHash64(number,2)%1000)/10, concat(' Note ', toString(cityHash64(number,3)%10), ' ') FROM numbers(100000);
CREATE OR REPLACE TABLE lab2.stream_new AS lab2.stream ENGINE = MergeTree ORDER BY ts;
INSERT INTO lab2.stream_new SELECT toDateTime('2025-03-10 00:00:00') + number*5, cityHash64(number,4)%500 + 1, toFloat64(cityHash64(number,5)%1000)/10, concat(' Note ', toString(cityHash64(number,6)%10), ' ') FROM numbers(10000);

-- @task 9
CREATE OR REPLACE TABLE lab2.energy (ts DateTime, site_id UInt16, wh UInt32) ENGINE = MergeTree ORDER BY ts;
INSERT INTO lab2.energy SELECT toDateTime('2025-01-01 00:00:00') + cityHash64(number,1)%864000, cityHash64(number,2)%10 + 1, cityHash64(number,3)%900 FROM numbers(200000);
CREATE OR REPLACE TABLE lab2.energy_new AS lab2.energy ENGINE = MergeTree ORDER BY ts;
INSERT INTO lab2.energy_new SELECT toDateTime('2025-01-10 00:00:00') + cityHash64(number,4)%172800, cityHash64(number,5)%10 + 1, cityHash64(number,6)%900 FROM numbers(15000);

-- @task 10
CREATE OR REPLACE TABLE lab2.gateway_logs (ts DateTime, gateway_id UInt32, error_code UInt16, message String) ENGINE = MergeTree ORDER BY ts;
INSERT INTO lab2.gateway_logs SELECT
    toDateTime('2025-01-01 00:00:00') + number,
    cityHash64(number,1)%100, (cityHash64(intDiv(number,25000),2)%25)*20 + cityHash64(number,3)%3 * 200, concat('m', toString(cityHash64(number,4)%5000))
FROM numbers(1000000);

-- @task 11
CREATE OR REPLACE TABLE lab2.state_initial (device_id UInt32, status LowCardinality(String), battery UInt8) ENGINE = MergeTree ORDER BY device_id;
INSERT INTO lab2.state_initial SELECT number + 1, ['on','off','idle'][cityHash64(number,1)%3+1], cityHash64(number,2)%101 FROM numbers(5000);
CREATE OR REPLACE TABLE lab2.state_changes (device_id UInt32, status LowCardinality(String), battery UInt8) ENGINE = MergeTree ORDER BY device_id;
INSERT INTO lab2.state_changes SELECT number*4 + 1, ['on','off','idle','error'][cityHash64(number,3)%4+1], cityHash64(number,4)%101 FROM numbers(1250);

-- @task 12
CREATE OR REPLACE TABLE lab2.limits (site String, kind String, max_value Float64) ENGINE = MergeTree ORDER BY (site, kind);
INSERT INTO lab2.limits SELECT concat('S', toString(intDiv(number,4) + 1)), ['temp','humidity','power','voltage'][number%4+1], toFloat64(50 + cityHash64(number)%40) FROM numbers(40);
CREATE OR REPLACE TABLE lab2.samples (ts DateTime, site String, kind String, value Float64) ENGINE = MergeTree ORDER BY ts;
INSERT INTO lab2.samples SELECT toDateTime('2025-01-01 00:00:00') + number, concat('S', toString(cityHash64(number,1)%12 + 1)), ['temp','humidity','power','voltage'][cityHash64(number,2)%4+1], toFloat64(cityHash64(number,3)%1000)/10 FROM numbers(100000);
