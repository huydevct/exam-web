"""Exam 9 checks. Each check is (points, description, function)."""
import re

TITLE = "Social network"
LEVEL = "Trung bình"
LAB_DB, WORK_DB = "lab9", "social"

STR = ["LowCardinality(String)", "Enum8*"]
DT = ["DateTime", "DateTime('UTC')"]
S3 = ("s3('http://s3:9000/exam/social/posts.tsv.gz', 'examuser', 'exampass123', 'TSVWithNames', "
      "'post_id UInt64, author_id UInt64, body String, tags String, posted_at String')")
TIME = "ts >= '2025-01-20 00:00:00' AND ts < '2025-03-20 00:00:00'"
TAGS = "(SELECT post_id, arrayJoin(extractAll(lower(body), '#[a-z0-9_]+')) AS h FROM lab9.posts)"
ROOTS = ("(SELECT t.topic_id AS id, multiIf(t.parent_id = 0, t.topic_id, p.parent_id = 0, p.topic_id, p.parent_id) AS root "
         "FROM lab9.topics t LEFT JOIN lab9.topics p ON p.topic_id = t.parent_id)")
LIKES = "(SELECT * FROM lab9.like_events UNION ALL SELECT * FROM lab9.like_events_late)"


def counts_with_sign(c, view):
    """Plain count() is right only after every merge has run. Merged data would hide this mistake."""
    sql = c.table(view)["as_select"].lower()
    if re.search(r"\bfinal\b", sql):
        return True
    if "sign" not in sql or ("sum" not in sql and " - " not in sql):
        raise RuntimeError("the view relies on background merges: cancelled likes can be counted")
    if "having" not in sql and "where" not in sql:
        raise RuntimeError("the view relies on background merges: posts with 0 likes can appear")
    return True


def merges_states(c, view):
    """finalizeAggregation or a plain SELECT returns one row per stored row, not per user."""
    if not re.search(r"\bgroup by\b|\bfinal\b|\blimit 1 by\b", c.table(view)["as_select"].lower()):
        raise RuntimeError("the view relies on background merges: a user can appear in several rows")
    return True


