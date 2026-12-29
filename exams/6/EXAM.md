# Mock Exam 6: Payments and wallets

**Time:** 2 hours · **Tasks:** 12 · **Pass:** 70 of 100 points

- Everything you need is provided in the database `lab6`, in local files, or in cloud storage. First run `CREATE DATABASE bank;` and create your own objects there.
- Local files are in the working folder of the SQL editor and of `./exam client`, so both `FROM INFILE 'name.csv'` and `file('name.csv')` work with just the file name.
- Cloud storage uses access key `examuser` and secret key `exampass123`.
- Use the exact names given. Column order matters in views.
- "Create a view" means a normal view (`CREATE VIEW`): the grader reads it to see the result of your query.
- All data is synthetic. All times are UTC unless a task says otherwise.
- Allowed: anything on clickhouse.com. Not allowed: AI tools.

## Task 1 (7 points)

Create a MergeTree table `bank.accounts` that matches the local file `bank_accounts.csv` (comma separated, with header), sorted by `account_id`, and load the file.

- `account_id` is a UUID: use the native type, not text.
- `birth_date` is a calendar date. The oldest customers were born in 1935.
- `currency` has few distinct values.
- `credit_limit` must be exact. It has up to 10 digits before the decimal point and up to 4 after it. Use a decimal type that takes 8 bytes.
- `risk_score` is a whole number from -100 to 100: use the smallest suitable type.
- `holder` is free text. No column is `Nullable`.

## Task 2 (9 points)

Load `http://s3:9000/exam/bank/card_payments.csv.zst` (CSV with header, compressed with zstd) into a MergeTree table `bank.card_payments`. The file contains made-up card numbers, which must not end up in the database. The table has exactly these columns:

| Column | Type | Content |
|---|---|---|
| `payment_id` | `UInt32` | as in the file |
| `card_masked` | `String` | the digits of `card_number` only, without spaces or dashes, with every digit except the last 4 replaced by `*`. Cards have 15 or 16 digits, so `0000 1234 5678 9012` becomes `************9012` |
| `amount` | `Decimal(12,2)` | the file uses a comma between thousands, such as `1,234.50` |
| `paid_at` | `DateTime` | the moment in UTC. The file holds local times with an offset, so `2025-01-01T08:00:00+07:00` is `2025-01-01 01:00:00` |

## Task 3 (9 points)

Create `bank.ledger` with the same columns as `lab6.ledger` (3 million rows, 90 days) and copy all rows into it. Do not partition the table. Choose one primary key so that all three queries read as little data as possible:

```sql
-- Query A
SELECT sum(amount) FROM bank.ledger
WHERE bank = 'BETA' AND booked_at >= '2025-02-01' AND booked_at < '2025-03-01';
-- Query B
SELECT avg(amount) FROM bank.ledger WHERE bank = 'BETA' AND channel = 'qr';
-- Query C
SELECT * FROM bank.ledger
WHERE bank = 'BETA' AND channel = 'qr' AND booked_at >= '2025-02-05 10:00:00' AND booked_at < '2025-02-05 11:00:00';
```

There are 8 banks, 4 channels and 50,000 accounts.

## Task 4 (8 points)

`lab6.transfer_feed` contains some transfers more than once, because the sender repeats messages. Repeated messages have the same `transfer_id` but a later `received_at`, and their amount cannot be trusted.

Create a MergeTree table `bank.transfers` sorted by `transfer_id` and fill it with exactly one row per `transfer_id`: the one that was received **first**.

Columns: `transfer_id UInt32`, `currency` (an efficient type), `amount Decimal(18,3)`, `received_at DateTime`.

The feed stores `amount_minor` in the smallest unit of the currency. `USD` and `EUR` have 2 decimal places, `KWD` has 3 and `VND` has none. So `1250` means `12.500` in USD, `1.250` in KWD and `1250.000` in VND. The amounts must be exact: no value may be off in the last decimal place.

## Task 5 (9 points)

`lab6.fx_rates` holds the value of one unit of each currency in USD. Each rate is valid from `valid_from` to `valid_to`, both days included.

