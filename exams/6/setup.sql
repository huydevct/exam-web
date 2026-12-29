-- @task 1
INSERT INTO FUNCTION file('bank_accounts.csv', 'CSVWithNames') SELECT
    reinterpretAsUUID(sipHash128(number, 61)) AS account_id,
    concat(['Nguyen','Tran','Le','Pham','Vo'][cityHash64(number,1)%5+1], ', holder ', toString(number + 1)) AS holder,
    toDate32('1935-01-01') + toInt32(cityHash64(number,2)%26000) AS birth_date,
    ['VND','USD','EUR','KWD'][cityHash64(number,3)%4+1] AS currency,
    toDecimal64(cityHash64(number,4)%99999999999999, 4) / 10000 AS credit_limit,
    toInt32(cityHash64(number,5)%201) - 100 AS risk_score
FROM numbers(40000) SETTINGS engine_file_truncate_on_insert=1;

-- @task 2
INSERT INTO FUNCTION s3('http://s3:9000/exam/bank/card_payments.csv.zst', 'examuser', 'exampass123', 'CSVWithNames') SELECT
    payment_id, concat(substring(d,1,4), sep, substring(d,5,4), sep, substring(d,9,4), sep, substring(d,13)) AS card_number,
    concat(if(units >= 1000, concat(toString(intDiv(units,1000)), ',', leftPad(toString(units%1000), 3, '0')), toString(units)), '.', leftPad(toString(cents), 2, '0')) AS amount,
    concat(formatDateTime(toDateTime('2025-01-01 00:00:00', 'UTC') + number*60, '%Y-%m-%dT%H:%i:%S'), ['Z','+07:00','-05:00'][cityHash64(number,6)%3+1]) AS paid_at
FROM (SELECT number, number + 1 AS payment_id,
        concat(if(cityHash64(number,1)%5 = 0, '000', '0000'), leftPad(toString(cityHash64(number,2)%1000000000000), 12, '0')) AS d,
        ['', ' ', '-'][cityHash64(number,3)%3+1] AS sep, cityHash64(number,4)%50000 AS units, cityHash64(number,5)%100 AS cents
      FROM numbers(60000)) SETTINGS s3_truncate_on_insert=1;

-- @task 3
CREATE OR REPLACE TABLE lab6.ledger (booked_at DateTime, bank LowCardinality(String), channel LowCardinality(String), account_id UInt32, amount Decimal(12,2)) ENGINE = MergeTree ORDER BY tuple();
INSERT INTO lab6.ledger SELECT
    toDateTime('2025-01-01 00:00:00') + intDiv(number*2592, 1000), ['ALFA','BETA','GAMA','DELT','EPSI','ZETA','ETAB','THET'][cityHash64(number,1)%8+1],
    ['card','qr','transfer','cash'][cityHash64(number,2)%4+1], cityHash64(number,3)%50000 + 1, toDecimal64((cityHash64(number,4)%1000000 + 100)/100, 2)
FROM numbers(3000000);

-- @task 4
CREATE OR REPLACE TABLE lab6.transfer_feed (received_at DateTime, transfer_id UInt32, currency String, amount_minor Int64) ENGINE = MergeTree ORDER BY tuple();
INSERT INTO lab6.transfer_feed SELECT
    toDateTime('2025-01-01 00:00:00') + (cityHash64(number,1)%2000000)*2 + intDiv(number,60000), number%60000 + 1,
    ['VND','USD','EUR','KWD'][cityHash64(number%60000,2)%4+1], cityHash64(number,3)%5000000000 + 1
FROM numbers(100000);

-- @task 5
CREATE OR REPLACE TABLE lab6.fx_rates (currency String, valid_from Date, valid_to Date, rate Decimal(18,8)) ENGINE = MergeTree ORDER BY (currency, valid_from);
INSERT INTO lab6.fx_rates SELECT
    ['EUR','VND','JPY','KWD'][number%4+1] AS cur, toDate('2025-01-01') + intDiv(number,4)*10, toDate('2025-01-01') + intDiv(number,4)*10 + 9,
    toDecimal64([1.05, 0.0000392, 0.0066, 3.24][number%4+1] * (1 + (cityHash64(number,1)%2000)/10000), 8)
FROM numbers(36);
CREATE OR REPLACE TABLE lab6.fx_payments (paid_on Date, currency String, amount Decimal(18,2)) ENGINE = MergeTree ORDER BY paid_on;
INSERT INTO lab6.fx_payments SELECT
    toDate('2025-01-01') + cityHash64(number,1)%90, ['EUR','VND','JPY','KWD','USD'][cityHash64(number,2)%5+1] AS cur,
    toDecimal64(cityHash64(number,3)%100000 + 10, 2) * if(cur = 'VND', 25000, 1) + toDecimal64(if(cur IN ('VND','JPY'), 0, (cityHash64(number,4)%100)/100), 2)
FROM numbers(100000);

-- @task 6
CREATE OR REPLACE TABLE lab6.movements (moved_at DateTime, account_id UInt32, direction LowCardinality(String), amount Decimal(12,2)) ENGINE = MergeTree ORDER BY moved_at;
INSERT INTO lab6.movements SELECT
    toDateTime('2025-01-01 00:00:00') + number*43, cityHash64(number,1)%500 + 1, if(cityHash64(number,2)%5 < 3, 'in', 'out'), toDecimal64((cityHash64(number,3)%200000 + 1)/100, 2)
