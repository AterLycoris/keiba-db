#!/usr/bin/env python3
"""JRDB構造の取り込み（2027-01-02 ゼット指示「全部取り入れたい」）。

1. 安定ID: horses.blood_reg_no / jockeys・trainersマスタ / racesの場コード・回・日
2. コード化: codes表（JRDBコード表準拠）+ races.going_code等へのbackfill
3. 前日情報: race_horse_forecast（指数・調教・展開予想。事実と分離）
4. 騎手・調教師マスタ化: 既存の文字列から生成し、entries/horsesへIDを付ける

冪等。再実行しても壊れない。既存値は上書きしない（NULLの所だけ埋める）。
"""
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "keiba.sqlite3"

CODES = {
    "running_style": {"1": "逃げ", "2": "先行", "3": "差し", "4": "追込", "5": "好位差し", "6": "自在"},
    "distance_aptitude": {"1": "短距離", "2": "中距離", "3": "長距離", "5": "マイル", "6": "万能"},
    "trend": {"1": "AA", "2": "A", "3": "B", "4": "C", "5": "?"},
    "training_arrow": {"1": "デキ抜群", "2": "上昇", "3": "平行線", "4": "やや下降気味", "5": "デキ落ち"},
    "stable_eval": {"1": "超強気", "2": "強気", "3": "現状維持", "4": "弱気"},
    "heavy_aptitude": {"1": "得意", "2": "普通", "3": "苦手"},
    "going": {"10": "良", "11": "速良", "12": "遅良", "20": "稍重", "21": "速稍重", "22": "遅稍重",
              "30": "重", "31": "速重", "32": "遅重", "40": "不良", "41": "速不良", "42": "遅不良"},
    "weather": {"1": "晴", "2": "曇", "3": "小雨", "4": "雨", "5": "小雪", "6": "雪"},
    "grade": {"1": "GⅠ", "2": "GⅡ", "3": "GⅢ", "4": "重賞", "5": "特別", "6": "L"},
    "condition": {"04": "1勝クラス", "08": "2勝クラス", "15": "3勝クラス",
                  "A1": "新馬", "A2": "未出走", "A3": "未勝利", "OP": "オープン"},
    "weight_type": {"1": "ハンデ", "2": "別定", "3": "馬齢", "4": "定量"},
    "abnormal": {"0": "異常なし", "1": "取消", "2": "除外", "3": "中止", "4": "失格", "5": "降着", "6": "再騎乗"},
    "course_position": {"1": "最内", "2": "内", "3": "中", "4": "外", "5": "大外"},
    "body_condition": {"1": "太い", "2": "余裕", "3": "良い", "4": "普通", "5": "細い", "6": "張り", "7": "緩い"},
    "temperament": {"1": "状態良", "2": "平凡", "3": "不安定", "4": "イレ込", "5": "気合良",
                    "6": "気不足", "7": "チャカ", "8": "イレチ"},
    "sex": {"1": "牡", "2": "牝", "3": "せん"},
    "coat_color": {"01": "栗毛", "02": "栃栗毛", "03": "鹿毛", "04": "黒鹿毛", "05": "青鹿毛",
                   "06": "青毛", "07": "芦毛", "08": "栗粕毛", "09": "鹿粕毛", "10": "青粕毛", "11": "白毛"},
    "rest_reason": {"01": "放牧", "02": "放牧(故障・骨折等)", "03": "放牧(不安・ソエ等)",
                    "04": "放牧(病気)", "05": "放牧(再審査)", "06": "放牧(出走停止)", "07": "放牧(手術)",
                    "11": "調整", "12": "調整(故障・骨折等)", "13": "調整(不安・ソエ等)",
                    "14": "調整(病気)", "15": "調整(再審査)", "16": "調整(出走停止)", "21": "その他"},
    "racecourse": {"01": "札幌", "02": "函館", "03": "福島", "04": "新潟", "05": "東京", "06": "中山",
                   "07": "中京", "08": "京都", "09": "阪神", "10": "小倉",
                   "23": "門別", "25": "盛岡", "26": "水沢", "33": "浦和", "34": "船橋", "35": "大井",
                   "36": "川崎", "37": "金沢", "38": "笠松", "39": "名古屋", "41": "園田", "42": "姫路",
                   "45": "高知", "46": "佐賀"},
}

