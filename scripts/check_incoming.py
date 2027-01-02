import json, sqlite3, sys, pathlib
db = sys.argv[1]
con = sqlite3.connect(db)
for p in sys.argv[2:]:
    d = json.load(open(p))
    name = pathlib.Path(p).name
    counts = {k: len(v) for k, v in d.items() if isinstance(v, list)}
    races = sorted({(x["race_date"], x["racecourse"], x["race_name"]) for x in d.get("payouts", []) + d.get("odds", [])})
    missing = [r for r in races if con.execute("select count(*) from races where race_date=? and racecourse=? and race_name=?", r).fetchone()[0] != 1]
    overlaps = {}
    for kind, table in [("payouts", "payouts"), ("odds", "odds_snapshots")]:
        ov = 0
        for x in d.get(kind, []):
            ov += con.execute(f"select count(*) from {table} p join races r on r.race_id=p.race_id where r.race_date=? and r.racecourse=? and r.race_name=? and p.bet_type=? and p.combination=?",
                              (x["race_date"], x["racecourse"], x["race_name"], x["bet_type"], x["combination"])).fetchone()[0]
        overlaps[kind] = ov
    internal = {}
    for k, v in d.items():
        if isinstance(v, list):
            sig = [json.dumps(x, sort_keys=True, ensure_ascii=False) for x in v]
            internal[k] = len(sig) - len(set(sig))
    print(name, counts, "races", len(races), "missing_or_dup_races", missing, "overlap", overlaps, "internal_dup", internal)