FROM numbers(120000);

-- @task 7
CREATE OR REPLACE TABLE lab6.auth_attempts (attempted_at DateTime, account_id UInt32, country LowCardinality(String), result LowCardinality(String)) ENGINE = MergeTree ORDER BY attempted_at;
INSERT INTO lab6.auth_attempts SELECT
    toDateTime('2025-02-01 00:00:00') + cityHash64(intDiv(number,5),1)%864000 + cityHash64(number,2)%500, cityHash64(intDiv(number,5),3)%2000 + 1,
    if(cityHash64(intDiv(number,5),4)%10 = 0, ['VN','US','FR','BR','JP','ZA'][cityHash64(number,5)%6+1], 'VN'), if(cityHash64(number,6)%4 = 0, 'declined', 'approved')
FROM numbers(200000);

-- @task 8
CREATE OR REPLACE TABLE lab6.merchant_payments (paid_at DateTime, merchant_id UInt16, account_id UInt32, status LowCardinality(String), amount Decimal(12,2)) ENGINE = MergeTree ORDER BY paid_at;
INSERT INTO lab6.merchant_payments SELECT
    toDateTime('2025-01-01 00:00:00') + number*40, cityHash64(number,1)%40 + 1, cityHash64(number,2)%3000 + 1,
    ['captured','captured','captured','declined'][cityHash64(number,3)%4+1], toDecimal64((cityHash64(number,4)%100000 + 100)/100, 2)
FROM numbers(200000);
CREATE OR REPLACE TABLE lab6.merchant_payments_new AS lab6.merchant_payments ENGINE = MergeTree ORDER BY paid_at;
INSERT INTO lab6.merchant_payments_new SELECT
    toDateTime('2025-03-20 00:00:01') + number*60, cityHash64(number,5)%40 + 1, cityHash64(number,6)%4000 + 1,
    ['captured','captured','captured','declined'][cityHash64(number,7)%4+1], toDecimal64((cityHash64(number,8)%100000 + 100)/100, 2)
FROM numbers(20000);

-- @task 9
CREATE OR REPLACE TABLE lab6.payment_requests (request_id UInt32, created_at DateTime, status LowCardinality(String), amount Decimal(12,2)) ENGINE = MergeTree ORDER BY request_id;
INSERT INTO lab6.payment_requests SELECT
    number + 1, toDateTime('2025-01-01 00:00:00') + number*38, ['paid','open','expired','canceled'][cityHash64(number,1)%4+1], toDecimal64((cityHash64(number,2)%100000)/100, 2)
FROM numbers(200000);

-- @task 10
CREATE OR REPLACE TABLE lab6.topups (created_at DateTime, provider LowCardinality(String), account_id UInt32, amount Decimal(12,2), fee Decimal(12,2)) ENGINE = MergeTree ORDER BY created_at;
INSERT INTO lab6.topups SELECT
    toDateTime('2025-01-01 00:00:00') + number*7, concat('provider-', toString(cityHash64(number,1)%8 + 1)), cityHash64(number,2)%50000 + 1,
    toDecimal64(cityHash64(number,3)%5000 + 10, 2), toDecimal64((cityHash64(number,4)%900)/100, 2)
FROM numbers(1000000);

-- @task 11
CREATE OR REPLACE TABLE lab6.fund_ledger (entry_no UInt64, account_id UInt32, amount Decimal(18,2), fund_total Decimal(18,2)) ENGINE = MergeTree ORDER BY entry_no;
INSERT INTO lab6.fund_ledger SELECT entry_no, account_id, amount, sum(amount) OVER (ORDER BY entry_no) FROM (
    SELECT number + 1 AS entry_no, cityHash64(number,1)%50000 + 1 AS account_id,
        toDecimal64((cityHash64(number,2)%100000 + 1)/100, 2) * if(cityHash64(number,3)%10 < 3, -1, 1) AS amount
    FROM numbers(1000000));

-- @task 12
CREATE OR REPLACE TABLE lab6.wallet_opening (wallet_id UInt32, currency LowCardinality(String), balance Decimal(14,2)) ENGINE = MergeTree ORDER BY wallet_id;
INSERT INTO lab6.wallet_opening SELECT number + 1, ['VND','USD','EUR'][cityHash64(number + 1,1)%3+1], toDecimal64((cityHash64(number + 1,0,5)%1000000)/100, 2) FROM numbers(8000);
CREATE OR REPLACE TABLE lab6.wallet_log (seq UInt32, wallet_id UInt32, currency LowCardinality(String), old_balance Nullable(Decimal(14,2)), new_balance Nullable(Decimal(14,2))) ENGINE = MergeTree ORDER BY tuple();
INSERT INTO lab6.wallet_log SELECT s, w, ['VND','USD','EUR'][cityHash64(w,1)%3+1],
    if(w > 8000 AND s = 1, NULL, toDecimal64((cityHash64(w,s-1,5)%1000000)/100, 2)),
    if(s = k AND s > 1 AND cityHash64(w,3)%7 = 0, NULL, toDecimal64((cityHash64(w,s,5)%1000000)/100, 2))
FROM (SELECT number%9000 + 1 AS w, intDiv(number,9000) + 1 AS s, if(w > 8000, 1 + cityHash64(w,2)%4, cityHash64(w,2)%5) AS k FROM numbers(36000))
WHERE s <= k ORDER BY cityHash64(w,s,8);