1. Create a dictionary `bank.dict_fx` on this table that finds the attribute `rate` by `currency` and a date within the validity period.
2. Create a view `bank.v_volume_usd` that uses the dictionary to convert the payments in `lab6.fx_payments` with the rate of their day (`paid_on`). There are no rates for `USD`: its rate is 1. Columns: `currency`, `payments` (number of rows), `amount_usd` (total in USD; round only the total, to 2 decimals).

## Task 6 (8 points)

In `lab6.movements` the `amount` is always positive and `direction` is `in` or `out`. Create a view `bank.v_daily_balance` with one row per account and day on which the account had movements, ordered by account and day. All accounts start with a balance of 0.

Columns: `account_id`, `day`, `change` (money in minus money out on that day), `balance` (balance of this account at the end of the day).

## Task 7 (8 points)

Create a view `bank.v_suspicious` over `lab6.auth_attempts`. Divide time into fixed 10-minute intervals (10:00, 10:10, ...) and return each combination of account and interval with attempts from **3 or more different countries**.

Columns: `account_id`, `bucket` (start of the interval), `attempts` (number of rows), `declined` (number of rows whose `result` is `declined`), `countries` (array of the different countries, in alphabetical order).

## Task 8 (10 points)

Pre-compute monthly figures per merchant from `lab6.merchant_payments`:

1. Create `bank.merchant_monthly`, an AggregatingMergeTree table sorted by `(merchant_id, month)`. `month` is the first day of the month, as a `Date`.
2. Create a materialized view `bank.mv_merchant_monthly` that fills it from `lab6.merchant_payments`, and load the existing data.
3. Then simulate new traffic, exactly once: `INSERT INTO lab6.merchant_payments SELECT * FROM lab6.merchant_payments_new;`
4. Create a view `bank.v_merchant_monthly` over **`bank.merchant_monthly`** with one row per merchant and month. Columns: `merchant_id`, `month`, `captured` (sum of `amount` where `status` is `captured`), `payers` (exact number of distinct accounts with a captured payment), `last_amount` (`amount` of the most recent payment of the month, whatever its status).

## Task 9 (7 points)

Delete the rows of `lab6.payment_requests` that were created in February 2025 and whose `status` is `expired` or `canceled`. Use a lightweight delete.

## Task 10 (8 points)

Two reports run all the time on `lab6.topups`:

```sql
-- Report A
SELECT provider, toDate(created_at) AS day, sum(amount), sum(fee) FROM lab6.topups GROUP BY provider, day;
-- Report B
SELECT provider, count(), sum(amount), max(fee) FROM lab6.topups GROUP BY provider;
```

Add **one** projection named `p_provider_day` with pre-aggregated data that serves both reports, also for existing data.

## Task 11 (7 points)

`lab6.fund_ledger` is sorted by `entry_no`. `amount` is the value of one entry (negative for withdrawals), `fund_total` is the total of the fund after that entry. Two searches are slow:

```sql
SELECT * FROM lab6.fund_ledger WHERE amount BETWEEN 500 AND 501;
SELECT * FROM lab6.fund_ledger WHERE fund_total BETWEEN 100000000 AND 100100000;
```

A `minmax` data skipping index helps only one of them. Look at the data, then add an index named `idx_money` of type `minmax` on the right column, also for existing data.

## Task 12 (10 points)

Wallet balances change all the time. Store them with a CollapsingMergeTree:

1. Create `bank.wallets` with the columns `wallet_id`, `currency`, `balance` and `sign`, sorted by `wallet_id`. Load `lab6.wallet_opening` as the first states.
2. Apply all changes of `lab6.wallet_log` using inserts only. Each log row holds the balance before and after one change; `seq` is the order of the changes of a wallet, and the rows are stored in random order. A new wallet has no `old_balance` (`NULL`), a closed wallet has no `new_balance` (`NULL`). A wallet can have several changes.
3. Create a view `bank.v_wallet_totals` over `bank.wallets` with one row per currency, correct even before background merges. Columns: `currency`, `wallets` (number of open wallets), `total` (sum of their current balances).
