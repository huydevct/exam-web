"""Exam 6 checks. Each check is (points, description, function)."""
TITLE = "Payments and wallets"
LEVEL = "Khá khó"
LAB_DB, WORK_DB = "lab6", "bank"

S3 = ("s3('http://s3:9000/exam/bank/card_payments.csv.zst', 'examuser', 'exampass123', 'CSVWithNames', "
      "'payment_id UInt64, card_number String, amount String, paid_at String')")
STR = ["LowCardinality(String)", "Enum8*"]
DT = ["DateTime", "DateTime('UTC')"]
BETA = "bank = 'BETA'"
REPORT_A = "SELECT provider, toDate(created_at) AS day, sum(amount), sum(fee) FROM lab6.topups GROUP BY provider, day"
REPORT_B = "SELECT provider, count(), sum(amount), max(fee) FROM lab6.topups GROUP BY provider"
# current wallets: the state after the last change, or the opening state
WALLETS = ("(SELECT wallet_id, any(cur) AS currency, argMax(tuple(b), s).1 AS balance FROM ("
           "SELECT wallet_id, toString(currency) AS cur, toNullable(balance) AS b, 0 AS s FROM lab6.wallet_opening UNION ALL "
           "SELECT wallet_id, toString(currency), new_balance, seq FROM lab6.wallet_log) GROUP BY wallet_id HAVING balance IS NOT NULL)")

