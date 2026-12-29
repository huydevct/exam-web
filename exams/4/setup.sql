-- @task 1
INSERT INTO FUNCTION file('music_artists.csv', 'CSV') SELECT
    number + 1 AS artist_id,
    concat(['The ','Young ','Los ','DJ '][cityHash64(number,1)%4+1], ['Foxes','Rivers','Kites','Lamps'][cityHash64(number,2)%4+1], ', No. ', toString(number + 1)) AS name,
    ['VN','US','GB','KR','JP','BR','SE'][cityHash64(number,3)%7+1] AS country,
    1950 + cityHash64(number,4)%75 AS debut_year,
    toInt32(cityHash64(number,5)%201) - 100 AS chart_move,
    cityHash64(number,6)%300000000 AS followers
FROM numbers(50000) SETTINGS engine_file_truncate_on_insert=1;

-- @task 2
INSERT INTO FUNCTION file('music_tracks.tsv', 'TSVWithNames') SELECT
    number + 1 AS track_id,
    concat('Song ', toString(number + 1)) AS title,
    concat(toString(1 + cityHash64(number,1)%9), ':', leftPad(toString(cityHash64(number,2)%60), 2, '0')) AS duration,
    arrayStringConcat(arrayFilter((t, i) -> cityHash64(number, 3, i)%4 = 0, ['Rock','live','Pop','90s','Acoustic','remix','Jazz'], range(7)), '|') AS tags
FROM numbers(40000) SETTINGS engine_file_truncate_on_insert=1;

-- @task 3
CREATE OR REPLACE TABLE lab4.stream_log (played_on Date, label_id UInt16, country LowCardinality(String), user_id UInt32, ms_played UInt32) ENGINE = MergeTree ORDER BY tuple();
INSERT INTO lab4.stream_log SELECT
    toDate('2025-01-01') + intDiv(number, 33334), cityHash64(number,1)%20 + 1, ['VN','US','GB','KR','JP'][cityHash64(number,2)%5+1],
    cityHash64(number,3)%100000 + 1, cityHash64(number,4)%300000
FROM numbers(3000000);

-- @task 4
INSERT INTO FUNCTION s3('http://s3:9000/exam/music/royalties.csv', 'examuser', 'exampass123', 'CSVWithNames') SELECT
    number + 1 AS payout_id, cityHash64(number,1)%2000 + 1 AS artist_id,
    [202411, 202412, 202501, 202502, 202503][cityHash64(number,2)%5+1] AS period,
    concat(toString(cityHash64(number,3)%5000), '.', leftPad(toString(cityHash64(number,4)%100), 2, '0'), ' ', ['EUR','USD','VND'][cityHash64(number,5)%3+1]) AS amount
FROM numbers(60000) SETTINGS s3_truncate_on_insert=1;

-- @task 5
CREATE OR REPLACE TABLE lab4.track_events (played_at DateTime, user_id UInt32, plan LowCardinality(String), ms_played UInt32) ENGINE = MergeTree ORDER BY played_at;
INSERT INTO lab4.track_events SELECT
    toDateTime('2024-11-15 00:00:00') + cityHash64(number,1)%15552000, cityHash64(number,2)%5000 + 1,
    ['free','premium','family'][cityHash64(number,3)%3+1], if(cityHash64(number,4)%7 = 0, 30000, cityHash64(number,5)%(60000 + cityHash64(number,3)%3 * 60000))
FROM numbers(200000);

-- @task 6
CREATE OR REPLACE TABLE lab4.daily_plays (day Date, genre LowCardinality(String), track_id UInt32, plays UInt32) ENGINE = MergeTree ORDER BY (day, track_id);
INSERT INTO lab4.daily_plays SELECT
    toDate('2025-01-01') + intDiv(number, 600), ['pop','rock','jazz','folk','techno','ballad'][cityHash64(number%600,1)%6+1], number%600 + 1,
    if(number%600 < 24, 50, cityHash64(number%600,2)%40) + (number%600 < 12)
FROM numbers(36000);

