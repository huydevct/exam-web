"""Exam 1 checks. Each check is (points, description, function)."""
TITLE = "E-commerce shop"
LEVEL = "Cơ bản"
LAB_DB, WORK_DB = "lab1", "shop"

ORDERS_REF = ("toUInt64(order_id), toUInt64(customer_id), toUInt64(product_id), toUInt64(quantity), "
              "toDecimal64(unit_price, 2), lower(trim(status)), if(country = '', 'unknown', country), "
              "parseDateTime(ordered_at, '%d/%m/%Y %H:%i:%S', 'UTC'), toDecimal64(quantity * toDecimal64(unit_price, 2), 2)",
              "file('orders.csv', 'CSVWithNames', 'order_id UInt64, customer_id UInt64, product_id UInt64, quantity UInt64, "
              "unit_price Decimal(10,2), status String, country String, ordered_at String')")
ORDERS_GOT = ("toUInt64(order_id), toUInt64(customer_id), toUInt64(product_id), toUInt64(quantity), "
              "toDecimal64(unit_price, 2), toString(status), toString(country), "
              "toDateTime(ordered_at, 'UTC'), toDecimal64(total, 2)", "shop.orders")
STR = ["LowCardinality(String)", "Enum8*"]
PAY = "toDate(paid_at) AS day, toString(method), sum(amount), uniqExact(customer_id)"

