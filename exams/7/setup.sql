-- @task 1
INSERT INTO FUNCTION file('ads_keywords.tsv', 'TSVWithNames') SELECT
    number*48000 + 7 AS keyword_id, concat(['running shoes','rain jacket','camping tent','trail map'][cityHash64(number,1)%4+1], ' ', toString(number)) AS keyword,
    ['exact','phrase','broad'][cityHash64(number,2)%3+1] AS match_type, toInt32(cityHash64(number,3)%991) - 90 AS bid_adjustment,
    cityHash64(number,4)%40000000000 AS total_impressions,
    toDateTime64('2025-01-01 00:00:00', 3) + (cityHash64(number,5)%7776000000)/1000 AS updated_at
FROM numbers(60000) SETTINGS engine_file_truncate_on_insert=1;

-- @task 2
INSERT INTO FUNCTION file('ads_clicks.csv', 'CSVWithNames') SELECT
    toDateTime('2025-02-01 00:00:00') + number*20 AS clicked_at, cityHash64(number,1)%20000 + 1 AS user_id,
    concat('https://', ['www.shop.example','shop.example','blog.shop.example','www.outlet.example'][cityHash64(number,2)%4+1],
        ['/','/sale/shoes','/sale/jackets','/p/1042','/guide/tents'][cityHash64(number,3)%5+1],
        multiIf(cityHash64(number,4)%5 = 0, '',
                cityHash64(number,4)%5 = 1, concat('?page=', toString(cityHash64(number,5)%9 + 1)),
                concat('?utm_source=', ['google','Google','facebook','Newsletter','TikTok'][cityHash64(number,6)%5+1], '&utm_medium=cpc&utm_campaign=',
                       ['tet%20sale%202025','brand','summer%20%26%20sun','back%20to%20school'][cityHash64(number,7)%4+1])),
        if(cityHash64(number,8)%6 = 0, '#reviews', '')) AS url
FROM numbers(80000) SETTINGS engine_file_truncate_on_insert=1;

-- @task 3
INSERT INTO FUNCTION s3('http://s3:9000/exam/ads/impressions.parquet', 'examuser', 'exampass123', 'Parquet') SELECT
    toInt64(1738368000000000) + toInt64(number)*31000000 + toInt64(cityHash64(number,1)%1000000) AS shown_us,
    concat('u-', leftPad(toString(cityHash64(number,2)%50000 + 1), 8, '0')) AS visitor,
    CAST((['Android','iOS','Windows','macOS'][cityHash64(number,3)%4+1], ['Chrome','Safari','Firefox'][cityHash64(number,4)%3+1]), 'Tuple(os String, browser String)') AS device,
    toInt64(cityHash64(number,5)%90000) AS cost_micros, if(cityHash64(number,6)%4 = 0, 'N', 'Y') AS viewable,
    arraySlice(['sport','sale','new','outdoor'], cityHash64(number,7)%4 + 1, cityHash64(number,8)%4) AS topics
FROM numbers(70000) SETTINGS s3_truncate_on_insert=1;

-- @task 4
CREATE OR REPLACE TABLE lab7.bids (ts DateTime, device LowCardinality(String), country LowCardinality(String), campaign_id UInt32, user_id UInt64, price Decimal(10,4)) ENGINE = MergeTree ORDER BY tuple();
INSERT INTO lab7.bids SELECT
    toDateTime('2025-01-01 00:00:00') + number*2, ['mobile','desktop','tv'][cityHash64(number,1)%3+1], ['VN','TH','ID','PH'][cityHash64(number,2)%4+1],
    cityHash64(number,3)%2000 + 1, cityHash64(number,4)%500000 + 1, toDecimal64((cityHash64(number,5)%50000)/10000, 4)
FROM numbers(3000000);

-- @task 5
CREATE OR REPLACE TABLE lab7.ad_events (ts DateTime, campaign_id UInt32, event LowCardinality(String), cost Float64) ENGINE = MergeTree ORDER BY ts;
INSERT INTO lab7.ad_events SELECT ts, campaign_id, event, if(event = 'click', c, 0) FROM (
    SELECT toDateTime('2025-01-01 00:00:00') + number*9 AS ts, cityHash64(number,1)%300 + 1 AS campaign_id, (cityHash64(number,2)%300 + 5)/100 AS c,
        multiIf(campaign_id <= 6, 'click', campaign_id <= 15, 'impression', cityHash64(number,3)%25 = 0, 'click', 'impression') AS event
    FROM numbers(300000));

-- @task 6
CREATE OR REPLACE TABLE lab7.page_loads (ts DateTime, site LowCardinality(String), user_id UInt32, load_ms UInt32) ENGINE = MergeTree ORDER BY ts;
INSERT INTO lab7.page_loads SELECT toDateTime('2025-01-01 00:00:00') + number*12, ['shop','blog','outlet','help'][cityHash64(number,1)%4+1], cityHash64(number,2)%8000 + 1, cityHash64(number,3)%4000 + 50 FROM numbers(200000);
CREATE OR REPLACE TABLE lab7.page_loads_new AS lab7.page_loads ENGINE = MergeTree ORDER BY ts;
INSERT INTO lab7.page_loads_new SELECT toDateTime('2025-01-25 00:00:00') + number*30, ['shop','blog','outlet','help'][cityHash64(number,4)%4+1], cityHash64(number,5)%9000 + 1, cityHash64(number,6)%6000 + 50 FROM numbers(20000);