TASKS = {
    1: dict(title="UUID, old dates and exact decimals from CSV", drop=["DROP TABLE IF EXISTS bank.accounts SYNC"], checks=[
        (4, "column types follow the requirements",
         lambda c: c.typed("bank.accounts", account_id="UUID", holder="String", birth_date="Date32", currency=STR,
                           credit_limit=[f"Decimal({p}, 4)" for p in range(14, 19)], risk_score="Int8")),
        (3, "all rows of bank_accounts.csv are loaded",
         lambda c: c.same_data(("toString(account_id), holder, toString(birth_date), toString(currency), toDecimal64(credit_limit, 4), toInt64(risk_score)", "bank.accounts"),
                               ("account_id, holder, birth_date, currency, toDecimal64(credit_limit, 4), risk_score",
                                "file('bank_accounts.csv', 'CSVWithNames', 'account_id String, holder String, birth_date String, currency String, credit_limit String, risk_score Int64')"))),
    ]),
    2: dict(title="Mask card numbers while loading from S3", drop=["DROP TABLE IF EXISTS bank.card_payments SYNC"], checks=[
        (2, "the table has exactly the requested columns and types",
         lambda c: c.typed("bank.card_payments", payment_id="UInt32", card_masked="String", amount="Decimal(12, 2)", paid_at=DT)
         and len(c.types("bank.card_payments")) == 4),
        (3, "card_masked shows only the last 4 digits",
         lambda c: c.same_data(("toUInt64(payment_id), card_masked", "bank.card_payments"),
                               ("payment_id, concat(repeat('*', length(replaceRegexpAll(card_number, '[^0-9]', '')) - 4), right(replaceRegexpAll(card_number, '[^0-9]', ''), 4))", S3))),
        (4, "amount and paid_at are converted correctly",
         lambda c: c.same_data(("toUInt64(payment_id), toDecimal64(amount, 2), toUnixTimestamp(paid_at)", "bank.card_payments"),
                               ("payment_id, toDecimal64(replaceAll(amount, ',', ''), 2), toUnixTimestamp(parseDateTimeBestEffort(paid_at, 'UTC'))", S3))),
    ]),
    3: dict(title="A primary key with a time range", drop=["DROP TABLE IF EXISTS bank.ledger SYNC"], checks=[
        (2, "bank.ledger holds the same data as lab6.ledger",
         lambda c: c.same_data(("booked_at, toString(bank), toString(channel), account_id, amount", "bank.ledger"),
                               ("booked_at, toString(bank), toString(channel), account_id, amount", "lab6.ledger"))
         and not c.table("bank.ledger")["partition_key"]),
        (2, "query A reads a small part of the table",
         lambda c: c.reads_at_most("bank.ledger", f"{BETA} AND booked_at >= '2025-02-01' AND booked_at < '2025-03-01'", 0.17)),
        (3, "query B reads only the rows of one channel", lambda c: c.reads_at_most("bank.ledger", f"{BETA} AND channel = 'qr'", 0.06)),
        (2, "query C reads only a few granules",
         lambda c: c.reads_at_most("bank.ledger", f"{BETA} AND channel = 'qr' AND booked_at >= '2025-02-05 10:00:00' AND booked_at < '2025-02-05 11:00:00'", 0)),
    ]),
    4: dict(title="Copy a table without repeated rows", drop=["DROP TABLE IF EXISTS bank.transfers SYNC"], checks=[
        (2, "columns, types and sorting key are as requested",
         lambda c: c.typed("bank.transfers", transfer_id="UInt32", currency=STR, amount="Decimal(18, 3)", received_at=DT)
         and c.key("bank.transfers") == ["transfer_id"]),
        (3, "each transfer appears once, as it was received first",
         lambda c: c.same_data(("transfer_id, toUnixTimestamp(received_at)", "bank.transfers"),
                               ("transfer_id, toUnixTimestamp(r)", "(SELECT transfer_id, min(received_at) AS r FROM lab6.transfer_feed GROUP BY transfer_id)"))),
        (3, "amount belongs to that row and has the right decimal places",
         lambda c: c.same_data(("transfer_id, toString(currency), toInt64(amount * 1000)", "bank.transfers"),
                               ("transfer_id, cur, toInt64(m * transform(cur, ['VND', 'USD', 'EUR', 'KWD'], [1000, 10, 10, 1], 0))",
                                "(SELECT transfer_id, any(currency) AS cur, argMin(amount_minor, received_at) AS m FROM lab6.transfer_feed GROUP BY transfer_id)"))),
    ]),
    5: dict(title="Exchange rates in a range dictionary", drop=["DROP VIEW IF EXISTS bank.v_volume_usd", "DROP DICTIONARY IF EXISTS bank.dict_fx"], checks=[
        (4, "bank.dict_fx returns the rate valid on a day",
         lambda c: c.same("SELECT d, toFloat64(dictGet('bank.dict_fx', 'rate', tuple(cur), d)) FROM (SELECT arrayJoin(['EUR', 'KWD']) AS cur, arrayJoin([toDate('2025-01-10'), toDate('2025-01-11'), toDate('2025-02-05')]) AS d)",
                          "SELECT d, toFloat64(rate) FROM lab6.fx_rates ARRAY JOIN [toDate('2025-01-10'), toDate('2025-01-11'), toDate('2025-02-05')] AS d "
                          "WHERE currency IN ('EUR', 'KWD') AND d BETWEEN valid_from AND valid_to")),
        (5, "bank.v_volume_usd returns the right rows",
         lambda c: c.same("SELECT * FROM bank.v_volume_usd",
                          "SELECT p.currency, count(), round(sum(toFloat64(p.amount) * if(p.currency = 'USD', 1, toFloat64(r.rate))), 2) FROM lab6.fx_payments p "
                          "LEFT JOIN (SELECT currency, valid_from + arrayJoin(range(10)) AS day, rate FROM lab6.fx_rates) r ON r.currency = p.currency AND r.day = p.paid_on GROUP BY 1")),
    ]),
    6: dict(title="Daily balance per account", drop=["DROP VIEW IF EXISTS bank.v_daily_balance"], checks=[
        (3, "account_id, day and change are right",
         lambda c: c.same("SELECT account_id, day, change FROM bank.v_daily_balance",
                          "SELECT account_id, toDate(moved_at), sum(if(direction = 'in', amount, -amount)) FROM lab6.movements GROUP BY 1, 2")),
        (5, "balance is right and rows are in order",
         lambda c: c.same("SELECT account_id, day, balance FROM bank.v_daily_balance",
                          "SELECT a, d, sum(x) OVER (PARTITION BY a ORDER BY d) FROM (SELECT account_id AS a, toDate(moved_at) AS d, "
                          "sum(if(direction = 'in', amount, -amount)) AS x FROM lab6.movements GROUP BY a, d) ORDER BY a, d", ordered=True)),
    ]),
    7: dict(title="Suspicious activity in 10-minute intervals", drop=["DROP VIEW IF EXISTS bank.v_suspicious"], checks=[
        (8, "bank.v_suspicious returns the right rows",
         lambda c: c.same("SELECT * FROM bank.v_suspicious",
                          "SELECT account_id, toStartOfTenMinutes(attempted_at), count(), countIf(result = 'declined'), arraySort(groupUniqArray(toString(country))) "
                          "FROM lab6.auth_attempts GROUP BY 1, 2 HAVING uniqExact(country) >= 3")),
    ]),
    8: dict(title="Materialized view with conditional states",
            drop=["DROP VIEW IF EXISTS bank.mv_merchant_monthly SYNC", "DROP VIEW IF EXISTS bank.v_merchant_monthly",
                  "DROP TABLE IF EXISTS bank.merchant_monthly SYNC"], checks=[
        (2, "bank.merchant_monthly is an AggregatingMergeTree ordered by (merchant_id, month)",
         lambda c: c.engine("bank.merchant_monthly") == "AggregatingMergeTree" and c.key("bank.merchant_monthly") == ["merchant_id", "month"]
         and c.typed("bank.merchant_monthly", month="Date")),
        (2, "bank.mv_merchant_monthly writes from lab6.merchant_payments to it",
         lambda c: c.mv_into("bank.mv_merchant_monthly", "bank.merchant_monthly", "lab6.merchant_payments")),
        (1, "lab6.merchant_payments_new was inserted once", lambda c: c.one("SELECT count() FROM lab6.merchant_payments") == 220000),
        (5, "bank.v_merchant_monthly covers old and new payments",
         lambda c: c.one("SELECT count() FROM lab6.merchant_payments") == 220000 and "bank.merchant_monthly" in c.table("bank.v_merchant_monthly")["as_select"].replace("`", "") and
         c.same("SELECT * FROM bank.v_merchant_monthly",
                "SELECT merchant_id, toStartOfMonth(paid_at), sumIf(amount, status = 'captured'), uniqExactIf(account_id, status = 'captured'), argMax(amount, paid_at) "
                "FROM lab6.merchant_payments GROUP BY 1, 2")),
    ]),
    9: dict(title="Lightweight delete with a date range", checks=[
        (4, "the right rows are gone, all others remain",
         lambda c: c.same_data(("toUInt64(request_id)", "lab6.payment_requests"),
                               ("number + 1", "numbers(200000) WHERE NOT (toYYYYMM(toDateTime('2025-01-01 00:00:00') + number*38) = 202502 AND cityHash64(number,1)%4 IN (2, 3))"))),
        (3, "a lightweight delete was used, not a heavy mutation",
         lambda c: c.same("SELECT countIf(command LIKE '%_row_exists%') > 0, countIf(command ILIKE '%DELETE WHERE%') "
                          "FROM system.mutations WHERE database='lab6' AND table='payment_requests'", "SELECT 1, 0")),
    ]),
    10: dict(title="One aggregating projection for two reports", checks=[
        (1, "projection p_provider_day exists and aggregates",
         lambda c: c.one("SELECT count() FROM system.projections WHERE database='lab6' AND table='topups' AND name='p_provider_day' AND type='Aggregate'") == 1),
        (3, "it is materialized for the existing data", lambda c: c.projection_complete("lab6.topups", "p_provider_day")),
        (2, "report A uses it", lambda c: c.uses(REPORT_A, "p_provider_day")),
        (2, "report B uses it", lambda c: c.uses(REPORT_B, "p_provider_day")),
    ]),
    11: dict(title="A minmax index on the right money column", checks=[
        (2, "index idx_money of type minmax exists", lambda c: c.index("lab6.fund_ledger", "idx_money", "minmax")),
        (5, "it prunes granules of the existing data",
         lambda c: c.reads_at_most("lab6.fund_ledger", "fund_total BETWEEN 100000000 AND 100100000", 0.05)),
    ]),
    12: dict(title="Apply a change log with CollapsingMergeTree",
             drop=["DROP VIEW IF EXISTS bank.v_wallet_totals", "DROP TABLE IF EXISTS bank.wallets SYNC"], checks=[
        (2, "bank.wallets is a CollapsingMergeTree(sign) ordered by wallet_id",
         lambda c: "CollapsingMergeTree(sign)" in c.table("bank.wallets")["engine_full"] and c.key("bank.wallets") == ["wallet_id"]),
        (4, "old states are cancelled, only the current states are left",
         lambda c: c.same_data(("wallet_id, cur, bal, s", "(SELECT wallet_id, toString(currency) AS cur, toDecimal64(balance, 2) AS bal, toInt64(sum(sign)) AS s FROM bank.wallets GROUP BY wallet_id, cur, bal HAVING s != 0)"),
                               ("wallet_id, currency, toDecimal64(assumeNotNull(balance), 2), toInt64(1)", WALLETS))),
        (4, "bank.v_wallet_totals returns the right totals",
         lambda c: c.same("SELECT toString(currency), wallets, total FROM bank.v_wallet_totals", f"SELECT currency, count(), sum(balance) FROM {WALLETS} GROUP BY currency")),
    ]),
}
