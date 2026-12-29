-- @task 1
INSERT INTO FUNCTION file('products.tsv', 'TSVWithNames') SELECT
    number + 1 AS product_id,
    concat(['Pro','Basic','Ultra','Eco','Smart'][cityHash64(number,1)%5+1], ' ', ['Lamp','Chair','Phone','Mug','Bag','Shoe'][cityHash64(number,2)%6+1], ' ', toString(number)) AS name,
    ['home','office','mobile','kitchen','travel','fashion','garden','toys'][cityHash64(number,3)%8+1] AS category,
    toDecimal64((cityHash64(number,4)%49900 + 100)/100, 2) AS price,
    toDate('2024-01-01') + cityHash64(number,5)%365 AS created_at
FROM numbers(500) SETTINGS engine_file_truncate_on_insert=1;

-- @task 2
INSERT INTO FUNCTION file('orders.csv', 'CSVWithNames') SELECT
    number + 1 AS order_id,
    cityHash64(number,1)%20000 + 1 AS customer_id,
    cityHash64(number,2)%500 + 1 AS product_id,
    cityHash64(number,3)%9 + 1 AS quantity,
    toDecimal64((cityHash64(number,4)%20000 + 100)/100, 2) AS unit_price,
    [' Paid','SHIPPED ','paid','Cancelled',' refunded '][cityHash64(number,5)%5+1] AS status,
    ['VN','US','DE','JP','','SG'][cityHash64(number,6)%6+1] AS country,
    formatDateTime(toDateTime('2025-01-01 00:00:00') + cityHash64(number,7)%7776000, '%d/%m/%Y %H:%i:%S') AS ordered_at
FROM numbers(100000) SETTINGS engine_file_truncate_on_insert=1;

-- @task 3
CREATE OR REPLACE TABLE lab1.events (ts DateTime, event_type LowCardinality(String), user_id UInt32, page String, duration_ms UInt32)
ENGINE = MergeTree ORDER BY tuple();
INSERT INTO lab1.events SELECT
    toDateTime('2025-01-01 00:00:00') + intDiv(number*7776, 1000),
    ['view','click','scroll','search','purchase','login','logout','share','cart','error'][cityHash64(number,1)%10+1],
    cityHash64(number,2)%50000 + 1,
    concat('/p/', toString(cityHash64(number,3)%500)),
    cityHash64(number,4)%60000
FROM numbers(1000000);

-- @task 4
INSERT INTO FUNCTION s3('http://s3:9000/exam/shop/reviews.parquet', 'examuser', 'exampass123', 'Parquet') SELECT
    toInt64(number + 1) AS review_id,
    toInt64(cityHash64(number,1)%500 + 1) AS product_id,
    toInt32(cityHash64(number,2)%7) AS rating,
    concat('review text ', toString(cityHash64(number,3)%1000)) AS body,
    toInt64(1735689600000 + cityHash64(number,4)%7776000000) AS created_ms
FROM numbers(50000) SETTINGS s3_truncate_on_insert=1;

-- @task 5
CREATE OR REPLACE TABLE lab1.page_hits (ts DateTime, url String, user_id UInt32) ENGINE = MergeTree ORDER BY ts;
INSERT INTO lab1.page_hits SELECT
    toDateTime('2025-02-01 00:00:00') + cityHash64(number,1)%604800,
    concat('https://shop.example/', ['home','CheckOut/step1','checkout/pay','products','Checkout','cart','search?q=check'][cityHash64(number,2)%7+1]),
    cityHash64(number,3)%5000
FROM numbers(200000);

-- @task 6
CREATE OR REPLACE TABLE lab1.sales (sale_id UInt64, customer_id UInt32, category LowCardinality(String), amount Decimal(10,2), sold_at DateTime)
ENGINE = MergeTree ORDER BY sale_id;
INSERT INTO lab1.sales SELECT
    number + 1, cityHash64(number,1)%5000 + 1,
    ['home','office','mobile','kitchen','travel','fashion','garden','toys'][cityHash64(number,2)%8+1],
    toDecimal64((cityHash64(number,3)%50000 + 100)/100, 2),
    toDateTime('2025-01-01 00:00:00') + cityHash64(number,4)%7776000
