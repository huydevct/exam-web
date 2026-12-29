-- @task 1
INSERT INTO FUNCTION file('social_users.csv', 'CSVWithNames') SELECT
    number + 1 AS user_id, concat('user_', toString(cityHash64(number,1)%10000000)) AS handle,
    toDate32('1935-01-01') + toInt32(cityHash64(number,2)%27000) AS birth_date,
    ['vi','en','th','id','ko','ja','fr'][cityHash64(number,3)%7+1] AS lang,
    if(cityHash64(number,4)%500 = 0, cityHash64(number,5)%600000000, cityHash64(number,5)%3000) AS followers,
    toBool(cityHash64(number,6)%20 = 0) AS is_verified,
    formatDateTime(toDateTime('2022-01-01 00:00:00') + cityHash64(number,7)%94608000, '%Y-%m-%d %H:%i:%S') AS signed_up_at
FROM numbers(70000) SETTINGS engine_file_truncate_on_insert=1, bool_true_representation='yes', bool_false_representation='no';

-- @task 2
INSERT INTO FUNCTION s3('http://s3:9000/exam/social/posts.tsv.gz', 'examuser', 'exampass123', 'TSVWithNames') SELECT
    number + 1 AS post_id, cityHash64(number,1)%70000 + 1 AS author_id,
    concat(['Chào buổi sáng','Good morning','Cà phê sữa đá','Hôm nay trời đẹp','New blog post'][cityHash64(number,2)%5+1],
           [' ','\t','\n'][cityHash64(number,3)%3+1], toString(number)) AS body,
    arrayStringConcat(arrayMap(i -> ['travel','food','music','sport','news','books'][cityHash64(number,10+i)%6+1], range(cityHash64(number,4)%4)), '|') AS tags,
    toDateTime('2025-01-01 00:00:00') + number*60 AS posted_at
FROM numbers(60000) SETTINGS s3_truncate_on_insert=1;

-- @task 3
CREATE OR REPLACE TABLE lab9.raw_events (received_at DateTime, payload String) ENGINE = MergeTree ORDER BY received_at;
INSERT INTO lab9.raw_events SELECT
    toDateTime('2025-03-01 00:00:00') + number*20,
    concat('{"post":', toString(number + 1), ',"author":{"id":', toString(cityHash64(number,1)%9000 + 1), ',"lang":"', ['vi','VI','en','En','th'][cityHash64(number,2)%5+1],
           '"},"mentions":', toString(arrayDistinct(arrayMap(i -> cityHash64(number,10+i)%9000 + 1, range(cityHash64(number,3)%5)))), '}')
FROM numbers(50000);

-- @task 4
CREATE OR REPLACE TABLE lab9.feed_events (ts DateTime, community_id UInt16, user_id UInt32, action LowCardinality(String), duration_ms UInt32) ENGINE = MergeTree ORDER BY tuple();
INSERT INTO lab9.feed_events SELECT
    toDateTime('2025-01-01 00:00:00') + intDiv(number*2592, 1000), cityHash64(number,1)%8 + 1, cityHash64(number,2)%30000 + 1,
    ['view','click','share','hide'][cityHash64(number,3)%4+1], cityHash64(number,4)%60000
FROM numbers(3000000);

-- @task 5
CREATE OR REPLACE TABLE lab9.posts (post_id UInt32, posted_at DateTime, body String) ENGINE = MergeTree ORDER BY post_id;
INSERT INTO lab9.posts
WITH ['Travel','travel','TRAVEL','food','Food','ai_art','Music2025','music','cats','Hanoi','hanoi','saigon','coffee','football','news','books','diy','yoga'] AS t
SELECT number + 1, toDateTime('2025-03-01 00:00:00') + number*30,
    concat(['Love this','Learning C# today','We are # one','My day','Look'][cityHash64(number,1)%5+1], ' #', t[cityHash64(number,2)%18+1], ['!','.',',',''][cityHash64(number,3)%4+1],
           if(cityHash64(number,4)%3 = 0, concat(' and #', t[cityHash64(number,5)%7+1]), ' again'),
           if(cityHash64(number,6)%4 = 0, concat('\n#', t[cityHash64(number,7)%12+1], '#', t[cityHash64(number,8)%18+1]), ''))
FROM numbers(60000);

-- @task 6
CREATE OR REPLACE TABLE lab9.messages (sent_at DateTime, room_id UInt32, user_id UInt32) ENGINE = MergeTree ORDER BY sent_at;
INSERT INTO lab9.messages SELECT toDateTime('2025-03-08 00:00:00') + number*6, cityHash64(number,1)%(50 + cityHash64(number,2)%250) + 1, cityHash64(number,3)%5000 + 1 FROM numbers(100000);

