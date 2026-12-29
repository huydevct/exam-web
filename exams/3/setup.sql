-- @task 1
INSERT INTO FUNCTION file('players.csv', 'CSVWithNames') SELECT
    number + 1 AS player_id, concat('player;', toString(number + 1)) AS nickname,
    ['VN','TH','ID','PH','MY','SG'][cityHash64(number,1)%6+1] AS country,
    cityHash64(number,2)%100 + 1 AS level,
    toBool(cityHash64(number,3)%10 = 0) AS is_vip,
    formatDateTime(toDateTime('2024-01-01 00:00:00') + cityHash64(number,4)%31536000, '%Y-%m-%d %H:%i:%S') AS registered_at
FROM numbers(80000) SETTINGS engine_file_truncate_on_insert=1, format_csv_delimiter=';';

-- @task 2
INSERT INTO FUNCTION s3('http://s3:9000/exam/game/purchases.tsv.gz', 'examuser', 'exampass123', 'TSVWithNames') SELECT
    number + 1 AS purchase_id, cityHash64(number,1)%80000 + 1 AS player_id,
    cityHash64(number,2)%1000000 + 99 AS amount_cents, ['usd','VND','Thb'][cityHash64(number,3)%3+1] AS currency,
    1735689600 + cityHash64(number,4)%7776000 AS bought_at, if(cityHash64(number,5)%25 = 0, 'failed', 'ok') AS result
FROM numbers(60000) SETTINGS s3_truncate_on_insert=1;

-- @task 3
CREATE OR REPLACE TABLE lab3.game_events (ts DateTime, game_id UInt16, event_name LowCardinality(String), player_id UInt32, value UInt32) ENGINE = MergeTree ORDER BY tuple();
INSERT INTO lab3.game_events SELECT
    toDateTime('2025-01-01 00:00:00') + number*2, cityHash64(number,1)%5 + 1, ['login','match','levelup','shop'][cityHash64(number,2)%4+1],
    cityHash64(number,3)%20000 + 1, cityHash64(number,4)%1000
FROM numbers(3000000);

-- @task 4
CREATE OR REPLACE TABLE lab3.guild_chat (ts DateTime, player_id UInt32, message String) ENGINE = MergeTree ORDER BY ts;
INSERT INTO lab3.guild_chat SELECT toDateTime('2025-01-01 00:00:00') + number*10, cityHash64(number,1)%5000 + 1, concat('hello ', toString(number)) FROM numbers(200000);
CREATE OR REPLACE TABLE lab3.banned (player_id UInt32, banned_at DateTime) ENGINE = MergeTree ORDER BY player_id;
INSERT INTO lab3.banned SELECT number*50 + 7, toDateTime('2025-01-10 00:00:00') FROM numbers(100);

-- @task 5
CREATE OR REPLACE TABLE lab3.reports (created_at DateTime, player_id UInt32, message String) ENGINE = MergeTree ORDER BY created_at;
INSERT INTO lab3.reports SELECT
    toDateTime('2025-01-01 00:00:00') + cityHash64(number,1)%5184000, cityHash64(number,2)%2000 + 1,
    concat('this guy ', ['uses a CHEAT engine','is a hacker','was rude','is using a Bot','left early','Hacked my account','is great'][cityHash64(number,3)%7+1])
FROM numbers(50000);

-- @task 6
CREATE OR REPLACE TABLE lab3.revenue (paid_at DateTime, player_id UInt32, amount Decimal(10,2)) ENGINE = MergeTree ORDER BY paid_at;
INSERT INTO lab3.revenue SELECT toDateTime('2025-01-01 00:00:00') + cityHash64(number,1)%7776000, cityHash64(number,2)%3000 + 1, toDecimal64((cityHash64(number,3)%20000 + 50)/100, 2) FROM numbers(100000);