FROM numbers(300000);

-- @task 7
CREATE OR REPLACE TABLE lab1.customers (customer_id UInt64, name String, tier String) ENGINE = MergeTree ORDER BY customer_id;
INSERT INTO lab1.customers SELECT number + 1, concat('Customer ', toString(number + 1)), ['bronze','silver','gold'][cityHash64(number)%3+1] FROM numbers(4500);
CREATE OR REPLACE TABLE lab1.invoices (invoice_id UInt64, customer_id UInt64, amount Decimal(10,2)) ENGINE = MergeTree ORDER BY invoice_id;
INSERT INTO lab1.invoices SELECT number + 1, cityHash64(number,1)%5000 + 1, toDecimal64((cityHash64(number,2)%50000 + 100)/100, 2) FROM numbers(100000);

-- @task 8
CREATE OR REPLACE TABLE lab1.payments (paid_at DateTime, method LowCardinality(String), customer_id UInt32, amount Decimal(10,2)) ENGINE = MergeTree ORDER BY paid_at;
INSERT INTO lab1.payments SELECT
    toDateTime('2025-01-01 00:00:00') + cityHash64(number,1)%2592000, ['card','cash','wallet','bank'][cityHash64(number,2)%4+1],
    cityHash64(number,3)%5000 + 1, toDecimal64((cityHash64(number,4)%30000 + 100)/100, 2)
FROM numbers(200000);
CREATE OR REPLACE TABLE lab1.payments_new AS lab1.payments ENGINE = MergeTree ORDER BY paid_at;
INSERT INTO lab1.payments_new SELECT
    toDateTime('2025-01-30 00:00:00') + cityHash64(number,5)%259200, ['card','cash','wallet','bank'][cityHash64(number,6)%4+1],
    cityHash64(number,7)%5000 + 1, toDecimal64((cityHash64(number,8)%30000 + 100)/100, 2)
FROM numbers(20000);

-- @task 9
CREATE OR REPLACE TABLE lab1.page_views (ts DateTime, user_id UInt32, url String, duration_ms UInt32) ENGINE = MergeTree ORDER BY ts;
INSERT INTO lab1.page_views SELECT
    toDateTime('2025-01-01 00:00:00') + intDiv(number*7776, 1000), cityHash64(number,1)%20000 + 1,
    concat('/page/', toString(cityHash64(number,2)%300)), cityHash64(number,3)%30000
FROM numbers(1000000);

-- @task 10
CREATE OR REPLACE TABLE lab1.app_logs (service LowCardinality(String), ts DateTime, request_id UInt64, message String) ENGINE = MergeTree ORDER BY (service, ts);
INSERT INTO lab1.app_logs SELECT
    ['api','auth','cart','search'][cityHash64(number,1)%4+1], toDateTime('2025-01-01 00:00:00') + intDiv(number, 10),
    1000000 + number*3, concat('msg ', toString(cityHash64(number,2)%100000))
FROM numbers(1000000);

-- @task 11
CREATE OR REPLACE TABLE lab1.accounts (account_id UInt32, email String, last_login Date) ENGINE = MergeTree ORDER BY account_id;
INSERT INTO lab1.accounts SELECT number + 1,
    concat('user', toString(number + 1), ['@mail.example','@corp.example','@spam.example','@shop.example'][cityHash64(number,1)%4+1]),
    toDate('2023-01-01') + cityHash64(number,2)%900
FROM numbers(100000);

-- @task 12
CREATE OR REPLACE TABLE lab1.stock_feed (sku String, warehouse LowCardinality(String), quantity UInt32, updated_at DateTime) ENGINE = MergeTree ORDER BY tuple();
INSERT INTO lab1.stock_feed SELECT
    concat('SKU-', toString(number%2000)), ['HN','SG','DN'][intDiv(number,2000)%3+1], cityHash64(number,1)%1000,
    toDateTime('2025-03-01 00:00:00') + (cityHash64(number,2)%100000)*30 + intDiv(number,6000)
FROM numbers(60000);