-- @task 7
CREATE OR REPLACE TABLE lab7.click_stream (ts DateTime, campaign_id UInt32, cost Decimal(10,4)) ENGINE = MergeTree ORDER BY ts;
INSERT INTO lab7.click_stream SELECT ts, campaign_id, cost FROM (
    SELECT toDateTime('2025-03-01 00:00:00') + number*8 AS ts, cityHash64(number,1)%40 + 1 AS campaign_id, toDecimal64((cityHash64(number,2)%30000)/10000, 4) AS cost FROM numbers(100000))
WHERE NOT (campaign_id = 7 AND (toHour(ts) < 2 OR toHour(ts) >= 22));

-- @task 8
CREATE OR REPLACE TABLE lab7.bid_log (ts DateTime, campaign String, user_id UInt64, price Decimal(10,4)) ENGINE = MergeTree ORDER BY ts;
INSERT INTO lab7.bid_log SELECT
    toDateTime('2025-01-01 00:00:00') + number*5, concat(['sale','Sale','SALE'][cityHash64(number,1)%3+1], '_', toString(cityHash64(intDiv(number,40000),2)%1000*40 + cityHash64(number,3)%40)),
    cityHash64(number,4)%500000 + 1, toDecimal64((cityHash64(number,5)%50000)/10000, 4)
FROM numbers(1000000);

-- @task 9
CREATE OR REPLACE TABLE lab7.campaign_changes (account_id UInt32, campaign_no UInt32, name String, status LowCardinality(String), daily_budget Decimal(10,2), changed_at DateTime) ENGINE = MergeTree ORDER BY tuple();
INSERT INTO lab7.campaign_changes SELECT
    intDiv(number%10000,200) + 1, number%200 + 1, concat('Campaign ', toString(cityHash64(number,1)%100000)), ['active','active','paused','archived'][cityHash64(number,2)%4+1],
    toDecimal64((cityHash64(number,3)%100000 + 100)/100, 2), toDateTime('2025-01-01 00:00:00') + (cityHash64(number,4)%700000)*10 + intDiv(number,10000)
FROM numbers(50000);

-- @task 10
INSERT INTO FUNCTION file('ads_channels.csv', 'CSV') SELECT * FROM values('source String, channel String, is_paid UInt8',
    ('google','search',1),('bing','search',1),('facebook','social, paid',1),('tiktok','social, paid',1),('newsletter','email',0),('partner-blog','referral',0),('zalo','chat',0))
SETTINGS engine_file_truncate_on_insert=1;
CREATE OR REPLACE TABLE lab7.visits_raw (visited_at DateTime, visitor_id UInt32, utm_source String) ENGINE = MergeTree ORDER BY visited_at;
INSERT INTO lab7.visits_raw SELECT toDateTime('2025-01-01 00:00:00') + number*25, cityHash64(number,1)%30000 + 1,
    ['google','Google','bing','facebook','FACEBOOK','tiktok','newsletter','partner-blog','zalo','qr-poster','','Zalo'][cityHash64(number,2)%12+1] FROM numbers(100000);

-- @task 11
CREATE OR REPLACE TABLE lab7.page_hits (hit_at DateTime, ip String, url String) ENGINE = MergeTree ORDER BY hit_at;
INSERT INTO lab7.page_hits SELECT toDateTime('2025-01-01 00:00:00') + number*20,
    concat(['10.20.','10.2.','10.200.','110.20.','192.0.'][cityHash64(number,1)%5+1], toString(cityHash64(number,2)%250), '.', toString(cityHash64(number,3)%250)),
    concat('https://shop.example/p/', toString(cityHash64(number,4)%5000)) FROM numbers(200000);

-- @task 12
CREATE OR REPLACE TABLE lab7.touches (touched_at DateTime, user_id UInt32, source LowCardinality(String)) ENGINE = MergeTree ORDER BY user_id;
INSERT INTO lab7.touches SELECT toDateTime('2025-01-01 00:00:00') + (number*7919%100000)*60, cityHash64(number,1)%20000 + 1, ['google','facebook','email','tiktok','affiliate'][cityHash64(number,2)%5+1] FROM numbers(100000);
CREATE OR REPLACE TABLE lab7.orders (order_id UInt32, user_id UInt32, amount Decimal(10,2)) ENGINE = MergeTree ORDER BY order_id;
INSERT INTO lab7.orders SELECT number + 1, cityHash64(number,3)%21000 + 1, toDecimal64((cityHash64(number,4)%30000 + 500)/100, 2) FROM numbers(15000);
