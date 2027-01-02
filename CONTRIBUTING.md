# 競馬データベース 更新手順（共同編集者向け）

正本は `data/keiba.sqlite3`。Pages（https://aterlycoris.github.io/keiba-db/）は
`docs/` のHTMLが `docs/keiba.sqlite3` をブラウザ内で直接読む形。
現在の件数と更新日時は `docs/export/meta.json` で確認できる。

## 更新の流れ

1. 追加・修正分を「取り込みJSON」にまとめる（形式は下記）。
2. リポジトリをcloneし、JSONを `data/incoming/` に置く。
3. `python3 scripts/update.py data/incoming/<file>.json --push --message "内容"`
   を実行する。取り込み → export書き出し → docs/site差し替え →
   更新前後の件数比較（減っていたら止まる）→ commit & push まで自動。
4. push後、Pagesの `export/meta.json` の `exported_at` と件数が
   変わったことを確認してから「反映済み」と言う。

SQLiteファイル（.sqlite3）を直接編集してpushしないこと。
バイナリは競合解決ができないため、必ず取り込みJSON経由にする。
作業前に必ず `git pull` して最新の正本から始める。

## 取り込みJSONの形式

全部任意。必要な分だけ入れる。

```json
{
  "horses":  [{"name": "馬名", "sex": "牡", "birth_date": "2022-03-21",
               "sire": "父", "dam": "母", "trainer": "調教師",
               "status": "現役", "source_url": "出典URL", "verified_at": "2027-01-02"}],
  "races":   [{"race_date": "2027-01-04", "racecourse": "中山", "race_number": 11,
               "race_name": "中山金杯", "grade": "GⅢ", "surface": "芝",
               "distance_m": 2000, "weather": "晴", "going": "良",
               "source_url": "出典URL", "verified_at": "2027-01-02"}],
  "entries": [{"race_date": "2027-01-04", "racecourse": "中山", "race_name": "中山金杯",
               "horse_name": "馬名", "bracket": 1, "horse_number": 1,
               "jockey": "騎手名", "weight_kg": 57.0}],
  "results": [{"race_date": "2027-01-04", "racecourse": "中山", "race_name": "中山金杯",
               "horse_name": "馬名", "finish": 1, "time_text": "1:59.0",
               "margin_text": "", "last3f": 34.5, "passing_text": "5-5-3-2"}],
  "odds":    [{"race_date": "2027-01-04", "racecourse": "中山", "race_name": "中山金杯",
               "bet_type": "単勝", "combination": "1", "odds": 4.0,
               "captured_at": "2027-01-04T15:00:00+09:00"}],
  "payouts": [{"race_date": "2027-01-04", "racecourse": "中山", "race_name": "中山金杯",
               "bet_type": "単勝", "combination": "1", "payout_yen": 400}],
  "sources": [{"url": "出典URL", "title": "媒体名・記事名",
               "target_type": "race", "target_ref": "2027-01-04 中山 中山金杯",
               "is_primary": 1, "captured_at": "2027-01-02", "note": ""}],
  "horse_profiles":   [{"horse_name": "馬名", "strengths": "得意不得意",
                        "analysis": "分析", "remarks": "備考（出典付き）",
                        "author": "書き手名", "updated_at": "2027-01-02"}],
  "horse_race_notes": [{"horse_name": "馬名", "race_date": "2027-01-04",
                        "racecourse": "中山", "race_name": "中山金杯",
                        "win_reason": "勝利理由", "lose_reason": "敗北理由",
                        "special_note": "特記", "author": "書き手名",
                        "updated_at": "2027-01-02",
                        "lose_tags": "タグ1,タグ2", "running_style": "先行"}],
  "pedigree":      [{"name": "馬名", "name_en": "English Name", "birth_date": "2022-03-21",
                     "sire_name": "父", "dam_name": "母"}],
  "race_profiles": [{"race_date": "2027-01-04", "racecourse": "中山",
                     "race_name": "中山金杯",
                     "analysis": "ラベル: 値\nラベル: 値（出典のある事実のみ）",
                     "author": "書き手名", "updated_at": "2027-01-02"}]
}
```

実例は `data/` 配下の既存JSON（`analysis_kinpai1.json` 等）を参照。

## ルール

- **一次情報と分析を分ける。** 事実表（horses/races/entries/results/odds/payouts）に
  入れるのは出典のある事実だけ。評価・推測・買い目は入れない。
  分析は horse_profiles / horse_race_notes / race_profiles 側に書き手名付きで。
- **出典必須。** 事実には `source_url` と `verified_at`（確認日）を付ける。
  レース分析は「ラベル: 値」形式で、出典行に媒体名・日付・URLを明記。
  教訓・主観は入れない。
- **未確認は null。** 推測で埋めない。馬番未確認のオッズ行は作らない
  （combination必須のため）。
- **同一性キー。** レースは「日付＋会場＋ラウンド＋芝/ダート/障害＋距離」、
  出走はレース＋馬。同じキーの登録は新規追加でなく更新になる
  （旧行は履歴表へ自動で落ちる）。既存レースはDBの `race_name` 表記を
  そのまま転記する（表記ゆれで重複行が増えるため）。
- **削除しない。** 引退は `status` で表す。重複行の統合は事前に相談。
- **脚質**は明示がなければ「（えーくん予測）」のように予測と分かる形で。
  書き手が違う場合は「（○○予測）」。
- **理由の付け方。** 1着=勝利理由のみ、2〜3着=両方、4着以下=敗北理由のみ。
  着順なし（取消・除外・中止等）は経緯を出典付きで。
- `surface` は「芝」「ダート」「障害」または null のみ。
  `horses.sex` は「牡/牝/せん」のみ。`lose_tags` はカンマ区切り文字列。

## コード表（JRDB準拠、2027-01-02追加）

`codes` 表にカテゴリ別のコードとラベルが入っている
（running_style / going / weather / grade / condition / abnormal /
course_position / body_condition / temperament / rest_reason / racecourse 等）。
出典はJRDBデータコード表 https://jrdb.com/data_introduction/jrdb_code.html 。

- races には `going_code` `weather_code` `grade_code` `condition_code`
  `course_code`（場コード）`kai`（回）`nichi`（日）`weight_type_code` がある。
  テキスト表記（going等）と併記し、コードが分かる場合は両方入れる。
- horses には `blood_reg_no`（血統登録番号）と `trainer_id`、
  race_entries には `jockey_id` がある。騎手・調教師は
  `jockeys` / `trainers` マスタ（jrdb_code・所属・成績の欄あり）。
  新しい騎手・調教師名が出たらマスタにも足す（略記は寄せ先を確認してから）。
- `race_horse_forecast` は前日情報（IDM等の指数・調教・展開予想）の置き場。
  事実表とは分離し、`captured_at`（取得日時）で時点を区別する。
  指数の出所（自前計算か外部か）を `author` / `source_url` に明記する。

## 既知の残件

- 重複表記のレース行21件（キングジョージ等）と「ストレイト／ストレート」の
  同一馬とみられる別行は、寄せ先の判断待ち。勝手に統合しない。
- 払戻券種表記の旧行6件（「3連複」「3連単」）は統一可否が未回答のため保留。
