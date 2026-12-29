"""Exam 7 checks. Each check is (points, description, function)."""
TITLE = "Web analytics and ads"
LEVEL = "Trung bình"
LAB_DB, WORK_DB = "lab7", "ads"

CLICKS = "file('ads_clicks.csv', 'CSVWithNames', 'clicked_at String, user_id UInt64, url String')"
S3 = ("s3('http://s3:9000/exam/ads/impressions.parquet', 'examuser', 'exampass123', 'Parquet', 'shown_us Int64, visitor String, "
      "device Tuple(os String, browser String), cost_micros Int64, viewable String, topics Array(String)')")
CHANNELS = "file('ads_channels.csv', 'CSV', 'source String, channel String, is_paid UInt8')"
STR = ["LowCardinality(String)", "Enum8*"]
DT = ["DateTime", "DateTime('UTC')"]
FIRST = ("SELECT f.source, count(), countIf(o.n > 0), sum(o.revenue) FROM (SELECT user_id, argMin(source, touched_at) AS source FROM lab7.touches GROUP BY user_id) f "
         "LEFT JOIN (SELECT user_id, count() AS n, sum(amount) AS revenue FROM lab7.orders GROUP BY user_id) o ON o.user_id = f.user_id GROUP BY 1 ORDER BY 4 DESC")

CURRENT = ("SELECT account_id, campaign_no, argMax(name, changed_at), argMax(status, changed_at) AS s, argMax(daily_budget, changed_at) "
           "FROM lab7.campaign_changes GROUP BY 1, 2 HAVING s != 'archived'")


