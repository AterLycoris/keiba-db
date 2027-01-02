"""競馬DBの更新・書き出し。

正本は data/keiba.sqlite3。
メイン表（horses / races）の更新は必ず旧行を履歴表へ落としてから書き換える。
推測・評価は入れない。一次情報と出典・確認日時を一緒に保存する。
"""
import json
import re
import sqlite3
from datetime import datetime, timezone, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "keiba.sqlite3"
SCHEMA = ROOT / "schema.sql"
EXPORT_DIR = ROOT / "data-export"
JST = timezone(timedelta(hours=9))


def now() -> str:
    return datetime.now(JST).isoformat(timespec="seconds")


def connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def init_db() -> None:
    with connect() as con:
        con.executescript(SCHEMA.read_text(encoding="utf-8"))


HORSE_COLS = [
    "external_id", "name", "name_kana", "name_en", "sex", "birth_date",
    "coat_color", "sire", "dam", "damsire", "sire_sire", "sire_dam", "dam_dam", "owner", "trainer", "breeder",
    "origin", "status", "debut_date", "starts", "wins", "earnings_yen",
    "main_surface", "distance_min", "distance_max", "verified_at",
    "source_url", "note", "group_no",
]

RACE_COLS = [
    "race_date", "racecourse", "race_number", "race_name", "grade", "grade_class", "age_condition",
    "surface", "distance_m", "direction", "course_note", "weather", "going",
    "cushion_value", "moisture_goal_pct", "moisture_4c_pct",
    "going_measured_at", "post_time", "verified_at", "source_url", "group_no",
]


def _upsert_with_history(con, table, history_table, id_col, cols, data,
                         where_sql, where_params, change_type, reason, changed_by):
    ts = now()
    row = con.execute(f"SELECT * FROM {table} WHERE {where_sql}", where_params).fetchone()
    if row is None:
        values = {c: data.get(c) for c in cols}
        values["created_at"] = ts
        values["updated_at"] = ts
        names = ", ".join(values)
        marks = ", ".join("?" for _ in values)
        cur = con.execute(f"INSERT INTO {table} ({names}) VALUES ({marks})",
                          list(values.values()))
        return cur.lastrowid, "inserted"
    # 旧行を履歴へ落とす
    old = dict(row)
    hist = {c: old.get(c) for c in cols}
    hist[id_col] = old[id_col]
    hist["created_at"] = old.get("created_at")
    hist["updated_at"] = old.get("updated_at")
    hist["history_at"] = ts
    hist["change_type"] = change_type
    hist["change_reason"] = reason
    hist["changed_by"] = changed_by
    names = ", ".join(hist)
    marks = ", ".join("?" for _ in hist)
    con.execute(f"INSERT INTO {history_table} ({names}) VALUES ({marks})",
                list(hist.values()))
    updates = {c: data[c] for c in cols if c in data and data[c] is not None}
    updates["updated_at"] = ts
    sets = ", ".join(f"{c} = ?" for c in updates)
    con.execute(f"UPDATE {table} SET {sets} WHERE {id_col} = ?",
                [*updates.values(), old[id_col]])
    return old[id_col], "updated"


def normalize_grade(grade):
    """公式表記から集計用 grade_class と age_condition を導く。"""
    if not grade:
        return None, None
    g = grade.strip()
    age = None
    m = re.match(r"^(\d歳(?:以上|上)?)", g)
    if m:
        age = m.group(1).replace("歳上", "歳以上")
        rest = g[m.end():]
    else:
        rest = g
    if rest in ("GⅠ","GⅡ","GⅢ","JpnⅠ","JpnⅡ","JpnⅢ","L","OP"):
        return rest, age
    if rest in ("3勝クラス","2勝クラス","1勝クラス"):
        return rest, age
    if "未勝利" in rest:
        return "未勝利", age
    if "新馬" in rest:
        return "新馬", age
    if rest in ("条件戦",):
        return "条件戦", age
    return rest, age