-- @task 7
CREATE OR REPLACE TABLE lab9.activity (ts DateTime, user_id UInt32) ENGINE = MergeTree ORDER BY ts;
INSERT INTO lab9.activity SELECT
    toDateTime('2025-03-01 00:00:00') + (cityHash64(u,1)%22 + if(cityHash64(number,2)%3 = 0, 0, cityHash64(number,3)%25))*86400 + cityHash64(number,4)%86400, u
FROM (SELECT number, cityHash64(number,5)%9000 + 1 AS u FROM numbers(80000));

-- @task 8
CREATE OR REPLACE TABLE lab9.topics (topic_id UInt64, parent_id UInt64, name String) ENGINE = MergeTree ORDER BY topic_id;
INSERT INTO lab9.topics SELECT number + 1 AS id, multiIf(id <= 6, 0, id <= 40, id%6 + 1, cityHash64(id)%34 + 7),
    if(id <= 6, ['Sport','Music','Food','Travel','Science','Games'][number%6+1], concat('topic ', toString(id)))
FROM numbers(300);
CREATE OR REPLACE TABLE lab9.topic_posts (post_id UInt32, topic_id UInt64) ENGINE = MergeTree ORDER BY post_id;
INSERT INTO lab9.topic_posts SELECT number + 1, cityHash64(number,1)%300 + 1 FROM numbers(120000);

-- @task 9
CREATE OR REPLACE TABLE lab9.profile_updates (ts DateTime, user_id UInt32, avatar String, headline String) ENGINE = MergeTree ORDER BY ts;
INSERT INTO lab9.profile_updates SELECT toDateTime('2025-01-01 00:00:00') + number*20, cityHash64(number,1)%5000 + 1, concat('https://img.example/', toString(cityHash64(number,2)%1000000), '.png'), concat('headline ', toString(cityHash64(number,3)%1000)) FROM numbers(60000);
CREATE OR REPLACE TABLE lab9.profile_updates_new AS lab9.profile_updates ENGINE = MergeTree ORDER BY ts;
INSERT INTO lab9.profile_updates_new SELECT toDateTime('2025-01-01 00:00:10') + number*240, cityHash64(number,4)%5200 + 1, concat('https://img.example/', toString(cityHash64(number,5)%1000000), '.png'), concat('headline ', toString(cityHash64(number,6)%1000)) FROM numbers(5000);

-- @task 10
CREATE OR REPLACE TABLE lab9.comments (comment_id UInt32, created_at DateTime, body String) ENGINE = MergeTree ORDER BY comment_id;
INSERT INTO lab9.comments SELECT number + 1, toDateTime('2025-03-01 00:00:00') + number*9,
    ['This is SPAM!','spam, please remove','Reported (Spam)','He is a spammer','My antispam filter works','nice photo','Spamming is not nice','great post'][cityHash64(number,1)%8+1]
FROM numbers(200000);

-- @task 11
CREATE OR REPLACE TABLE lab9.archive (post_id UInt64, app LowCardinality(String), edited_at DateTime, likes UInt32) ENGINE = MergeTree ORDER BY post_id;
INSERT INTO lab9.archive SELECT number + 1, concat('app-', leftPad(toString((intDiv(number,25000)*7%10)*6 + cityHash64(number,1)%6), 2, '0')),
    toDateTime('2025-03-31 00:00:00') - number*7 + cityHash64(number,2)%20000, cityHash64(number,3)%10000
FROM numbers(1000000);

-- @task 12
CREATE OR REPLACE TABLE lab9.like_events (ts DateTime, user_id UInt32, post_id UInt32, action LowCardinality(String)) ENGINE = MergeTree ORDER BY ts;
INSERT INTO lab9.like_events SELECT toDateTime('2025-03-01 00:00:00') + k*200000 + number, intDiv(number,2000)*41 + number%37 + 1, number%2000 + 1, if(k = 1, 'unlike', 'like')
FROM (SELECT number, arrayJoin([0,1,2]) AS k FROM numbers(60000))
WHERE k = 0 OR (k = 1 AND number%2000%50 != 0 AND cityHash64(number,1)%3 = 0) OR (k = 2 AND number%2000%50 != 0 AND cityHash64(number,1)%9 = 0);
CREATE OR REPLACE TABLE lab9.like_events_late AS lab9.like_events ENGINE = MergeTree ORDER BY ts;
INSERT INTO lab9.like_events_late SELECT toDateTime('2025-03-10 00:00:00') + number, intDiv(number,2000)*41 + number%37 + 1, number%2000 + 1, if(number >= 60000, 'like', 'unlike')
FROM numbers(66000) WHERE if(number >= 60000, number%2000%50 != 0, number%2000%50 = 0 OR (cityHash64(number,1)%3 = 1 AND cityHash64(number,2)%4 = 0));
