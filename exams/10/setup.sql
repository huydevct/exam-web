-- @task 1
INSERT INTO FUNCTION file('obs_gateway.tsv', 'TSV') SELECT if(number%200 = 0,
    concat('# log rotated, part ', toString(intDiv(number,200))),
    concat(formatDateTime(toDateTime('2025-03-01 00:00:00') + intDiv(number,2), '%Y-%m-%dT%H:%i:%S', 'UTC'), '.', leftPad(toString(cityHash64(number,1)%1000), 3, '0'), 'Z [',
        ['INFO','INFO','INFO','WARN','ERROR'][cityHash64(number,2)%5+1], '] ', ['checkout','search','auth','cart','media'][cityHash64(number,3)%5+1], ' ',
        ['GET','POST','DELETE'][cityHash64(number,4)%3+1], ' /api/v', toString(cityHash64(number,5)%2+1), ['/orders/','/items/','/users/'][cityHash64(number,6)%3+1], toString(cityHash64(number,7)%500),
        if(cityHash64(number,8)%3 = 0, concat('?page=', toString(cityHash64(number,9)%20)), ''),
        ' status=', toString([200,201,204,404,500,503][cityHash64(number,10)%6+1]),
        ' took=', if(cityHash64(number,11)%4 = 0, concat(toString(cityHash64(number,12)%9 + 1), '.', leftPad(toString(cityHash64(number,13)%100), 2, '0'), 's'), concat(toString(cityHash64(number,14)%999 + 1), 'ms')))) AS line
FROM numbers(80000) SETTINGS engine_file_truncate_on_insert=1;

-- @task 2
INSERT INTO FUNCTION s3('http://s3:9000/exam/obs/spans/spans_eu.parquet', 'examuser', 'exampass123', 'Parquet') SELECT
    number*4 + 1 AS span_id, ['checkout','search','auth','cart','media'][cityHash64(number,1)%5+1] AS service,
    toInt64(1740787200000000 + cityHash64(number,2)%86400000000) AS start_us, (cityHash64(number,3)%900000000) + 1000 AS duration_ns, toInt32([200,200,200,404,500][cityHash64(number,4)%5+1]) AS status
FROM numbers(30000) SETTINGS s3_truncate_on_insert=1;
INSERT INTO FUNCTION s3('http://s3:9000/exam/obs/spans/spans_us.parquet', 'examuser', 'exampass123', 'Parquet') SELECT
    number*4 + 2 AS span_id, ['checkout','search','auth','cart','media'][cityHash64(number,5)%5+1] AS service,
    toInt64(1740787200000000 + cityHash64(number,6)%86400000000) AS start_us, (cityHash64(number,7)%900000000) + 1000 AS duration_ns, toInt32([200,200,200,404,500][cityHash64(number,8)%5+1]) AS status
FROM numbers(25000) SETTINGS s3_truncate_on_insert=1;
INSERT INTO FUNCTION s3('http://s3:9000/exam/obs/spans/spans_ap.parquet', 'examuser', 'exampass123', 'Parquet') SELECT
    number*4 + 3 AS span_id, ['checkout','search','auth','cart','media'][cityHash64(number,9)%5+1] AS service,
    toInt64(1740787200000000 + cityHash64(number,10)%86400000000) AS start_us, (cityHash64(number,11)%900000000) + 1000 AS duration_ns, toInt32([200,200,200,404,500][cityHash64(number,12)%5+1]) AS status
FROM numbers(20000) SETTINGS s3_truncate_on_insert=1;
INSERT INTO FUNCTION s3('http://s3:9000/exam/obs/spans/spans_canary.parquet', 'examuser', 'exampass123', 'Parquet') SELECT
    number*4 + 4 AS span_id, 'canary' AS service, toInt64(1740787200000000 + cityHash64(number,13)%86400000000) AS start_us, (cityHash64(number,14)%900000000) + 1000 AS duration_ns, toInt32(200) AS status
FROM numbers(5000) SETTINGS s3_truncate_on_insert=1;

-- @task 3
CREATE OR REPLACE TABLE lab10.logs (ts DateTime, service LowCardinality(String), level LowCardinality(String), trace_id UInt64, duration_ms UInt32) ENGINE = MergeTree ORDER BY tuple();
INSERT INTO lab10.logs SELECT
    toDateTime('2025-03-01 00:00:00') + intDiv(number*2592000, 2000000), ['checkout','search','auth','cart','media','billing','email','gateway'][cityHash64(number,1)%8+1],
    ['debug','info','warn','error'][cityHash64(number,2)%4+1], cityHash64(intDiv(number,5),3), cityHash64(number,4)%5000
FROM numbers(2000000);

