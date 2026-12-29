"""Exam 4 checks. Each check is (points, description, function)."""
TITLE = "Music streaming"
LEVEL = "Trung bình"
LAB_DB, WORK_DB = "lab4", "music"

S3 = ("s3('http://s3:9000/exam/music/royalties.csv', 'examuser', 'exampass123', 'CSVWithNames', "
      "'payout_id UInt64, artist_id UInt64, period UInt32, amount String')")
STR = ["LowCardinality(String)", "Enum8*"]
TSV = "file('music_tracks.tsv', 'TSVWithNames', 'track_id UInt64, title String, duration String, tags String')"
TAGS = "arrayFilter(x -> x != '', splitByChar('|', lower(tags)))"
SECS = "toUInt64(splitByChar(':', duration)[1]) * 60 + toUInt64(splitByChar(':', duration)[2])"

TOP = ("SELECT genre, track_id, plays FROM (SELECT toString(genre) AS genre, track_id, sum(plays) AS plays, "
       "row_number() OVER (PARTITION BY genre ORDER BY plays DESC, track_id) AS r FROM lab4.daily_plays GROUP BY genre, track_id) WHERE r <= 3")


def reads_target(c, view, table):
    """The view reads the pre-computed table, not the raw data."""
    if table.split(".")[1] not in c.table(view)["as_select"]:
        raise RuntimeError(f"{view} does not read {table}")
    return True


def dedups(c, view):
    """Counting per artist also needs GROUP BY, so GROUP BY alone does not prove that old states are removed."""
    sql = c.table(view)["as_select"].lower()
    if not any(x in sql for x in ("final", "argmax", "limit 1 by", " over ", "max(")):
        raise RuntimeError("the view relies on background merges: old states can be counted at any time")
    return True