-- @task 7
INSERT INTO FUNCTION file('items.csv', 'CSVWithNames') SELECT number + 1 AS item_id, concat('Item ', toString(number + 1)) AS item_name, ['common','rare','epic','legendary'][cityHash64(number)%4+1] AS rarity
FROM numbers(300) SETTINGS engine_file_truncate_on_insert=1;
CREATE OR REPLACE TABLE lab3.item_sales (sold_at DateTime, item_id UInt64, price Decimal(10,2)) ENGINE = MergeTree ORDER BY sold_at;
INSERT INTO lab3.item_sales SELECT toDateTime('2025-01-01 00:00:00') + number*30, cityHash64(number,1)%330 + 1, toDecimal64((cityHash64(number,2)%5000 + 10)/100, 2) FROM numbers(80000);

-- @task 8
CREATE OR REPLACE TABLE lab3.matches (ended_at DateTime, game_id UInt16, player_id UInt32, score UInt32, duration_s UInt32) ENGINE = MergeTree ORDER BY ended_at;
INSERT INTO lab3.matches SELECT toDateTime('2025-01-01 00:00:00') + cityHash64(number,1)%864000, cityHash64(number,2)%5 + 1, cityHash64(number,3)%2000 + 1, cityHash64(number,4)%100000, cityHash64(number,5)%1800 + 30 FROM numbers(200000);
CREATE OR REPLACE TABLE lab3.matches_new AS lab3.matches ENGINE = MergeTree ORDER BY ended_at;
INSERT INTO lab3.matches_new SELECT toDateTime('2025-01-10 00:00:00') + cityHash64(number,6)%172800, cityHash64(number,7)%5 + 1, cityHash64(number,8)%2000 + 1, cityHash64(number,9)%120000, cityHash64(number,10)%1800 + 30 FROM numbers(20000);

-- @task 9
CREATE OR REPLACE TABLE lab3.transactions (ts DateTime, game_id UInt16, channel LowCardinality(String), amount Decimal(10,2)) ENGINE = MergeTree ORDER BY ts;
INSERT INTO lab3.transactions SELECT toDateTime('2025-01-01 00:00:00') + number*7, cityHash64(number,1)%20 + 1, ['ios','android','web'][cityHash64(number,2)%3+1], toDecimal64((cityHash64(number,3)%10000)/100, 2) FROM numbers(1000000);

-- @task 10
CREATE OR REPLACE TABLE lab3.sessions (session_id UInt64, player_id UInt32, started_at DateTime, server LowCardinality(String)) ENGINE = MergeTree ORDER BY session_id;
INSERT INTO lab3.sessions SELECT number + 1, cityHash64(number,1)%50000 + 1, toDateTime('2025-01-01 00:00:00') + number*5 + cityHash64(number,2)%600,
    concat('srv-', toString((cityHash64(intDiv(number,30000),3)%20)*2 + cityHash64(number,4)%2))
FROM numbers(1000000);

-- @task 11
CREATE OR REPLACE TABLE lab3.player_changes (player_id UInt32, nickname String, level UInt16, version UInt64, is_deleted UInt8) ENGINE = MergeTree ORDER BY tuple();
INSERT INTO lab3.player_changes SELECT
    number%10000 + 1, concat('nick', toString(cityHash64(number,1)%100000)), cityHash64(number,2)%100 + 1,
    (cityHash64(number,3)%1000000)*10 + intDiv(number,10000) AS version, cityHash64(number,4)%8 = 0
FROM numbers(50000);

-- @task 12
CREATE OR REPLACE TABLE lab3.scores_monday (player_id UInt32, score UInt32) ENGINE = MergeTree ORDER BY player_id;
INSERT INTO lab3.scores_monday SELECT number + 1, cityHash64(number,1)%100000 FROM numbers(20000);
CREATE OR REPLACE TABLE lab3.scores_tuesday (player_id UInt32, score UInt32) ENGINE = MergeTree ORDER BY player_id;
INSERT INTO lab3.scores_tuesday SELECT number + 1, if(number < 20000 AND number%4 != 0, cityHash64(number,1)%100000, cityHash64(number,1)%100000 + cityHash64(number,2)%5000 + 1) FROM numbers(21000);
