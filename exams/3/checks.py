"""Exam 3 checks. Each check is (points, description, function)."""
TITLE = "Online games"
LEVEL = "Khá khó"
LAB_DB, WORK_DB = "lab3", "game"

S3 = ("s3('http://s3:9000/exam/game/purchases.tsv.gz', 'examuser', 'exampass123', 'TSVWithNames', "
      "'purchase_id UInt64, player_id UInt64, amount_cents UInt64, currency String, bought_at UInt32, result String')")
STR = ["LowCardinality(String)", "Enum8*"]
LIVE = "SELECT player_id, argMax(nickname, version), argMax(level, version) FROM lab3.player_changes GROUP BY player_id HAVING argMax(is_deleted, version) = 0"

TASKS = {
    1: dict(title="Load a CSV file with an unusual delimiter", drop=["DROP TABLE IF EXISTS game.players SYNC"], checks=[
        (3, "column types follow the requirements",
         lambda c: c.typed("game.players", player_id="UInt32", nickname="String", country=STR, level="UInt8", is_vip="Bool",
                           registered_at=["DateTime", "DateTime('UTC')"])),
        (4, "all rows of players.csv are loaded",
         lambda c: c.same_data(("toUInt64(player_id), nickname, toString(country), toUInt64(level), toString(is_vip), toString(registered_at)", "game.players"),
                               ("player_id, nickname, country, level, is_vip, registered_at",
                                "file('players.csv', 'CSVWithNames', 'player_id UInt64, nickname String, country String, level UInt64, is_vip String, registered_at String') SETTINGS format_csv_delimiter=';'"))),
    ]),
    2: dict(title="Load a compressed file from cloud storage", drop=["DROP TABLE IF EXISTS game.purchases SYNC"], checks=[
        (3, "columns and types are as requested",
         lambda c: c.typed("game.purchases", purchase_id="UInt32", player_id="UInt32", amount="Decimal(12, 2)",
                           currency=STR, bought_at=["DateTime", "DateTime('UTC')"])),
        (5, "the data matches the file: failed purchases dropped, columns transformed",
         lambda c: c.same_data(("toUInt64(purchase_id), toUInt64(player_id), toUInt64(amount * 100), toString(currency), toUnixTimestamp(bought_at)", "game.purchases"),
                               ("purchase_id, player_id, amount_cents, upper(currency), bought_at", f"{S3} WHERE result = 'ok'"))),
    ]),
    3: dict(title="A primary key for three queries", drop=["DROP TABLE IF EXISTS game.events SYNC"], checks=[
        (2, "game.events holds the same data as lab3.game_events",
         lambda c: c.same_data(("ts, game_id, toString(event_name), player_id, value", "game.events"),
                               ("ts, game_id, toString(event_name), player_id, value", "lab3.game_events"))),
        (2, "query A skips most of the table", lambda c: c.reads_at_most("game.events", "game_id = 3", 0.25)),
        (3, "query B is faster than query A", lambda c: c.reads_at_most("game.events", "game_id = 3 AND event_name = 'shop'", 0.08)),
        (3, "query C reads only a few granules",
         lambda c: c.reads_at_most("game.events", "game_id = 3 AND event_name = 'shop' AND player_id = 1234", 0.02)),
    ]),
    4: dict(title="Lightweight delete with a subquery", checks=[
        (4, "messages of banned players are gone, all others remain",
         lambda c: c.same("SELECT count(), countIf(player_id IN (SELECT player_id FROM lab3.banned)) FROM lab3.guild_chat",
                          "SELECT countIf((cityHash64(number,1)%5000 + 1) NOT IN (SELECT number*50 + 7 FROM numbers(100))), 0 FROM numbers(200000)")),
        (3, "a lightweight delete was used, not a heavy mutation",
         lambda c: c.same("SELECT countIf(command LIKE '%_row_exists%') > 0, countIf(command ILIKE '%DELETE WHERE%') "
                          "FROM system.mutations WHERE database='lab3' AND table='guild_chat'", "SELECT 1, 0")),
    ]),
    5: dict(title="Search for several words, per week", drop=["DROP VIEW IF EXISTS game.v_cheat_reports"], checks=[
        (8, "game.v_cheat_reports returns the right rows",
         lambda c: c.same("SELECT * FROM game.v_cheat_reports",
                          "SELECT toMonday(created_at), count(), uniqExact(player_id) FROM lab3.reports "
                          "WHERE multiSearchAnyCaseInsensitive(message, ['cheat', 'hack', 'bot']) GROUP BY 1")),
    ]),
    6: dict(title="Daily revenue and running total", drop=["DROP VIEW IF EXISTS game.v_daily_revenue"], checks=[
        (4, "day, revenue and payers are right",
         lambda c: c.same("SELECT day, revenue, payers FROM game.v_daily_revenue",
                          "SELECT toDate(paid_at), sum(amount), uniqExact(player_id) FROM lab3.revenue GROUP BY 1")),
        (4, "running_total is right and rows are in date order",
         lambda c: c.same("SELECT day, running_total FROM game.v_daily_revenue",
                          "SELECT d, sum(r) OVER (ORDER BY d) FROM (SELECT toDate(paid_at) AS d, sum(amount) AS r FROM lab3.revenue GROUP BY d) ORDER BY d", ordered=True)),
    ]),
    7: dict(title="Dictionary from a file", drop=["DROP VIEW IF EXISTS game.v_rarity_revenue", "DROP DICTIONARY IF EXISTS game.dict_items"], checks=[
        (3, "game.dict_items returns item_name and rarity",
         lambda c: c.same("SELECT dictGet('game.dict_items', 'item_name', toUInt64(5)), dictGet('game.dict_items', 'rarity', toUInt64(5))",
                          "SELECT item_name, rarity FROM file('items.csv', 'CSVWithNames') WHERE item_id = 5")),
        (5, "game.v_rarity_revenue returns the right rows",
         lambda c: c.same("SELECT * FROM game.v_rarity_revenue",
                          "SELECT if(i.rarity = '', 'unknown', i.rarity), sum(s.price), count() FROM lab3.item_sales s "
                          "LEFT JOIN file('items.csv', 'CSVWithNames', 'item_id UInt64, item_name String, rarity String') i ON i.item_id = s.item_id GROUP BY 1")),
    ]),
    8: dict(title="Materialized view with several aggregate states",
            drop=["DROP VIEW IF EXISTS game.mv_match_stats SYNC", "DROP VIEW IF EXISTS game.v_match_stats",
                  "DROP TABLE IF EXISTS game.match_stats SYNC"], checks=[
        (2, "game.match_stats is an AggregatingMergeTree ordered by (game_id, day)",
         lambda c: c.engine("game.match_stats") == "AggregatingMergeTree" and c.key("game.match_stats") == ["game_id", "day"]),
        (3, "game.mv_match_stats writes from lab3.matches to it",
         lambda c: c.mv_into("game.mv_match_stats", "game.match_stats", "lab3.matches")),
        (1, "lab3.matches_new was inserted into lab3.matches once", lambda c: c.one("SELECT count() FROM lab3.matches") == 220000),
        (4, "game.v_match_stats covers old and new matches",
         lambda c: c.one("SELECT count() FROM lab3.matches") == 220000 and
         c.same("SELECT * FROM game.v_match_stats",
                "SELECT game_id, toDate(ended_at), uniqExact(player_id), avg(duration_s), max(score) FROM lab3.matches GROUP BY 1, 2")),
    ]),
    9: dict(title="Aggregating projection", checks=[
        (2, "projection p_game_day exists and aggregates",
         lambda c: c.one("SELECT count() FROM system.projections WHERE database='lab3' AND table='transactions' AND name='p_game_day' AND type='Aggregate'") == 1),
        (3, "it is materialized for the existing data", lambda c: c.projection_complete("lab3.transactions", "p_game_day")),
        (3, "the query uses it",
         lambda c: c.uses("SELECT game_id, toDate(ts) AS day, sum(amount), count() FROM lab3.transactions GROUP BY game_id, day", "p_game_day")),
    ]),
    10: dict(title="Pick the right skipping index for each column", checks=[
        (2, "idx_started of type minmax exists", lambda c: c.index("lab3.sessions", "idx_started", "minmax")),
        (2, "idx_started prunes granules of the existing data",
         lambda c: c.reads_at_most("lab3.sessions", "started_at >= '2025-02-01 00:00:00' AND started_at < '2025-02-01 01:00:00'", 0.05)),
        (2, "idx_server of type set exists", lambda c: c.index("lab3.sessions", "idx_server", "set")),
        (2, "idx_server prunes granules of the existing data",
         lambda c: c.reads_at_most("lab3.sessions", "server = (SELECT any(server) FROM lab3.sessions WHERE session_id = 1)", 0.35)),
    ]),
    11: dict(title="Upserts and deletes with ReplacingMergeTree",
             drop=["DROP VIEW IF EXISTS game.v_profiles", "DROP TABLE IF EXISTS game.profiles SYNC"], checks=[
        (4, "game.profiles is a ReplacingMergeTree(version, is_deleted) ordered by player_id",
         lambda c: "ReplacingMergeTree(version, is_deleted)" in c.table("game.profiles")["engine_full"] and c.key("game.profiles") == ["player_id"]),
        (5, "game.v_profiles returns the current, not deleted players",
         lambda c: c.dedups_on_read("game.v_profiles") and c.same("SELECT player_id, nickname, level FROM game.v_profiles", LIVE)
         and c.right_before_merges("game.v_profiles", "game.profiles", "lab3.player_changes", LIVE)),
    ]),
    12: dict(title="Apply a new snapshot with CollapsingMergeTree",
             drop=["DROP VIEW IF EXISTS game.v_score_summary", "DROP TABLE IF EXISTS game.scores SYNC"], checks=[
        (2, "game.scores is a CollapsingMergeTree(sign) ordered by player_id",
         lambda c: "CollapsingMergeTree(sign)" in c.table("game.scores")["engine_full"] and c.key("game.scores") == ["player_id"]),
        (3, "after collapsing it equals lab3.scores_tuesday",
         lambda c: c.same_data(("player_id, score", "game.scores FINAL"), ("player_id, score", "lab3.scores_tuesday"))),
        (1, "only changed or new players were written again",
         lambda c: c.one("SELECT count() BETWEEN 21000 AND 31000 FROM game.scores") == 1),
        (3, "game.v_score_summary returns the right totals",
         lambda c: c.same("SELECT * FROM game.v_score_summary", "SELECT count(), sum(score) FROM lab3.scores_tuesday")),
    ]),
}