-- @task 4
CREATE OR REPLACE TABLE lab10.http_requests (ts DateTime, service LowCardinality(String), status UInt16) ENGINE = MergeTree ORDER BY ts;
INSERT INTO lab10.http_requests SELECT ts, service,
    if(cityHash64(number,3)%1000 < if(cityHash64(intDiv(toUnixTimestamp(ts),300), service)%20 = 0, 250, 40), [500,502,503][cityHash64(number,4)%3+1], [200,200,302,404,499][cityHash64(number,5)%5+1])
FROM (SELECT number, toDateTime('2025-03-10 00:00:00') + cityHash64(number,1)%86400 AS ts,
      if(cityHash64(number,2)%100 < 3, 'batch', ['checkout','search','auth','cart','media'][cityHash64(number,2)%5+1]) AS service FROM numbers(400000));
-- both limits hit exactly: 50 requests with 20% errors (kept), then 100 requests with 10% errors (left out)
INSERT INTO lab10.http_requests SELECT toDateTime('2025-03-11 00:00:00') + number, 'gateway', if(number < 10, 500, 200) FROM numbers(50);
INSERT INTO lab10.http_requests SELECT toDateTime('2025-03-11 00:05:00') + number, 'gateway', if(number < 10, 500, 200) FROM numbers(100);

-- @task 5
CREATE OR REPLACE TABLE lab10.latency (ts DateTime, service LowCardinality(String), latency_ms UInt32) ENGINE = MergeTree ORDER BY ts;
INSERT INTO lab10.latency SELECT toDateTime('2025-03-10 00:00:00') + cityHash64(number,1)%86400, ['checkout','search','auth','cart'][cityHash64(number,2)%4+1],
    (cityHash64(number,3)%400 + 5) * (1 + (cityHash64(number,4)%10 = 0)*8) FROM numbers(150000);
CREATE OR REPLACE TABLE lab10.latency_new AS lab10.latency ENGINE = MergeTree ORDER BY ts;
INSERT INTO lab10.latency_new SELECT toDateTime('2025-03-10 22:00:00') + cityHash64(number,5)%14400, ['checkout','search','auth','cart'][cityHash64(number,6)%4+1],
    (cityHash64(number,7)%700 + 5) * (1 + (cityHash64(number,8)%10 = 0)*8) FROM numbers(20000);

-- @task 6
CREATE OR REPLACE TABLE lab10.agent_logs (log_id UInt64, ingested_at DateTime, host LowCardinality(String), status UInt16, message String) ENGINE = MergeTree ORDER BY log_id;
INSERT INTO lab10.agent_logs SELECT number + 1, toDateTime('2025-03-01 00:00:00') + number*2 + cityHash64(number,1)%900,
    concat('node-', leftPad(toString((cityHash64(intDiv(number,40000),2)%30) + (cityHash64(number,3)%2)*30), 2, '0')), 200 + cityHash64(number,4)%40, concat('line ', toString(cityHash64(number,5)%100000))
FROM numbers(1200000);

-- @task 7
CREATE OR REPLACE TABLE lab10.teams (team_id UInt32, team_name String, on_call String) ENGINE = MergeTree ORDER BY team_id;
INSERT INTO lab10.teams SELECT number + 1, ['payments','platform','search','mobile','data','network','identity','storage'][number+1], concat('engineer', toString(cityHash64(number)%100), '@example.com') FROM numbers(8);
CREATE OR REPLACE TABLE lab10.host_cdc (lsn UInt64, op LowCardinality(String), host_id UInt32, hostname String, team_id UInt32, cores UInt16) ENGINE = MergeTree ORDER BY tuple();
INSERT INTO lab10.host_cdc SELECT
    (cityHash64(id, v, 1)%100000)*10 + v AS lsn, if(del, 'd', if(v = 0, 'c', 'u')) AS op, id, if(del, '', concat('host-', toString(id), '-r', toString(v))), if(del, 0, cityHash64(id, v, 2)%10 + 1), if(del, 0, [2,4,8,16,32][cityHash64(id, v, 3)%5+1])
FROM (SELECT number%6000 + 1 AS id, intDiv(number,6000) AS v, cityHash64(number,4)%7 = 0 AND number >= 6000 AS del FROM numbers(30000))
ORDER BY cityHash64(id, v, 5);
INSERT INTO lab10.host_cdc SELECT * FROM lab10.host_cdc WHERE cityHash64(lsn, host_id)%10 = 0;