TASKS = {
    1: dict(title="Load a headerless CSV with small types", drop=["DROP TABLE IF EXISTS music.artists SYNC"], checks=[
        (3, "column types follow the requirements",
         lambda c: c.typed("music.artists", artist_id="UInt32", name="String", country=STR + ["FixedString(2)", "LowCardinality(FixedString(2))"],
                           debut_year="UInt16", chart_move="Int8", followers="UInt32")),
        (4, "all rows of music_artists.csv are loaded",
         lambda c: c.same_data(("toUInt64(artist_id), name, toString(country), toUInt64(debut_year), toInt64(chart_move), toUInt64(followers)", "music.artists"),
                               ("artist_id, name, country, debut_year, chart_move, followers",
                                "file('music_artists.csv', 'CSV', 'artist_id UInt64, name String, country String, debut_year UInt64, chart_move Int64, followers UInt64')"))),
    ]),
    2: dict(title="Split a text column into an array", drop=["DROP VIEW IF EXISTS music.v_tag_stats", "DROP TABLE IF EXISTS music.tracks SYNC"], checks=[
        (2, "columns and types are as requested",
         lambda c: c.typed("music.tracks", track_id="UInt32", title="String", duration_s="UInt16", tags=["Array(String)", "Array(LowCardinality(String))"])),
        (4, "the data matches the file after the transformations",
         lambda c: c.same_data(("toUInt64(track_id), title, toUInt64(duration_s), length(tags), arrayStringConcat(tags, '|')", "music.tracks"),
                               (f"track_id, title, {SECS}, length({TAGS}), arrayStringConcat({TAGS}, '|')", TSV))),
        (4, "music.v_tag_stats returns the right rows",
         lambda c: c.same("SELECT * FROM music.v_tag_stats",
                          f"SELECT arrayJoin({TAGS}) AS t, count(), round(avg({SECS}), 1) FROM {TSV} GROUP BY t")),
    ]),
    3: dict(title="Primary key for equality plus a range", drop=["DROP TABLE IF EXISTS music.stream_log SYNC"], checks=[
        (2, "music.stream_log holds the same data as lab4.stream_log",
         lambda c: c.same_data(("played_on, label_id, toString(country), user_id, ms_played", "music.stream_log"),
                               ("played_on, label_id, toString(country), user_id, ms_played", "lab4.stream_log"))),
        (4, "query A reads only a few granules",
         lambda c: c.reads_at_most("music.stream_log", "played_on BETWEEN '2025-02-05' AND '2025-02-24' AND label_id = 7", 0, floor=12)),
        (3, "query B skips most of the table", lambda c: c.reads_at_most("music.stream_log", "label_id = 7", 0.12)),
    ]),
    4: dict(title="Load a CSV from S3 and split a column", drop=["DROP TABLE IF EXISTS music.royalties SYNC"], checks=[
        (2, "columns and types are as requested",
         lambda c: c.typed("music.royalties", payout_id="UInt32", artist_id="UInt32", period="Date", amount="Decimal(10, 2)",
                           currency=STR + ["FixedString(3)", "LowCardinality(FixedString(3))"])),
        (2, "only periods of 2025 are loaded",
         lambda c: c.same("SELECT toString(period), count() FROM music.royalties GROUP BY 1",
                          f"SELECT concat('2025-0', toString(period % 100), '-01'), count() FROM {S3} WHERE period >= 202501 GROUP BY 1")),
        (5, "the data matches the file after the transformations",
         lambda c: c.same_data(("toUInt64(payout_id), toUInt64(artist_id), toUInt64(toYYYYMM(period)), toUInt64(amount * 100), toString(currency)", "music.royalties"),
                               ("payout_id, artist_id, toUInt64(period), toUInt64(replaceOne(substring(amount, 1, length(amount) - 4), '.', '')), right(amount, 3)",
                                f"{S3} WHERE period >= 202501"))),
    ]),
    5: dict(title="Monthly shares with conditional aggregates", drop=["DROP VIEW IF EXISTS music.v_monthly_skips"], checks=[
        (6, "music.v_monthly_skips returns the right rows",
         lambda c: c.same("SELECT * FROM music.v_monthly_skips",
                          "SELECT toStartOfMonth(played_at), count(), countIf(ms_played < 30000), round(countIf(ms_played < 30000) / count(), 4), "
                          "round(countIf(ms_played < 30000 AND plan = 'premium') / countIf(plan = 'premium'), 4) "
                          "FROM lab4.track_events WHERE toYear(played_at) = 2025 GROUP BY 1")),
        (2, "rows are in time order",
         lambda c: c.same("SELECT month FROM music.v_monthly_skips",
                          "SELECT DISTINCT toStartOfMonth(played_at) AS m FROM lab4.track_events WHERE toYear(played_at) = 2025 ORDER BY m", ordered=True)),
    ]),
    6: dict(title="Top 3 per group", drop=["DROP VIEW IF EXISTS music.v_top_tracks"], checks=[
        (5, "music.v_top_tracks returns the right rows",
         lambda c: c.same("SELECT * FROM music.v_top_tracks", TOP)),
        (3, "rows are sorted by genre, best track first",
         lambda c: c.same("SELECT toString(genre), track_id FROM music.v_top_tracks", f"SELECT genre, track_id FROM ({TOP}) ORDER BY genre, plays DESC, track_id", ordered=True)),
    ]),
    7: dict(title="Dictionary with several attributes", drop=["DROP VIEW IF EXISTS music.v_label_streams", "DROP DICTIONARY IF EXISTS music.dict_artists"], checks=[
        (3, "music.dict_artists returns all three attributes",
         lambda c: c.same("SELECT dictGet('music.dict_artists', ('artist_name', 'label', 'country'), toUInt64(6)).1, "
                          "dictGet('music.dict_artists', 'label', toUInt64(6)), dictGet('music.dict_artists', 'country', toUInt64(6))",
                          "SELECT artist_name, label, country FROM lab4.artist_info WHERE artist_id = 6")),
        (5, "music.v_label_streams returns the right rows",
         lambda c: c.same("SELECT * FROM music.v_label_streams",
                          "SELECT i.label, i.country, count() FROM lab4.artist_streams s LEFT JOIN "
                          "(SELECT artist_id, toNullable(label) AS label, toNullable(country) AS country FROM lab4.artist_info) i "
                          "ON i.artist_id = s.artist_id GROUP BY 1, 2")),
    ]),
    8: dict(title="Daily states, read per month",
            drop=["DROP VIEW IF EXISTS music.mv_daily_listeners SYNC", "DROP VIEW IF EXISTS music.v_monthly_listeners",
                  "DROP TABLE IF EXISTS music.daily_listeners SYNC"], checks=[
        (2, "music.daily_listeners is an AggregatingMergeTree ordered by (country, day)",
         lambda c: c.engine("music.daily_listeners") == "AggregatingMergeTree" and c.key("music.daily_listeners") == ["country", "day"]),
        (2, "music.mv_daily_listeners writes from lab4.listens to it",
         lambda c: c.mv_into("music.mv_daily_listeners", "music.daily_listeners", "lab4.listens")),
        (1, "lab4.listens_new was inserted into lab4.listens once", lambda c: c.one("SELECT count() FROM lab4.listens") == 225000),
        (1, "music.daily_listeners holds one group per country and day",
         lambda c: c.one("SELECT count() FROM lab4.listens") == 225000 and
         c.same("SELECT DISTINCT toString(country), toDate(day) FROM music.daily_listeners", "SELECT DISTINCT toString(country), toDate(played_at) FROM lab4.listens")),
        (4, "music.v_monthly_listeners covers old and new plays",
         lambda c: c.one("SELECT count() FROM lab4.listens") == 225000 and reads_target(c, "music.v_monthly_listeners", "music.daily_listeners") and
         c.same("SELECT * FROM music.v_monthly_listeners",
                "SELECT country, toStartOfMonth(played_at), uniqExact(user_id), count() FROM lab4.listens GROUP BY 1, 2")),
    ]),
    9: dict(title="Set index on an expression", checks=[
        (2, "index idx_domain of type set exists", lambda c: c.index("lab4.page_visits", "idx_domain", "set")),
        (5, "the query skips most granules of the existing data",
         lambda c: c.reads_at_most("lab4.page_visits", "domain(referrer) = 'radio3.example'", 0.3)),
    ]),
    10: dict(title="Lightweight delete by a pair of columns", checks=[
        (4, "the items of removed playlists are gone, all others remain",
         lambda c: c.same("SELECT count(), sum(cityHash64(user_id, playlist_no, track_id, added_at)) FROM lab4.playlist_items",
                          "SELECT count(), sum(cityHash64(u, p, toUInt32(cityHash64(number,3)%40000 + 1), toDateTime('2024-01-01 00:00:00') + number*100)) FROM "
                          "(SELECT number, toUInt32(cityHash64(number,1)%2000 + 1) AS u, toUInt8(cityHash64(number,2)%8 + 1) AS p FROM numbers(300000)) "
                          "WHERE (u, p) NOT IN (SELECT toUInt32(number*6 + 5), toUInt8(cityHash64(number,4)%8 + 1) FROM numbers(300))")),
        (3, "a lightweight delete was used, not a heavy mutation",
         lambda c: c.same("SELECT countIf(command LIKE '%_row_exists%') > 0, countIf(command ILIKE '%DELETE WHERE%') "
                          "FROM system.mutations WHERE database='lab4' AND table='playlist_items'", "SELECT 1, 0")),
    ]),
    11: dict(title="ReplacingMergeTree with a two-column key",
             drop=["DROP VIEW IF EXISTS music.v_followers", "DROP TABLE IF EXISTS music.follows SYNC"], checks=[
        (3, "music.follows is a ReplacingMergeTree(changed_at) with a key that identifies the pair",
         lambda c: "ReplacingMergeTree(changed_at)" in c.table("music.follows")["engine_full"] and sorted(c.key("music.follows")) == ["artist_id", "user_id"]),
        (2, "it keeps the latest state of each pair",
         lambda c: c.same("SELECT count(), sum(cityHash64(user_id, artist_id, toString(action))) FROM music.follows FINAL",
                          "SELECT count(), sum(cityHash64(user_id, artist_id, a)) FROM (SELECT user_id, artist_id, toString(argMax(action, changed_at)) AS a "
                          "FROM lab4.follow_events GROUP BY user_id, artist_id)")),
        (4, "music.v_followers returns the current numbers",
         lambda c: dedups(c, "music.v_followers") and
         c.same("SELECT * FROM music.v_followers",
                "SELECT artist_id, countIf(a = 'follow') FROM (SELECT user_id, artist_id, argMax(action, changed_at) AS a "
                "FROM lab4.follow_events GROUP BY user_id, artist_id) GROUP BY artist_id")),
    ]),
    12: dict(title="Ordered lists and formatted durations", drop=["DROP VIEW IF EXISTS music.v_albums"], checks=[
        (3, "album_id and tracks are right",
         lambda c: c.same("SELECT album_id, tracks FROM music.v_albums", "SELECT album_id, count() FROM lab4.album_tracks GROUP BY album_id")),
        (3, "track_list is in track order",
         lambda c: c.same("SELECT album_id, track_list FROM music.v_albums",
                          "SELECT album_id, arrayStringConcat(groupArray(title), ', ') FROM (SELECT * FROM lab4.album_tracks ORDER BY album_id, track_no) GROUP BY album_id")),
        (2, "length is formatted as requested",
         lambda c: c.same("SELECT album_id, toString(length) FROM music.v_albums",
                          "SELECT album_id, concat(toString(intDiv(sum(duration_s), 60)), ':', leftPad(toString(sum(duration_s) % 60), 2, '0')) FROM lab4.album_tracks GROUP BY album_id")),
    ]),
}