-- @task 7
CREATE OR REPLACE TABLE lab4.artist_info (artist_id UInt64, artist_name String, label String, country String) ENGINE = MergeTree ORDER BY artist_id;
INSERT INTO lab4.artist_info SELECT number + 1, concat('Artist ', toString(number + 1)), ['Sunrise','Moonlight','Bigwave',''][cityHash64(number,1)%4+1], ['VN','US','KR'][cityHash64(number,2)%3+1] FROM numbers(2000);
CREATE OR REPLACE TABLE lab4.artist_streams (played_at DateTime, artist_id UInt64, ms_played UInt32) ENGINE = MergeTree ORDER BY played_at;
INSERT INTO lab4.artist_streams SELECT toDateTime('2025-01-01 00:00:00') + number*20, cityHash64(number,1)%2200 + 1, cityHash64(number,2)%300000 FROM numbers(150000);

-- @task 8
CREATE OR REPLACE TABLE lab4.listens (played_at DateTime, country LowCardinality(String), user_id UInt32, ms_played UInt32) ENGINE = MergeTree ORDER BY played_at;
INSERT INTO lab4.listens SELECT toDateTime('2025-01-01 00:00:00') + cityHash64(number,1)%6480000, ['VN','US','GB','KR'][cityHash64(number,2)%4+1], cityHash64(number,3)%6000 + 1, cityHash64(number,4)%300000 FROM numbers(200000);
CREATE OR REPLACE TABLE lab4.listens_new AS lab4.listens ENGINE = MergeTree ORDER BY played_at;
INSERT INTO lab4.listens_new SELECT toDateTime('2025-03-10 00:00:00') + cityHash64(number,5)%2592000, ['VN','US','GB','KR'][cityHash64(number,6)%4+1], cityHash64(number,7)%8000 + 1, cityHash64(number,8)%300000 FROM numbers(25000);

-- @task 9
CREATE OR REPLACE TABLE lab4.page_visits (ts DateTime, visitor_id UInt32, referrer String, page String) ENGINE = MergeTree ORDER BY ts;
INSERT INTO lab4.page_visits SELECT
    toDateTime('2025-01-01 00:00:00') + number, cityHash64(number,1)%80000,
    concat('https://', ['blog','news','forum','radio'][cityHash64(intDiv(number,25000),2)%4+1], toString(cityHash64(intDiv(number,25000),3)%8 + 1), '.example/post/', toString(cityHash64(number,4)%1000000)),
    concat('/artist/', toString(cityHash64(number,5)%2000))
FROM numbers(1000000);

-- @task 10
CREATE OR REPLACE TABLE lab4.playlist_items (user_id UInt32, playlist_no UInt8, track_id UInt32, added_at DateTime) ENGINE = MergeTree ORDER BY (user_id, playlist_no);
INSERT INTO lab4.playlist_items SELECT cityHash64(number,1)%2000 + 1, cityHash64(number,2)%8 + 1, cityHash64(number,3)%40000 + 1, toDateTime('2024-01-01 00:00:00') + number*100 FROM numbers(300000);
CREATE OR REPLACE TABLE lab4.removed_playlists (user_id UInt32, playlist_no UInt8, removed_at DateTime) ENGINE = MergeTree ORDER BY (user_id, playlist_no);
INSERT INTO lab4.removed_playlists SELECT number*6 + 5, cityHash64(number,4)%8 + 1, toDateTime('2025-01-15 00:00:00') + number FROM numbers(300);

-- @task 11
CREATE OR REPLACE TABLE lab4.follow_events (user_id UInt32, artist_id UInt32, action LowCardinality(String), changed_at DateTime64(3)) ENGINE = MergeTree ORDER BY tuple();
INSERT INTO lab4.follow_events SELECT
    intDiv(number,4)%2000 + 1, intDiv(intDiv(number,4),2000) + 1, ['follow','follow','unfollow'][cityHash64(number,1)%3+1],
    addMilliseconds(toDateTime64('2025-01-01 00:00:00', 3), intDiv(number,4) * 1000 + number%4 * 200 + cityHash64(number,2)%150)
FROM numbers(200000) ORDER BY cityHash64(number,3);

-- @task 12
CREATE OR REPLACE TABLE lab4.album_tracks (album_id UInt32, track_no UInt8, title String, duration_s UInt16) ENGINE = MergeTree ORDER BY (album_id, title);
INSERT INTO lab4.album_tracks SELECT intDiv(number,14) + 1, number%14 + 1, concat(['Rain','Night','Home','Blue','Fire','Snow'][cityHash64(number,1)%6+1], ' ', toString(cityHash64(number,2)%900 + 100)), cityHash64(number,3)%400 + 60
FROM numbers(28000) WHERE number%14 < 3 + cityHash64(intDiv(number,14),4)%12;