-- @task 8
CREATE OR REPLACE TABLE lab10.incidents_opened (incident_id UInt32, service LowCardinality(String), opened_at DateTime) ENGINE = MergeTree ORDER BY incident_id;
INSERT INTO lab10.incidents_opened SELECT number + 1, ['checkout','search','auth','cart','media'][cityHash64(number,1)%5+1], toDateTime('2025-03-01 00:00:00') + cityHash64(number,2)%2000000 FROM numbers(4000);
CREATE OR REPLACE TABLE lab10.incidents_closed (incident_id UInt32, closed_at DateTime) ENGINE = MergeTree ORDER BY tuple();
INSERT INTO lab10.incidents_closed SELECT incident_id, arrayJoin(if(cityHash64(incident_id,6)%8 = 0, [at, at + 30 + cityHash64(incident_id,5)%600], [at])) AS closed_at
FROM (SELECT incident_id, opened_at + 60 + cityHash64(incident_id,3)%100000 AS at FROM lab10.incidents_opened WHERE cityHash64(incident_id,4)%4 != 0)
ORDER BY cityHash64(incident_id, closed_at);

-- @task 9
CREATE OR REPLACE TABLE lab10.tenant_logs (ts DateTime('UTC'), tenant LowCardinality(String), message String) ENGINE = MergeTree ORDER BY (tenant, ts);
INSERT INTO lab10.tenant_logs SELECT toDateTime('2025-03-04 00:00:00', 'UTC') + number, ['acme','acme-dev','globex','initech'][cityHash64(number,1)%4+1], concat('event ', toString(number)) FROM numbers(259200);
INSERT INTO lab10.tenant_logs SELECT toDateTime('2025-03-04 23:00:00', 'UTC') + number*43200, 'acme', concat('edge ', toString(number)) FROM numbers(2);

-- @task 10
CREATE OR REPLACE TABLE lab10.counters (ts DateTime, host LowCardinality(String), requests_total UInt64) ENGINE = MergeTree ORDER BY tuple();
INSERT INTO lab10.counters SELECT toDateTime('2025-03-10 00:00:00') + s*300 + h, concat('web-', toString(h + 1)), 5000 + (s % (90 + h*37)) * (60 + h*9) + cityHash64(s, h)%50
FROM (SELECT number%6 AS h, intDiv(number,6) AS s FROM numbers(3456)) WHERE cityHash64(intDiv(s,12), h, 7)%9 != 0
ORDER BY cityHash64(s, h, 8);

-- @task 11
CREATE OR REPLACE TABLE lab10.error_logs (ts DateTime, service LowCardinality(String), message String) ENGINE = MergeTree ORDER BY ts;
INSERT INTO lab10.error_logs SELECT toDateTime('2025-03-01 00:00:00') + cityHash64(number,1)%864000, if(p < 3, ['checkout','cart'][cityHash64(number,2)%2+1], ['checkout','search','auth','cart','media'][cityHash64(number,2)%5+1]),
    [concat('Timeout after ', a, ' ms calling 10.0.', toString(cityHash64(number,4)%256), '.', toString(cityHash64(number,5)%256)), concat('Payment ', a, ' declined'), concat('Order ', a, ' has ', b, ' missing items'),
     concat('User ', a, ' not found'), concat('Disk sda', toString(cityHash64(number,6)%4), ' is ', b, '% full'), concat('Retry ', b, ' of 5 failed'), 'Connection reset by peer', concat('Slow query: ', a, ' ms')][p+1]
FROM (SELECT number, toUInt8(least(cityHash64(number,3)%8, cityHash64(number,7)%8)) AS p, toString(cityHash64(number,8)%100000) AS a, toString(cityHash64(number,9)%100) AS b FROM numbers(100000));

-- @task 12
CREATE OR REPLACE TABLE lab10.slo (service String, max_ms UInt32) ENGINE = MergeTree ORDER BY service;
INSERT INTO lab10.slo VALUES ('checkout', 800), ('search', 300), ('auth', 150), ('cart', 500);
CREATE OR REPLACE TABLE lab10.span_stream (ts DateTime, service String, tags String, duration_ms UInt32) ENGINE = MergeTree ORDER BY ts;
INSERT INTO lab10.span_stream SELECT toDateTime('2025-03-10 00:00:00') + number, ['checkout','search','auth','cart','media'][cityHash64(number,1)%5+1],
    arrayStringConcat(arraySort(x -> cityHash64(x, number), arrayFilter(x -> x != '', [concat('env=', ['prod','prod','prod-test','staging'][cityHash64(number,2)%4+1]), concat('region=', ['eu','us','ap'][cityHash64(number,3)%3+1]),
        if(cityHash64(number,4)%10 = 0, '', concat('endpoint=/', ['pay','find','login','items'][cityHash64(number,5)%4+1], '/', toString(cityHash64(number,6)%50)))])), ';'),
    cityHash64(number,7)%1000 + 1
FROM numbers(80000);
CREATE OR REPLACE TABLE lab10.span_stream_new AS lab10.span_stream ENGINE = MergeTree ORDER BY ts;
INSERT INTO lab10.span_stream_new SELECT ts + 86400, service, tags, duration_ms + 100 FROM lab10.span_stream WHERE cityHash64(ts, 9)%8 = 0;