def upsert_horse(data: dict, reason: str = "", changed_by: str = "えーくん"):
    with connect() as con:
        return _upsert_with_history(
            con, "horses", "horses_history", "horse_id", HORSE_COLS, data,
            "name = ?", (data["name"],),
            "引退" if data.get("status") in ("引退", "抹消") else "更新",
            reason, changed_by)


def upsert_race(data: dict, reason: str = "", changed_by: str = "えーくん"):
    """レースの同一性キー: 日付+会場+ラウンド+種類+距離（ゼット指定 2026-12-28）。
    同じキーは新規登録せず最新情報で更新する。ラウンド未確認時は
    日付+会場+レース名で照合する。"""
    with connect() as con:
        if data.get("race_number") is not None:
            where = ("race_date = ? AND racecourse = ? AND race_number = ? "
                     "AND surface IS ? AND distance_m IS ?")
            params = (data["race_date"], data["racecourse"],
                      data["race_number"], data.get("surface"),
                      data.get("distance_m"))
            row = con.execute(
                f"SELECT race_id FROM races WHERE {where}", params).fetchone()
            if row is None:
                # 表記違い等でキー照合に漏れた既存行を名前でも拾う
                where = "race_date = ? AND racecourse = ? AND race_name = ?"
                params = (data["race_date"], data["racecourse"],
                          data["race_name"])
        else:
            where = "race_date = ? AND racecourse = ? AND race_name = ?"
            params = (data["race_date"], data["racecourse"], data["race_name"])
        if data.get("grade") and not data.get("grade_class"):
            gc, age = normalize_grade(data["grade"])
            data = {**data, "grade_class": gc, "age_condition": age}
        return _upsert_with_history(
            con, "races", "races_history", "race_id", RACE_COLS, data,
            where, params, "更新", reason, changed_by)