TASKS = {
    1: dict(title="Create a database, a table and load a TSV file", drop=["DROP TABLE IF EXISTS shop.products SYNC"], checks=[
        (1, "table shop.products is a MergeTree ordered by product_id",
         lambda c: c.engine("shop.products") == "MergeTree" and c.key("shop.products") == ["product_id"]),
        (3, "column types follow the requirements",
         lambda c: c.typed("shop.products", product_id="UInt16", name="String", category=STR,
                           price="Decimal(*", created_at=["Date", "Date32"])),
        (4, "all rows of products.tsv are loaded",
         lambda c: c.same("SELECT product_id, name, toString(category), price, created_at FROM shop.products",
                          "SELECT * FROM file('products.tsv', 'TSVWithNames')")),
    ]),
    2: dict(title="Load a CSV file with transformations", drop=["DROP TABLE IF EXISTS shop.orders SYNC"], checks=[
        (2, "shop.orders has 100000 rows", lambda c: c.one("SELECT count() FROM shop.orders") == 100000),
        (2, "status is trimmed and lower case",
         lambda c: c.same("SELECT DISTINCT toString(status) FROM shop.orders",
                          "SELECT arrayJoin(['paid', 'shipped', 'cancelled', 'refunded'])")),
        (1, "empty country is 'unknown'",
         lambda c: c.one("SELECT countIf(country = 'unknown') > 0 AND countIf(country = '') = 0 FROM shop.orders") == 1),
        (4, "every column matches the file, including ordered_at and total", lambda c: c.same_data(ORDERS_GOT, ORDERS_REF)),
    ]),
    3: dict(title="Choose an efficient primary key", drop=["DROP TABLE IF EXISTS shop.events SYNC"], checks=[
        (2, "shop.events holds the same data as lab1.events",
         lambda c: c.same_data(("ts, toString(event_type), user_id, page, duration_ms", "shop.events"),
                               ("ts, toString(event_type), user_id, page, duration_ms", "lab1.events"))),
        (3, "query A skips most of the table", lambda c: c.reads_at_most("shop.events", "event_type = 'purchase'", 0.2)),
        (5, "query B reads only a few granules",
         lambda c: c.reads_at_most("shop.events", "event_type = 'purchase' AND user_id = 4242", 0.03)),
    ]),
    4: dict(title="Load a Parquet file from cloud storage", drop=["DROP TABLE IF EXISTS shop.reviews SYNC"], checks=[
        (2, "columns and types are as requested",
         lambda c: c.typed("shop.reviews", review_id="UInt32", product_id="UInt16", rating="UInt8", body="String",
                           created_at=["DateTime", "DateTime('UTC')"])),
        (2, "only ratings from 1 to 5 are kept",
         lambda c: c.one("SELECT count() > 0 AND min(rating) = 1 AND max(rating) = 5 FROM shop.reviews") == 1),
        (4, "the data matches the Parquet file",
         lambda c: c.same_data(("toInt64(review_id), toInt64(product_id), toInt64(rating), body, toInt64(toUnixTimestamp(created_at))", "shop.reviews"),
                               ("review_id, product_id, toInt64(rating), body, intDiv(created_ms, 1000)",
                                "s3('http://s3:9000/exam/shop/reviews.parquet', 'examuser', 'exampass123', 'Parquet', "
                                "'review_id Int64, product_id Int64, rating Int32, body String, created_ms Int64') WHERE rating BETWEEN 1 AND 5"))),
    ]),
    5: dict(title="Substring search per hour", drop=["DROP VIEW IF EXISTS shop.v_checkout_hourly"], checks=[
        (7, "shop.v_checkout_hourly returns the right rows",
         lambda c: c.same("SELECT * FROM shop.v_checkout_hourly",
                          "SELECT toStartOfHour(ts), count(), uniqExact(user_id) FROM lab1.page_hits "
                          "WHERE positionCaseInsensitive(url, 'checkout') > 0 GROUP BY 1")),
    ]),
    6: dict(title="Aggregate sales per category", drop=["DROP VIEW IF EXISTS shop.v_category_stats"], checks=[
        (6, "the values are right",
         lambda c: c.same("SELECT * FROM shop.v_category_stats",
                          "SELECT category, count(), sum(amount), uniqExact(customer_id), max(amount), quantileExact(0.95)(amount) "
                          "FROM lab1.sales WHERE sold_at >= '2025-02-01' AND sold_at < '2025-03-01' GROUP BY category")),
        (2, "rows are sorted by revenue, highest first",
         lambda c: c.same("SELECT category FROM shop.v_category_stats",
                          "SELECT category FROM lab1.sales WHERE sold_at >= '2025-02-01' AND sold_at < '2025-03-01' "
                          "GROUP BY category ORDER BY sum(amount) DESC", ordered=True)),
    ]),
    7: dict(title="Define and query a dictionary",
            drop=["DROP VIEW IF EXISTS shop.v_tier_revenue", "DROP DICTIONARY IF EXISTS shop.dict_customers"], checks=[
        (3, "shop.dict_customers returns name and tier",
         lambda c: c.same("SELECT dictGet('shop.dict_customers', 'name', toUInt64(1)), dictGet('shop.dict_customers', 'tier', toUInt64(1))",
                          "SELECT name, tier FROM lab1.customers WHERE customer_id = 1")),
        (2, "a missing customer gets tier 'none'",
         lambda c: c.one("SELECT dictGet('shop.dict_customers', 'tier', toUInt64(999999))") == "none"),
        (3, "shop.v_tier_revenue returns the right rows",
         lambda c: c.same("SELECT * FROM shop.v_tier_revenue",
                          "SELECT if(c.tier = '', 'none', c.tier), sum(i.amount) FROM lab1.invoices i "
                          "LEFT JOIN lab1.customers c ON c.customer_id = i.customer_id GROUP BY 1")),
    ]),
    8: dict(title="Materialized view with aggregate states",
            drop=["DROP VIEW IF EXISTS shop.mv_daily_payments SYNC", "DROP VIEW IF EXISTS shop.v_daily_payments",
                  "DROP TABLE IF EXISTS shop.daily_payments SYNC"], checks=[
        (2, "shop.daily_payments is an AggregatingMergeTree ordered by (day, method)",
         lambda c: c.engine("shop.daily_payments") == "AggregatingMergeTree" and c.key("shop.daily_payments") == ["day", "method"]),
        (3, "shop.mv_daily_payments writes from lab1.payments to it",
         lambda c: c.mv_into("shop.mv_daily_payments", "shop.daily_payments", "lab1.payments")),
        (1, "lab1.payments_new was inserted into lab1.payments once",
         lambda c: c.one("SELECT count() FROM lab1.payments") == 220000),
        (4, "shop.v_daily_payments covers old and new payments",
         lambda c: c.one("SELECT count() FROM lab1.payments") == 220000 and
         c.same("SELECT * FROM shop.v_daily_payments", f"SELECT {PAY} FROM lab1.payments GROUP BY day, method")),
    ]),
    9: dict(title="Add a projection", checks=[
        (2, "projection p_user exists on lab1.page_views",
         lambda c: c.one("SELECT count() FROM system.projections WHERE database='lab1' AND table='page_views' AND name='p_user'") == 1),
        (3, "it is materialized for the existing data", lambda c: c.projection_complete("lab1.page_views", "p_user")),
        (3, "the query uses it",
         lambda c: c.uses("SELECT url, duration_ms, ts FROM lab1.page_views WHERE user_id = 777", "p_user")),
    ]),
    10: dict(title="Add a minmax skipping index", checks=[
        (3, "index idx_request of type minmax exists", lambda c: c.index("lab1.app_logs", "idx_request", "minmax")),
        (5, "it prunes granules of the existing data",
         lambda c: c.reads_at_most("lab1.app_logs", "request_id = 2500000", 0.1)),
    ]),
    11: dict(title="Lightweight delete", checks=[
        (4, "the right rows are gone, and only those",
         lambda c: c.same("SELECT count(), countIf(email LIKE '%@spam.example' AND last_login < '2024-01-01') FROM lab1.accounts",
                          "SELECT countIf(NOT (cityHash64(number,1)%4 = 2 AND toDate('2023-01-01') + cityHash64(number,2)%900 < '2024-01-01')), 0 FROM numbers(100000)")),
        (4, "a lightweight delete was used, not a heavy mutation",
         lambda c: c.same("SELECT countIf(command LIKE '%_row_exists%') > 0, countIf(command ILIKE '%DELETE WHERE%') "
                          "FROM system.mutations WHERE database='lab1' AND table='accounts'", "SELECT 1, 0")),
    ]),
    12: dict(title="Upserts with ReplacingMergeTree",
             drop=["DROP VIEW IF EXISTS shop.v_stock", "DROP TABLE IF EXISTS shop.stock SYNC"], checks=[
        (3, "shop.stock is a ReplacingMergeTree with updated_at as version",
         lambda c: "ReplacingMergeTree(updated_at)" in c.table("shop.stock")["engine_full"]),
        (1, "the sorting key identifies one stock record",
         lambda c: sorted(c.key("shop.stock")) == ["sku", "warehouse"]),
        (4, "shop.v_stock returns the latest quantity of each record",
         lambda c: c.dedups_on_read("shop.v_stock") and
         c.same("SELECT sku, toString(warehouse), quantity, updated_at FROM shop.v_stock",
                          "SELECT sku, toString(warehouse), argMax(quantity, updated_at), max(updated_at) FROM lab1.stock_feed GROUP BY 1, 2")),
    ]),
}
