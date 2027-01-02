"""DB更新の入口。ここを通せば諸々が更新される。

使い方:
  python3 scripts/update.py <取り込みJSON> [--push] [--message "コミット文"]

取り込みJSONの形式（全部任意、必要な分だけ）:
  {"horses":[...], "races":[...], "entries":[...], "results":[...],
   "odds":[...], "payouts":[...], "sources":[...],
   "horse_profiles":[...], "horse_race_notes":[...]}

やること:
  1. 更新前の件数を記録
  2. SQL正本へ取り込み（メイン表は履歴表へ旧行を落としてから更新）
  3. 分析側（horse_profiles / horse_race_notes）も取り込み
  4. data-export/*.json を書き出し
  5. docs/ と site/ の keiba.sqlite3 を差し替え（Pagesはこれを読む）
  6. スペース取り込み用JSONを /tmp/keiba-import.json に生成
  7. 更新前後の件数比較（減っていたら警告して止める＝ダウングレード確認）
  8. --push 指定時のみ git commit & push（Pages反映）
"""
import json
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import db as keibadb  # noqa: E402

TABLES = ["horses", "races", "race_entries", "race_results",
          "odds_snapshots", "payouts", "sources",
          "horse_profiles", "horse_race_notes", "pedigree", "race_profiles",
          "codes", "jockeys", "trainers", "race_horse_forecast"]


def counts() -> dict:
    con = sqlite3.connect(ROOT / "data" / "keiba.sqlite3")
    out = {}
    for t in TABLES:
        try:
            out[t] = con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        except sqlite3.OperationalError:
            out[t] = 0
    con.close()
    return out


def main() -> int:
    args = sys.argv[1:]
    push = "--push" in args
    message = "競馬DB更新"
    if "--message" in args:
        i = args.index("--message")
        message = args[i + 1]
        args = args[:i] + args[i + 2:]
    args = [a for a in args if a != "--push"]
    if not args:
        print(__doc__)
        return 1
    src = Path(args[0])

    before = counts()
    keibadb.init_db()
    result = keibadb.import_json(src)

    payload = json.loads(src.read_text(encoding="utf-8"))
    con = sqlite3.connect(ROOT / "data" / "keiba.sqlite3")
    for p in payload.get("horse_profiles", []):
        con.execute(
            "INSERT OR REPLACE INTO horse_profiles VALUES (?,?,?,?,?,?)",
            (p["horse_name"], p.get("strengths"), p.get("analysis"),
             p.get("remarks"), p.get("author"), p.get("updated_at")))
    for n in payload.get("horse_race_notes", []):
        con.execute(
            "INSERT OR REPLACE INTO horse_race_notes VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (n["horse_name"], n["race_date"], n["racecourse"], n["race_name"],
             n.get("win_reason"), n.get("lose_reason"), n.get("special_note"),
             n.get("author"), n.get("updated_at"),
             n.get("lose_tags"), n.get("running_style")))
    for pd in payload.get("pedigree", []):
        # 同一性: 日本名・英名・生年月日のどれかで同じ馬なら同じ行に寄せる
        row = con.execute(
            "SELECT name FROM pedigree WHERE name=? "
            "OR (? IS NOT NULL AND name_en=?) "
            "OR (? IS NOT NULL AND name=?) "
            "OR (? IS NOT NULL AND birth_date=? AND (name=? OR name_en=?))",
            (pd["name"], pd.get("name_en"), pd.get("name_en"),
             pd.get("name_en"), pd.get("name_en"),
             pd.get("birth_date"), pd.get("birth_date"),
             pd["name"], pd.get("name_en"))).fetchone()
        key = row[0] if row else pd["name"]
        cols = ["name", "name_en", "birth_date", "sire_name", "sire_name_en",
                "sire_birth_date", "dam_name", "dam_name_en",
                "dam_birth_date", "verified_at", "source_url", "updated_at"]
        vals = [key] + [pd.get(c) for c in cols[1:]]
        if row:
            sets = ", ".join(f"{c}=COALESCE(?, {c})" for c in cols[1:])
            con.execute(f"UPDATE pedigree SET {sets} WHERE name=?",
                        vals[1:] + [key])
        else:
            con.execute(
                f"INSERT INTO pedigree ({', '.join(cols)}) "
                f"VALUES ({', '.join('?' for _ in cols)})", vals)
    for rp in payload.get("race_profiles", []):
        con.execute(
            "INSERT OR REPLACE INTO race_profiles VALUES (?,?,?,?,?,?)",
            (rp["race_date"], rp["racecourse"], rp["race_name"],
             rp.get("analysis"), rp.get("author"), rp.get("updated_at")))
    con.commit()
    con.close()
    result["horse_profiles"] = len(payload.get("horse_profiles", []))
    result["horse_race_notes"] = len(payload.get("horse_race_notes", []))
    result["pedigree"] = len(payload.get("pedigree", []))
    result["race_profiles"] = len(payload.get("race_profiles", []))

    keibadb.export_json()
    # Pagesから直接取れる形: docs/export/ にJSONとCSVを置く
    import csv as _csv
    exp = ROOT / "docs" / "export"
    exp.mkdir(parents=True, exist_ok=True)
    for jf in (ROOT / "data-export").glob("*.json"):
        shutil.copy(jf, exp / jf.name)
        rows = json.loads(jf.read_text(encoding="utf-8"))
        if isinstance(rows, list) and rows:
            cols = list(rows[0].keys())
            with open(exp / (jf.stem + ".csv"), "w", newline="", encoding="utf-8") as f:
                w = _csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
                w.writeheader()
                for r in rows:
                    w.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in cols})
    for d in ["docs", "site"]:
        shutil.copy(ROOT / "data" / "keiba.sqlite3",
                    ROOT / d / "keiba.sqlite3")

    space = {}
    for t in ["horses", "races", "race_entries", "race_results", "odds_snapshots", "payouts",
              "sources", "horse_profiles", "horse_race_notes", "pedigree", "race_profiles",
          "codes", "jockeys", "trainers", "race_horse_forecast"]:
        space[t] = json.loads(
            (ROOT / "data-export" / f"{t}.json").read_text(encoding="utf-8"))
    space["meta"] = json.loads(
        (ROOT / "data-export" / "meta.json").read_text(encoding="utf-8"))
    Path("/tmp/keiba-import.json").write_text(
        json.dumps(space, ensure_ascii=False), encoding="utf-8")

    after = counts()
    print("取り込み:", result)
    print("件数 before -> after:")
    downgrade = False
    for t in TABLES:
        mark = ""
        if after[t] < before[t]:
            mark = "  ← 減っている（ダウングレード疑い）"
            downgrade = True
        print(f"  {t}: {before[t]} -> {after[t]}{mark}")
    if downgrade:
        print("件数が減ったため push せず止めます。内容を確認してください。")
        return 2

    if push:
        subprocess.run(["git", "add", "-A"], cwd=ROOT, check=True)
        subprocess.run(
            ["git", "-c", "user.name=えーくん",
             "-c", "user.email=aaakun@muse.ai",
             "commit", "-q", "-m", message], cwd=ROOT, check=True)
        subprocess.run(["git", "push", "-q"], cwd=ROOT, check=True)
        print("push済み（Pages反映は数十秒〜）")
    print("スペースへは /tmp/keiba-import.json を importData で渡す")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