GOING_MAP = {"良": "10", "稍重": "20", "重": "30", "不良": "40", "標準": "10", "Standard": "10",
             "Good": "10", "Good To Firm": "10", "Good To Soft": "20", "Soft": "30", "Very Soft": "40"}
WEATHER_MAP = {"晴": "1", "曇": "2", "小雨": "3", "雨": "4", "小雪": "5", "雪": "6"}
GRADE_MAP = {"GⅠ": "1", "GⅡ": "2", "GⅢ": "3", "JpnⅠ": "1", "JpnⅡ": "2", "JpnⅢ": "3",
             "J・GⅠ": "1", "J・GⅡ": "2", "J・GⅢ": "3", "重賞": "4", "L": "6", "リステッド": "6"}
CONDITION_MAP = {"1勝クラス": "04", "2勝クラス": "08", "3勝クラス": "15",
                 "新馬": "A1", "未勝利": "A3", "OP": "OP", "オープン": "OP"}
COURSE_MAP = {v: k for k, v in CODES["racecourse"].items()}


def add_column(con, table, col, decl):
    cols = [r[1] for r in con.execute(f"PRAGMA table_info({table})")]
    if col not in cols:
        con.execute(f"ALTER TABLE {table} ADD COLUMN {col} {decl}")


def main():
    con = sqlite3.connect(DB)
    con.execute("PRAGMA foreign_keys=ON")

    # --- 1. 安定ID ---
    add_column(con, "horses", "blood_reg_no", "TEXT")       # 血統登録番号
    add_column(con, "horses", "trainer_id", "INTEGER REFERENCES trainers(trainer_id)")
    add_column(con, "races", "course_code", "TEXT")         # JRDB場コード
    add_column(con, "races", "kai", "INTEGER")              # 回
    add_column(con, "races", "nichi", "INTEGER")            # 日
    add_column(con, "race_entries", "jockey_id", "INTEGER REFERENCES jockeys(jockey_id)")

    # --- 2. コード化 ---
    add_column(con, "races", "going_code", "TEXT")
    add_column(con, "races", "weather_code", "TEXT")
    add_column(con, "races", "grade_code", "TEXT")
    add_column(con, "races", "condition_code", "TEXT")
    add_column(con, "races", "weight_type_code", "TEXT")
    add_column(con, "race_results", "abnormal_code", "TEXT")
    con.execute("""CREATE TABLE IF NOT EXISTS codes (
      category TEXT NOT NULL, code TEXT NOT NULL, label TEXT NOT NULL,
      source TEXT, PRIMARY KEY (category, code))""")
    for cat, table in CODES.items():
        for code, label in table.items():
            con.execute("INSERT OR IGNORE INTO codes VALUES (?,?,?,?)",
                        (cat, code, label, "JRDBデータコード表 https://jrdb.com/data_introduction/jrdb_code.html"))

    for text, code in GOING_MAP.items():
        con.execute("UPDATE races SET going_code=? WHERE going=? AND going_code IS NULL", (code, text))
    for text, code in WEATHER_MAP.items():
        con.execute("UPDATE races SET weather_code=? WHERE weather=? AND weather_code IS NULL", (code, text))
    for text, code in GRADE_MAP.items():
        con.execute("UPDATE races SET grade_code=? WHERE grade_class=? AND grade_code IS NULL", (code, text))
    for text, code in CONDITION_MAP.items():
        con.execute("UPDATE races SET condition_code=? WHERE grade_class=? AND condition_code IS NULL", (code, text))
    for name, code in COURSE_MAP.items():
        con.execute("UPDATE races SET course_code=? WHERE racecourse=? AND course_code IS NULL", (code, name))

    # --- 4. 騎手・調教師マスタ ---
    con.execute("""CREATE TABLE IF NOT EXISTS jockeys (
      jockey_id INTEGER PRIMARY KEY AUTOINCREMENT,
      name TEXT NOT NULL UNIQUE, jrdb_code TEXT, affiliation TEXT,
      starts INTEGER, wins INTEGER, win_rate REAL, place_rate REAL,
      verified_at TEXT, source_url TEXT, note TEXT,
      created_at TEXT NOT NULL DEFAULT (datetime('now')),
      updated_at TEXT NOT NULL DEFAULT (datetime('now')))""")
    con.execute("""CREATE TABLE IF NOT EXISTS trainers (
      trainer_id INTEGER PRIMARY KEY AUTOINCREMENT,
      name TEXT NOT NULL UNIQUE, jrdb_code TEXT, affiliation TEXT,
      starts INTEGER, wins INTEGER, win_rate REAL, place_rate REAL,
      verified_at TEXT, source_url TEXT, note TEXT,
      created_at TEXT NOT NULL DEFAULT (datetime('now')),
      updated_at TEXT NOT NULL DEFAULT (datetime('now')))""")
    con.execute("""INSERT OR IGNORE INTO jockeys (name)
      SELECT DISTINCT jockey FROM race_entries WHERE jockey IS NOT NULL AND jockey<>''""")
    con.execute("""INSERT OR IGNORE INTO trainers (name)
      SELECT DISTINCT trainer FROM horses WHERE trainer IS NOT NULL AND trainer<>''""")
    con.execute("""UPDATE race_entries SET jockey_id =
      (SELECT jockey_id FROM jockeys WHERE jockeys.name = race_entries.jockey)
      WHERE jockey_id IS NULL AND jockey IS NOT NULL""")
    con.execute("""UPDATE horses SET trainer_id =
      (SELECT trainer_id FROM trainers WHERE trainers.name = horses.trainer)
      WHERE trainer_id IS NULL AND trainer IS NOT NULL""")

    # --- 3. 前日情報（指数・調教・展開予想。事実表とは分離） ---
    con.execute("""CREATE TABLE IF NOT EXISTS race_horse_forecast (
      forecast_id INTEGER PRIMARY KEY AUTOINCREMENT,
      race_id INTEGER NOT NULL REFERENCES races(race_id),
      horse_id INTEGER NOT NULL REFERENCES horses(horse_id),
      captured_at TEXT NOT NULL,          -- 取得日時。時点の違う指数を混ぜない
      idm REAL, jockey_index REAL, info_index REAL, total_index REAL,
      training_index REAL, stable_index REAL, gekisou_index REAL,
      base_odds REAL, base_popularity INTEGER,
      running_style_code TEXT, distance_aptitude_code TEXT, trend_code TEXT,
      training_arrow_code TEXT, stable_eval_code TEXT, hoof_code TEXT,
      heavy_aptitude_code TEXT, class_code TEXT,
      pace_forecast TEXT,                 -- H/M/S
      ten_index REAL, pace_index REAL, agari_index REAL, position_index REAL,
      mid_position INTEGER, mid_diff REAL, mid_course_code TEXT,
      last3f_position INTEGER, last3f_diff REAL, last3f_course_code TEXT,
      goal_position INTEGER, goal_diff REAL, goal_course_code TEXT,
      transport_type TEXT, rest_reason_code TEXT, stable_rank TEXT,
      author TEXT, source_url TEXT, note TEXT,
      created_at TEXT NOT NULL DEFAULT (datetime('now')),
      UNIQUE (race_id, horse_id, captured_at))""")

    con.commit()
    for t in ["codes", "jockeys", "trainers", "race_horse_forecast"]:
        print(t, con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0])
    for col in ["going_code", "weather_code", "grade_code", "condition_code", "course_code"]:
        print("races." + col, con.execute(
            f"SELECT COUNT({col}) FROM races").fetchone()[0], "/", con.execute(
            "SELECT COUNT(*) FROM races").fetchone()[0])
    print("entries.jockey_id", con.execute(
        "SELECT COUNT(jockey_id) FROM race_entries").fetchone()[0])
    print("horses.trainer_id", con.execute(
        "SELECT COUNT(trainer_id) FROM horses").fetchone()[0])
    con.close()


if __name__ == "__main__":
    main()