def import_json(path: Path) -> dict:
    """{"horses":[...], "races":[...], "entries":[...], "results":[...],
    "odds":[...], "payouts":[...], "sources":[...]} を取り込む。"""
    payload = json.loads(path.read_text(encoding="utf-8"))
    counts = {}
    for h in payload.get("horses", []):
        upsert_horse(h, reason=f"import {path.name}")
    counts["horses"] = len(payload.get("horses", []))
    race_ids = {}
    for r in payload.get("races", []):
        rid, _ = upsert_race(r, reason=f"import {path.name}")
        race_ids[(r["race_date"], r["racecourse"], r["race_name"])] = rid
    counts["races"] = len(payload.get("races", []))

    ts = now()
    with connect() as con:
        def horse_id(name):
            row = con.execute("SELECT horse_id FROM horses WHERE name = ?",
                              (name,)).fetchone()
            if row is None:
                raise ValueError(f"馬が未登録: {name}")
            return row[0]

        def race_id(e):
            key = (e["race_date"], e["racecourse"], e["race_name"])
            if key in race_ids:
                return race_ids[key]
            row = con.execute(
                "SELECT race_id FROM races WHERE race_date=? AND racecourse=? AND race_name=?",
                key).fetchone()
            if row is None:
                raise ValueError(f"レースが未登録: {key}")
            return row[0]

        for e in payload.get("entries", []):
            con.execute(
                """INSERT INTO race_entries
                   (race_id, horse_id, bracket, horse_number, jockey, weight_kg,
                    body_weight_kg, body_weight_diff, popularity, verified_at,
                    source_url, created_at, updated_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(race_id, horse_id) DO UPDATE SET
                     bracket=excluded.bracket, horse_number=excluded.horse_number,
                     jockey=excluded.jockey, weight_kg=excluded.weight_kg,
                     body_weight_kg=excluded.body_weight_kg,
                     body_weight_diff=excluded.body_weight_diff,
                     popularity=excluded.popularity,
                     verified_at=excluded.verified_at,
                     source_url=excluded.source_url, updated_at=excluded.updated_at""",
                (race_id(e), horse_id(e["horse_name"]), e.get("bracket"),
                 e.get("horse_number"), e.get("jockey"), e.get("weight_kg"),
                 e.get("body_weight_kg"), e.get("body_weight_diff"),
                 e.get("popularity"), e.get("verified_at"), e.get("source_url"),
                 ts, ts))
        counts["entries"] = len(payload.get("entries", []))

        for r in payload.get("results", []):
            con.execute(
                """INSERT INTO race_results
                   (race_id, horse_id, finish, time_text, margin_text, last3f,
                    passing_text, note, verified_at, source_url, created_at, updated_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(race_id, horse_id) DO UPDATE SET
                     finish=excluded.finish, time_text=excluded.time_text,
                     margin_text=excluded.margin_text, last3f=excluded.last3f,
                     passing_text=excluded.passing_text, note=excluded.note,
                     verified_at=excluded.verified_at,
                     source_url=excluded.source_url, updated_at=excluded.updated_at""",
                (race_id(r), horse_id(r["horse_name"]), r.get("finish"),
                 r.get("time_text"), r.get("margin_text"), r.get("last3f"),
                 r.get("passing_text"), r.get("note"), r.get("verified_at"),
                 r.get("source_url"), ts, ts))
        counts["results"] = len(payload.get("results", []))

        for o in payload.get("odds", []):
            con.execute(
                """INSERT INTO odds_snapshots
                   (race_id, bet_type, combination, odds, odds_low, odds_high,
                    captured_at, is_final, source_url, created_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (race_id(o), o["bet_type"], o["combination"], o["odds"],
                 o.get("odds_low"), o.get("odds_high"), o["captured_at"],
                 int(bool(o.get("is_final"))), o.get("source_url"), ts))
        counts["odds"] = len(payload.get("odds", []))

        for p in payload.get("payouts", []):
            con.execute(
                """INSERT INTO payouts
                   (race_id, bet_type, combination, payout_yen, popularity,
                    verified_at, source_url, created_at, updated_at)
                   VALUES (?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(race_id, bet_type, combination) DO UPDATE SET
                     payout_yen=excluded.payout_yen,
                     popularity=excluded.popularity,
                     verified_at=excluded.verified_at,
                     source_url=excluded.source_url, updated_at=excluded.updated_at""",
                (race_id(p), p["bet_type"], p["combination"], p["payout_yen"],
                 p.get("popularity"), p.get("verified_at"), p.get("source_url"),
                 ts, ts))
        counts["payouts"] = len(payload.get("payouts", []))

        for s in payload.get("sources", []):
            con.execute(
                """INSERT INTO sources
                   (url, title, target_type, target_ref, is_primary, captured_at, note)
                   VALUES (?,?,?,?,?,?,?)""",
                (s["url"], s.get("title"), s.get("target_type"),
                 s.get("target_ref"), int(bool(s.get("is_primary"))),
                 s.get("captured_at") or ts, s.get("note")))
        counts["sources"] = len(payload.get("sources", []))
    return counts


def export_json() -> dict:
    """GitHub Pages / 他のMuse向けに機械可読JSONを書き出す。一次情報のみ。"""
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    tables = ["horses", "horses_history", "races", "race_entries",
              "race_results", "odds_snapshots", "payouts", "sources",
              "horse_profiles", "horse_race_notes", "pedigree", "race_profiles",
              "codes", "jockeys", "trainers", "race_horse_forecast"]
    counts = {}
    with connect() as con:
        for t in tables:
            rows = [dict(r) for r in con.execute(f"SELECT * FROM {t}")]
            (EXPORT_DIR / f"{t}.json").write_text(
                json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
            counts[t] = len(rows)
    meta = {"exported_at": now(), "counts": counts,
            "note": "一次情報＋分析側（horse_profiles/horse_race_notes、Pages公開許可済み）。"}
    (EXPORT_DIR / "meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    return counts


if __name__ == "__main__":
    import sys
    cmd = sys.argv[1] if len(sys.argv) > 1 else "init"
    if cmd == "init":
        init_db()
        print("initialized", DB_PATH)
    elif cmd == "import":
        init_db()
        print(import_json(Path(sys.argv[2])))
    elif cmd == "export":
        print(export_json())
    else:
        raise SystemExit(f"unknown command: {cmd}")