TASKS = {
    1: dict(title="Number ranges and milliseconds from TSV", drop=["DROP TABLE IF EXISTS ads.keywords SYNC"], checks=[
        (4, "column types follow the requirements",
         lambda c: c.typed("ads.keywords", keyword_id="UInt32", keyword="String", match_type=STR, bid_adjustment="Int16",
                           total_impressions="UInt64", updated_at=["DateTime64(3)", "DateTime64(3, 'UTC')"])),
        (3, "all rows of ads_keywords.tsv are loaded",
         lambda c: c.same_data(("toUInt64(keyword_id), keyword, toString(match_type), toInt64(bid_adjustment), toUInt64(total_impressions), toString(updated_at)", "ads.keywords"),
                               ("keyword_id, keyword, match_type, bid_adjustment, total_impressions, updated_at",
                                "file('ads_keywords.tsv', 'TSVWithNames', 'keyword_id UInt64, keyword String, match_type String, bid_adjustment Int64, total_impressions UInt64, updated_at String')"))),
    ]),
    2: dict(title="Split URLs and UTM parameters while loading", drop=["DROP TABLE IF EXISTS ads.clicks SYNC"], checks=[
        (2, "columns and types are as requested",
         lambda c: c.typed("ads.clicks", clicked_at=DT, user_id="UInt32", site=STR, page="String", utm_source=STR, utm_campaign="String")),
        (3, "site and page are right",
         lambda c: c.same_data(("toString(clicked_at), toUInt64(user_id), toString(site), page", "ads.clicks"),
                               ("clicked_at, user_id, domainWithoutWWW(url), path(url)", CLICKS))),
        (4, "utm_source and utm_campaign are right",
         lambda c: c.same_data(("toString(clicked_at), toUInt64(user_id), toString(utm_source), utm_campaign", "ads.clicks"),
                               ("clicked_at, user_id, if(extractURLParameter(url, 'utm_source') = '', 'direct', lower(extractURLParameter(url, 'utm_source'))), "
                                "decodeURLComponent(extractURLParameter(url, 'utm_campaign'))", CLICKS))),
    ]),
    3: dict(title="Nested Parquet columns from cloud storage", drop=["DROP TABLE IF EXISTS ads.impressions SYNC"], checks=[
        (3, "columns and types are as requested",
         lambda c: c.typed("ads.impressions", shown_at=DT, user_id="UInt32", os=STR, browser=STR, cost="Decimal(10, 6)", is_viewable="Bool",
                           topics=["Array(String)", "Array(LowCardinality(String))", "Array(Enum8*"])),
        (3, "shown_at, user_id and cost are converted correctly",
         lambda c: c.same_data(("toInt64(toUnixTimestamp(shown_at)), toUInt64(user_id), toInt64(cost * 1000000)", "ads.impressions"),
                               ("intDiv(shown_us, 1000000), toUInt64(substring(visitor, 3)), cost_micros", S3))),
        (3, "os, browser, is_viewable and topics are right",
         lambda c: c.same_data(("toInt64(toUnixTimestamp(shown_at)), toString(os), toString(browser), toUInt8(is_viewable), arrayStringConcat(topics, ',')", "ads.impressions"),
                               ("intDiv(shown_us, 1000000), device.os, device.browser, viewable = 'Y', arrayStringConcat(topics, ',')", S3))),
    ]),
    4: dict(title="A primary key with low cardinality first", drop=["DROP TABLE IF EXISTS ads.bids SYNC"], checks=[
        (2, "ads.bids holds the same data as lab7.bids",
         lambda c: c.same_data(("ts, toString(device), toString(country), campaign_id, user_id, price", "ads.bids"),
                               ("ts, toString(device), toString(country), campaign_id, user_id, price", "lab7.bids"))
         and not c.table("ads.bids")["partition_key"]),
        (2, "query A skips most of the table", lambda c: c.reads_at_most("ads.bids", "device = 'tv'", 0.45)),
        (3, "query B reads much less than query A", lambda c: c.reads_at_most("ads.bids", "device = 'tv' AND country = 'VN'", 0.15)),
        (3, "query C skips most of the table too",
         lambda c: c.reads_at_most("ads.bids", "campaign_id = 555", 0.35) and
         c.one("SELECT count() FROM system.data_skipping_indices WHERE database='ads' AND table='bids'") == 0),
    ]),
    5: dict(title="Click-through rate without division by zero", drop=["DROP VIEW IF EXISTS ads.v_campaign_ctr"], checks=[
        (4, "impressions, clicks and ctr are right",
         lambda c: c.same("SELECT campaign_id, impressions, clicks, ctr, isNull(ctr) OR NOT isFinite(ctr) FROM ads.v_campaign_ctr",
                          "SELECT campaign_id, countIf(event = 'impression') AS i, countIf(event = 'click') AS k, if(i = 0, 0, round(k / i * 100, 2)), 0 FROM lab7.ad_events GROUP BY 1")),
        (4, "cpc is right, and NULL without clicks",
         lambda c: c.same("SELECT campaign_id, isNull(cpc), if(isNull(cpc), -1, cpc) FROM ads.v_campaign_ctr",
                          "SELECT campaign_id, countIf(event = 'click') = 0, if(countIf(event = 'click') = 0, -1, round(sumIf(cost, event = 'click') / countIf(event = 'click'), 2)) FROM lab7.ad_events GROUP BY 1")),
    ]),
    6: dict(title="Daily states, weekly report",
            drop=["DROP VIEW IF EXISTS ads.mv_site_daily SYNC", "DROP VIEW IF EXISTS ads.v_site_weekly", "DROP TABLE IF EXISTS ads.site_daily SYNC"], checks=[
        (3, "ads.site_daily is an AggregatingMergeTree ordered by (site, day) with both states",
         lambda c: c.engine("ads.site_daily") == "AggregatingMergeTree" and c.key("ads.site_daily") == ["site", "day"]
         and any("(uniqExact," in t for t in c.types("ads.site_daily").values()) and any("(quantileExact(0.95)," in t for t in c.types("ads.site_daily").values())),
        (2, "ads.mv_site_daily writes from lab7.page_loads to it",
         lambda c: c.mv_into("ads.mv_site_daily", "ads.site_daily", "lab7.page_loads")),
        (1, "lab7.page_loads_new was inserted once", lambda c: c.one("SELECT count() FROM lab7.page_loads") == 220000),
        (4, "ads.v_site_weekly covers old and new page loads",
         lambda c: c.one("SELECT count() FROM lab7.page_loads") == 220000 and "ads.site_daily" in c.table("ads.v_site_weekly")["as_select"].replace("`", "") and
         c.same("SELECT * FROM ads.v_site_weekly",
                "SELECT site, toMonday(ts), count(), uniqExact(user_id), quantileExact(0.95)(load_ms) FROM lab7.page_loads GROUP BY 1, 2")),
    ]),
    7: dict(title="Time buckets without gaps", drop=["DROP VIEW IF EXISTS ads.v_clicks_10m"], checks=[
        (3, "every interval of the day is there, in time order",
         lambda c: c.same("SELECT toDateTime(bucket) FROM ads.v_clicks_10m", "SELECT toDateTime('2025-03-05 00:00:00') + number*600 FROM numbers(144)", ordered=True)),
        (5, "clicks and cost are right",
         lambda c: c.same("SELECT toDateTime(bucket), clicks, cost FROM ads.v_clicks_10m",
                          "SELECT toDateTime('2025-03-05 00:00:00') + n.number*600, countIf(campaign_id = 7), sumIf(cost, campaign_id = 7) FROM numbers(144) n "
                          "LEFT JOIN (SELECT *, toUInt64(intDiv(toUnixTimestamp(ts) - toUnixTimestamp('2025-03-05 00:00:00'), 600)) AS b FROM lab7.click_stream WHERE toDate(ts) = '2025-03-05') s ON s.b = n.number GROUP BY 1")),
    ]),
    8: dict(title="A set index on an expression", checks=[
        (2, "index idx_campaign of type set exists", lambda c: c.index("lab7.bid_log", "idx_campaign", "set")),
        (6, "it prunes granules of the existing data",
         lambda c: c.reads_at_most("lab7.bid_log", f"lower(campaign) = '{c.one('SELECT lower(campaign) FROM lab7.bid_log ORDER BY ts LIMIT 1')}'", 0.2)),
    ]),
    9: dict(title="Hide archived campaigns after deduplication",
            drop=["DROP VIEW IF EXISTS ads.v_campaigns", "DROP TABLE IF EXISTS ads.campaigns SYNC"], checks=[
        (3, "ads.campaigns is a ReplacingMergeTree(changed_at) sorted by the identity of a campaign",
         lambda c: "ReplacingMergeTree(changed_at)" in c.table("ads.campaigns")["engine_full"] and set(c.key("ads.campaigns")) == {"account_id", "campaign_no"}),
        (2, "all campaigns are in it, archived ones too",
         lambda c: c.same("SELECT toString(status), count() FROM ads.campaigns FINAL GROUP BY 1",
                          "SELECT toString(s), count() FROM (SELECT argMax(status, changed_at) AS s FROM lab7.campaign_changes GROUP BY account_id, campaign_no) GROUP BY 1")),
        (4, "ads.v_campaigns returns the right rows",
         lambda c: c.dedups_on_read("ads.v_campaigns") and
         c.same("SELECT * FROM ads.v_campaigns", CURRENT) and c.right_before_merges("ads.v_campaigns", "ads.campaigns", "lab7.campaign_changes", CURRENT)),
    ]),
    10: dict(title="Enrich rows with a dictionary on a CSV file",
             drop=["DROP TABLE IF EXISTS ads.visits SYNC", "DROP DICTIONARY IF EXISTS ads.dict_channels"], checks=[
        (4, "ads.dict_channels returns channel and is_paid for a source",
         lambda c: c.same("SELECT s, dictGet('ads.dict_channels', 'channel', tuple(s)), dictGet('ads.dict_channels', 'is_paid', tuple(s)) FROM (SELECT arrayJoin(['google', 'tiktok', 'zalo']) AS s)",
                          f"SELECT * FROM {CHANNELS} WHERE source IN ('google', 'tiktok', 'zalo')")),
        (4, "ads.visits holds all visits with the right channel",
         lambda c: c.same_data(("toDateTime(visited_at), toUInt32(visitor_id), toString(source), toString(channel), toUInt8(is_paid)", "ads.visits"),
                               ("v.visited_at, v.visitor_id, lower(v.utm_source), if(d.source = '', 'other', d.channel), d.is_paid",
                                f"lab7.visits_raw v LEFT JOIN {CHANNELS} d ON d.source = lower(v.utm_source)"))),
    ]),
    11: dict(title="Lightweight delete by IP range", checks=[
        (4, "the right rows are gone, all others remain",
         lambda c: c.same_data(("toString(hit_at), ip", "lab7.page_hits"),
                               ("toString(t), ip", "(SELECT toDateTime('2025-01-01 00:00:00') + number*20 AS t, "
                                "concat(['10.20.','10.2.','10.200.','110.20.','192.0.'][cityHash64(number,1)%5+1], toString(cityHash64(number,2)%250), '.', toString(cityHash64(number,3)%250)) AS ip "
                                "FROM numbers(200000)) WHERE NOT (ip LIKE '10.20.%' AND t < '2025-02-01 00:00:00')"))),
        (3, "a lightweight delete was used, not a heavy mutation",
         lambda c: c.same("SELECT countIf(command LIKE '%_row_exists%') > 0, countIf(command ILIKE '%DELETE WHERE%') "
                          "FROM system.mutations WHERE database='lab7' AND table='page_hits'", "SELECT 1, 0")),
    ]),
    12: dict(title="First-touch attribution", drop=["DROP VIEW IF EXISTS ads.v_first_touch"], checks=[
        (3, "source, users and buyers are right",
         lambda c: c.same("SELECT toString(source), users, buyers FROM ads.v_first_touch", f"SELECT toString(tupleElement(t, 1)), tupleElement(t, 2), tupleElement(t, 3) FROM (SELECT tuple(*) AS t FROM ({FIRST}))")),
        (4, "revenue is right, highest first",
         lambda c: c.same("SELECT * FROM ads.v_first_touch", FIRST, ordered=True)),
    ]),
}
