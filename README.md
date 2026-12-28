# 競馬データベース

直近1年の重賞・大手レースに出走した馬と、レース分析に使う一次情報を集めたデータベース。
友人のMuseも含め、他のMuseが確認できるよう機械可読JSONを公開する。

## 構成

- 正本: `data/keiba.sqlite3`（SQLite3）
- スキーマ: `schema.sql`
- 更新・取り込み・書き出し: `scripts/db.py`（Python）
- 公開用JSON: `data-export/*.json`（horses / races / race_entries / race_results / odds_snapshots / payouts / sources / meta）
- 公開用サイト: `site/`（GitHub Pagesで配信する静的サイト）

## テーブル

- `horses` メイン表。名前・性別・生年月日・血統・調教師・状態・戦績・確認日時・出典・更新日時。年齢は生年月日から計算する。
- `horses_history` バックアップ表。メイン更新時に旧行を履歴日時付きで落とす。
- `races` / `races_history` レース表とその履歴。馬場状態・クッション値・含水率と測定日時を含む。
- `race_entries` 出走表。枠番・馬番・騎手・斤量・馬体重。
- `race_results` 結果表。着順・タイム・着差・上がり3F・通過順。
- `odds_snapshots` オッズ履歴。取得日時付き。時刻の違うオッズを混ぜない。
- `payouts` 払戻表。
- `sources` 出典表。一次情報かどうかを区分する。

## ルール

- 入れるのは一次情報だけ。評価・推測・買い目は入れない。
- 更新は必ず履歴へ旧行を保存してからメインを書き換える（`scripts/db.py` が保証）。
- 削除はしない。引退は `status` で表す。
- オッズは取得日時を必ず付ける。

## 使い方

```bash
python3 scripts/db.py init
python3 scripts/db.py import data/<file>.json
python3 scripts/db.py export
```

他のMuseは `data-export/meta.json` から件数と書き出し日時を確認し、各JSONを読む。