TASKS = {
    1: dict(title="Efficient types for user profiles", drop=["DROP TABLE IF EXISTS social.users SYNC"], checks=[
        (4, "column types follow the requirements",
         lambda c: c.typed("social.users", user_id="UInt32", handle="String", birth_date="Date32", lang=STR, followers="UInt32",
                           is_verified="Bool", signed_up_at=DT) and c.key("social.users") == ["user_id"]),
        (4, "all rows of social_users.csv are loaded",
         lambda c: c.same_data(("toUInt64(user_id), handle, toString(birth_date), toString(lang), toUInt64(followers), toUInt8(is_verified), toString(signed_up_at)", "social.users"),
                               ("user_id, handle, birth_date, lang, followers, toUInt8(is_verified = 'yes'), signed_up_at",
                                "file('social_users.csv', 'CSVWithNames', 'user_id UInt64, handle String, birth_date String, lang String, followers UInt64, is_verified String, signed_up_at String')"))),
    ]),
    2: dict(title="A gzip TSV with a list in one column", drop=["DROP TABLE IF EXISTS social.posts SYNC"], checks=[
        (2, "columns and types are as requested",
         lambda c: c.typed("social.posts", post_id="UInt32", author_id="UInt32", body="String", chars="UInt16",
                           tags=["Array(String)", "Array(LowCardinality(String))"], posted_at=DT)),
        (2, "post_id, author_id, body and posted_at match the file",
         lambda c: c.same_data(("toUInt64(post_id), toUInt64(author_id), body, toString(posted_at)", "social.posts"), ("post_id, author_id, body, posted_at", S3))),
        (2, "chars counts characters",
         lambda c: c.same_data(("toUInt64(post_id), toUInt64(chars)", "social.posts"), ("post_id, lengthUTF8(body)", S3))),
        (2, "tags are split, and empty when there are none",
         lambda c: c.same_data(("toUInt64(post_id), length(tags), arrayStringConcat(tags, '|')", "social.posts"),
                               ("post_id, if(tags = '', toUInt64(0), countSubstrings(tags, '|') + 1), tags", S3))),
    ]),
    3: dict(title="Unfold a JSON array into rows", drop=["DROP TABLE IF EXISTS social.mentions SYNC"], checks=[
        (3, "one row per mentioned user",
         lambda c: c.same("SELECT count(), uniqExact(post_id) FROM social.mentions",
                          "SELECT sum(JSONLength(payload, 'mentions')), countIf(JSONLength(payload, 'mentions') > 0) FROM lab9.raw_events")),
        (6, "all columns hold the right values",
         lambda c: c.typed("social.mentions", received_at=DT, post_id="UInt32", author_id="UInt32", mentioned_id="UInt32") and
         c.same_data(("toDateTime(received_at), toUInt64(post_id), toUInt64(author_id), toString(lang), toUInt64(mentioned_id)", "social.mentions"),
                     ("received_at, JSONExtractUInt(payload, 'post'), JSONExtractUInt(payload, 'author', 'id'), lower(JSONExtractString(payload, 'author', 'lang')), "
                      "arrayJoin(JSONExtract(payload, 'mentions', 'Array(UInt64)'))", "lab9.raw_events"))),
    ]),
    4: dict(title="A primary key that does not start with time", drop=["DROP TABLE IF EXISTS social.feed_events SYNC"], checks=[
        (2, "social.feed_events holds the same data as lab9.feed_events",
         lambda c: c.same_data(("toDateTime(ts), community_id, user_id, toString(action), duration_ms", "social.feed_events"),
                               ("ts, community_id, user_id, toString(action), duration_ms", "lab9.feed_events"))),
        (3, "query A skips the other communities",
         lambda c: c.table("social.feed_events")["partition_key"] == "" and c.reads_at_most("social.feed_events", f"community_id = 5 AND {TIME}", 0.2)),
        (5, "query B reads only a few granules",
         lambda c: c.table("social.feed_events")["partition_key"] == "" and c.reads_at_most("social.feed_events", f"community_id = 5 AND user_id = 4321 AND {TIME}", 0.04)),
    ]),
    5: dict(title="Extract and count hashtags", drop=["DROP VIEW IF EXISTS social.v_top_hashtags"], checks=[
        (7, "social.v_top_hashtags returns the right 10 rows in the right order",
         lambda c: c.same("SELECT * FROM social.v_top_hashtags",
                          f"SELECT h, count() AS n, uniqExact(post_id) FROM {TAGS} GROUP BY h ORDER BY n DESC, h LIMIT 10", ordered=True)),
    ]),
    6: dict(title="Busiest rooms per 4 hours, as an array", drop=["DROP VIEW IF EXISTS social.v_busy_rooms"], checks=[
        (4, "bucket and messages are right, in time order",
         lambda c: c.same("SELECT bucket, messages FROM social.v_busy_rooms",
                          "SELECT toStartOfInterval(sent_at, INTERVAL 4 HOUR) AS b, count() FROM lab9.messages "
                          "WHERE toDate(sent_at) IN ('2025-03-10', '2025-03-11') GROUP BY b ORDER BY b", ordered=True)),
        (5, "top_rooms is right",
         lambda c: c.same("SELECT bucket, top_rooms FROM social.v_busy_rooms",
                          "SELECT b, arrayMap(x -> x.2, arraySlice(arraySort(groupArray((-toInt64(n), room_id))), 1, 3)) FROM ("
                          "SELECT toStartOfInterval(sent_at, INTERVAL 4 HOUR) AS b, room_id, count() AS n FROM lab9.messages "
                          "WHERE toDate(sent_at) IN ('2025-03-10', '2025-03-11') GROUP BY b, room_id) GROUP BY b")),
    ]),
    7: dict(title="Users who come back after a week", drop=["DROP VIEW IF EXISTS social.v_retention"], checks=[
        (3, "cohort_day and users are right",
         lambda c: c.same("SELECT cohort_day, users FROM social.v_retention",
                          "SELECT d, count() FROM (SELECT toDate(min(ts)) AS d FROM lab9.activity GROUP BY user_id) WHERE d <= '2025-03-14' GROUP BY d")),
        (5, "day_7 and week_1 are right",
         lambda c: c.same("SELECT * FROM social.v_retention",
                          "SELECT d[1] AS f, count(), countIf(has(d, f + 7)), countIf(arrayExists(x -> x > f AND x <= f + 7, d)) FROM ("
                          "SELECT arraySort(groupUniqArray(toDate(ts))) AS d FROM lab9.activity GROUP BY user_id) WHERE d[1] <= '2025-03-14' GROUP BY f")),
    ]),
    8: dict(title="Dictionary with a hierarchy", drop=["DROP VIEW IF EXISTS social.v_root_topics", "DROP DICTIONARY IF EXISTS social.dict_topics"], checks=[
        (4, "social.dict_topics returns names and knows the hierarchy",
         lambda c: c.same("SELECT dictGet('social.dict_topics', 'name', toUInt64(300)), dictGetHierarchy('social.dict_topics', toUInt64(300))",
                          "SELECT t.name, [t.topic_id, p.topic_id, p.parent_id] FROM lab9.topics t INNER JOIN lab9.topics p ON p.topic_id = t.parent_id WHERE t.topic_id = 300")),
        (4, "social.v_root_topics returns the right rows",
         lambda c: c.same("SELECT * FROM social.v_root_topics",
                          f"SELECT n.name, count() FROM lab9.topic_posts tp INNER JOIN {ROOTS} r ON r.id = tp.topic_id INNER JOIN lab9.topics n ON n.topic_id = r.root GROUP BY n.name")),
    ]),
    9: dict(title="Latest profile with argMaxState",
            drop=["DROP VIEW IF EXISTS social.mv_profile_latest SYNC", "DROP VIEW IF EXISTS social.v_profile_latest",
                  "DROP TABLE IF EXISTS social.profile_latest SYNC"], checks=[
        (2, "social.profile_latest is an AggregatingMergeTree ordered by user_id",
         lambda c: c.engine("social.profile_latest") == "AggregatingMergeTree" and c.key("social.profile_latest") == ["user_id"]),
        (3, "social.mv_profile_latest writes from lab9.profile_updates to it",
         lambda c: c.mv_into("social.mv_profile_latest", "social.profile_latest", "lab9.profile_updates")),
        (1, "lab9.profile_updates_new was inserted into lab9.profile_updates once", lambda c: c.one("SELECT count() FROM lab9.profile_updates") == 65000),
        (4, "social.v_profile_latest returns the latest profile of every user",
         lambda c: c.one("SELECT count() FROM lab9.profile_updates") == 65000 and merges_states(c, "social.v_profile_latest") and
         c.same("SELECT * FROM social.v_profile_latest",
                "SELECT user_id, argMax(avatar, ts), argMax(headline, ts), count(), max(ts) FROM lab9.profile_updates GROUP BY user_id")),
    ]),
    10: dict(title="Delete by whole word", checks=[
        (4, "comments with the word spam are gone, all others remain",
         lambda c: c.same("SELECT count(), sum(comment_id), countIf(match(body, '(?i)\\\\bspam\\\\b')) FROM lab9.comments",
                          "SELECT count(), sum(number + 1), 0 FROM numbers(200000) WHERE cityHash64(number,1)%8 > 2")),
        (3, "a lightweight delete was used, not a heavy mutation",
         lambda c: c.same("SELECT countIf(command LIKE '%_row_exists%') > 0, countIf(command ILIKE '%DELETE WHERE%') "
                          "FROM system.mutations WHERE database='lab9' AND table='comments'", "SELECT 1, 0")),
    ]),
    11: dict(title="Two skipping indexes, one on a falling column", checks=[
        (1, "idx_app of type set exists", lambda c: c.index("lab9.archive", "idx_app", "set")),
        (3, "the search by app skips most granules", lambda c: c.reads_at_most("lab9.archive", "app = 'app-07'", 0.25)),
        (1, "idx_edited of type minmax exists", lambda c: c.index("lab9.archive", "idx_edited", "minmax")),
        (3, "the search by time skips most granules",
         lambda c: c.reads_at_most("lab9.archive", "edited_at >= '2025-02-10 00:00:00' AND edited_at < '2025-02-11 00:00:00'", 0.1)),
    ]),
    12: dict(title="Likes with CollapsingMergeTree",
             drop=["DROP VIEW IF EXISTS social.v_post_likes", "DROP TABLE IF EXISTS social.likes SYNC"], checks=[
        (2, "social.likes is a CollapsingMergeTree(sign) ordered by (post_id, user_id)",
         lambda c: "CollapsingMergeTree(sign)" in c.table("social.likes")["engine_full"] and c.key("social.likes") == ["post_id", "user_id"]),
        (3, "both event tables are loaded, and every unlike cancels a like",
         lambda c: c.same_data(("p, u, s", "(SELECT toUInt32(post_id) AS p, toUInt32(user_id) AS u, toInt64(sum(sign)) AS s FROM social.likes GROUP BY p, u HAVING s != 0)"),
                               ("p, u, s", f"(SELECT post_id AS p, user_id AS u, toInt64(countIf(action = 'like')) - toInt64(countIf(action = 'unlike')) AS s FROM {LIKES} GROUP BY p, u HAVING s != 0)"))),
        (3, "social.v_post_likes returns the current likes per post",
         lambda c: counts_with_sign(c, "social.v_post_likes") and
         c.same("SELECT * FROM social.v_post_likes",
                f"SELECT post_id, countIf(action = 'like') - countIf(action = 'unlike') AS n FROM {LIKES} GROUP BY post_id HAVING n != 0")),
    ]),
}
