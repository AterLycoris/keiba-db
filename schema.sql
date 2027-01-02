-- 競馬データベース スキーマ
-- 正本はSQLite。メイン表の更新時は旧行を履歴表へ落としてから書き換える（scripts/db.py が保証）。
-- 一時的情報（一次情報）と二次的推測は分ける。推測・評価はこのDBに入れない。

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS horses (
  horse_id      INTEGER PRIMARY KEY AUTOINCREMENT,
  external_id   TEXT,                 -- 外部の登録番号等（取れた場合）
  name          TEXT NOT NULL UNIQUE,
  name_kana     TEXT,
  name_en       TEXT,
  sex           TEXT CHECK (sex IN ('牡','牝','せん')),
  birth_date    TEXT,                 -- YYYY-MM-DD。年齢は表示時に計算
  coat_color    TEXT,
  sire          TEXT,
  dam           TEXT,
  damsire       TEXT,
  sire_sire     TEXT,
  sire_dam      TEXT,
  dam_dam       TEXT,
  owner         TEXT,
  trainer       TEXT,
  breeder       TEXT,
  origin        TEXT,
  status        TEXT NOT NULL DEFAULT '現役' CHECK (status IN ('現役','休養中','引退','抹消','不明')),
  debut_date    TEXT,
  starts        INTEGER,
  wins          INTEGER,
  earnings_yen  INTEGER,
  main_surface  TEXT CHECK (main_surface IN ('芝','ダート','両方')),
  distance_min  INTEGER,
  distance_max  INTEGER,
  verified_at   TEXT,                 -- 出典で最後に確認した日時 (ISO8601 JST)
  source_url    TEXT,
  note          TEXT,                 -- 事実の補足のみ。推測・評価は書かない
  group_no      INTEGER CHECK (group_no BETWEEN 1 AND 5),  -- まとめて確認する単位 1〜5
  created_at    TEXT NOT NULL,
  updated_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS horses_history (
  history_id    INTEGER PRIMARY KEY AUTOINCREMENT,
  horse_id      INTEGER NOT NULL,
  external_id   TEXT,
  name          TEXT,
  name_kana     TEXT,
  name_en       TEXT,
  sex           TEXT,
  birth_date    TEXT,
  coat_color    TEXT,
  sire          TEXT,
  dam           TEXT,
  damsire       TEXT,
  owner         TEXT,
  trainer       TEXT,
  breeder       TEXT,
  origin        TEXT,
  status        TEXT,
  debut_date    TEXT,
  starts        INTEGER,
  wins          INTEGER,
  earnings_yen  INTEGER,
  main_surface  TEXT,
  distance_min  INTEGER,
  distance_max  INTEGER,
  verified_at   TEXT,
  source_url    TEXT,
  note          TEXT,
  created_at    TEXT,
  updated_at    TEXT,                 -- 旧行の更新日時
  history_at    TEXT NOT NULL,        -- 履歴に落とした日時
  change_type   TEXT NOT NULL,        -- 新規 / 更新 / 引退 等
  change_reason TEXT,
  changed_by    TEXT
);
CREATE INDEX IF NOT EXISTS idx_horses_history_horse ON horses_history(horse_id, history_at);

CREATE TABLE IF NOT EXISTS races (
  race_id        INTEGER PRIMARY KEY AUTOINCREMENT,
  race_date      TEXT NOT NULL,       -- YYYY-MM-DD
  racecourse     TEXT NOT NULL,
  race_number    INTEGER,
  race_name      TEXT NOT NULL,
  grade          TEXT,                -- GⅠ / GⅡ / GⅢ / JpnⅠ / OP / L 等（公式表記）
  grade_class    TEXT,                -- 集計用正規化: GⅠ/GⅡ/GⅢ/JpnⅠ/JpnⅡ/JpnⅢ/L/OP/3勝クラス/2勝クラス/1勝クラス/未勝利/新馬/条件戦
  age_condition  TEXT,                -- 2歳/3歳/3歳以上/4歳以上 等
  surface        TEXT CHECK (surface IN ('芝','ダート','障害')),
  distance_m     INTEGER,
  direction      TEXT,                -- 右 / 左 / 直線
  course_note    TEXT,                -- 内回り・外回り等
  weather        TEXT,
  going          TEXT,                -- 良 / 稍重 / 重 / 不良
  cushion_value  REAL,
  moisture_goal_pct REAL,
  moisture_4c_pct   REAL,
  going_measured_at TEXT,
  post_time      TEXT,
  verified_at    TEXT,
  source_url     TEXT,
  group_no       INTEGER CHECK (group_no BETWEEN 1 AND 5),
  created_at     TEXT NOT NULL,
  updated_at     TEXT NOT NULL,
  UNIQUE (race_date, racecourse, race_name)
);

CREATE TABLE IF NOT EXISTS races_history (
  history_id    INTEGER PRIMARY KEY AUTOINCREMENT,
  race_id       INTEGER NOT NULL,
  race_date     TEXT, racecourse TEXT, race_number INTEGER, race_name TEXT,
  grade TEXT, grade_class TEXT, age_condition TEXT, surface TEXT, distance_m INTEGER, direction TEXT, course_note TEXT,
  weather TEXT, going TEXT, cushion_value REAL,
  moisture_goal_pct REAL, moisture_4c_pct REAL, going_measured_at TEXT,
  post_time TEXT, verified_at TEXT, source_url TEXT,
  created_at TEXT, updated_at TEXT,
  history_at    TEXT NOT NULL,
  change_type   TEXT NOT NULL,
  change_reason TEXT,
  changed_by    TEXT
);

CREATE TABLE IF NOT EXISTS race_entries (
  entry_id     INTEGER PRIMARY KEY AUTOINCREMENT,
  race_id      INTEGER NOT NULL REFERENCES races(race_id),
  horse_id     INTEGER NOT NULL REFERENCES horses(horse_id),
  bracket      INTEGER,
  horse_number INTEGER,
  jockey       TEXT,
  weight_kg    REAL,                  -- 斤量
  body_weight_kg INTEGER,
  body_weight_diff INTEGER,
  popularity   INTEGER,
  verified_at  TEXT,
  source_url   TEXT,
  created_at   TEXT NOT NULL,
  updated_at   TEXT NOT NULL,
  UNIQUE (race_id, horse_id)
);
CREATE INDEX IF NOT EXISTS idx_entries_horse ON race_entries(horse_id);
CREATE INDEX IF NOT EXISTS idx_entries_race ON race_entries(race_id);

CREATE TABLE IF NOT EXISTS race_results (
  result_id     INTEGER PRIMARY KEY AUTOINCREMENT,
  race_id       INTEGER NOT NULL REFERENCES races(race_id),
  horse_id      INTEGER NOT NULL REFERENCES horses(horse_id),
  finish        INTEGER,              -- 着順（取消・除外は NULL + note）
  time_text     TEXT,                 -- 例 2:33.0
  margin_text   TEXT,                 -- 着差
  last3f        REAL,                 -- 上がり3F
  passing_text  TEXT,                 -- 通過順 例 3-3-2-1
  note          TEXT,
  verified_at   TEXT,
  source_url    TEXT,
  created_at    TEXT NOT NULL,
  updated_at    TEXT NOT NULL,
  UNIQUE (race_id, horse_id)
);

CREATE TABLE IF NOT EXISTS odds_snapshots (
  odds_id       INTEGER PRIMARY KEY AUTOINCREMENT,
  race_id       INTEGER NOT NULL REFERENCES races(race_id),
  bet_type      TEXT NOT NULL,        -- 単勝 / 複勝 / 馬連 / ワイド / 三連複 / 三連単 等
  combination   TEXT NOT NULL,        -- 例 13 / 1-2 / 1-2-15 / 8>1>2
  odds          REAL NOT NULL,
  odds_low      REAL,                 -- 複勝・ワイドの下限
  odds_high     REAL,                 -- 複勝・ワイドの上限
  captured_at   TEXT NOT NULL,        -- 取得日時。時刻の違うオッズを混ぜない
  is_final      INTEGER NOT NULL DEFAULT 0,
  source_url    TEXT,
  created_at    TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_odds_race ON odds_snapshots(race_id, captured_at);

CREATE TABLE IF NOT EXISTS payouts (
  payout_id     INTEGER PRIMARY KEY AUTOINCREMENT,
  race_id       INTEGER NOT NULL REFERENCES races(race_id),
  bet_type      TEXT NOT NULL,
  combination   TEXT NOT NULL,
  payout_yen    INTEGER NOT NULL,     -- 100円あたり
  popularity   INTEGER,
  verified_at   TEXT,
  source_url    TEXT,
  created_at    TEXT NOT NULL,
  updated_at    TEXT NOT NULL,
  UNIQUE (race_id, bet_type, combination)
);

CREATE TABLE IF NOT EXISTS sources (
  source_id     INTEGER PRIMARY KEY AUTOINCREMENT,
  url           TEXT NOT NULL,
  title         TEXT,
  target_type   TEXT,                 -- 馬 / レース / オッズ / 馬場 / 結果
  target_ref    TEXT,                 -- 馬名・レース名等
  is_primary    INTEGER NOT NULL DEFAULT 0,  -- 一次情報かどうか
  captured_at   TEXT NOT NULL,
  note          TEXT
);

-- 分析側（一次情報と分ける。Pages公開はゼット許可済み 2026-12-28）
CREATE TABLE IF NOT EXISTS horse_profiles (
  horse_name TEXT PRIMARY KEY,
  strengths TEXT,          -- 得意不得意（得意馬場・距離・脚質など、想定は明記）
  analysis TEXT,           -- その馬に対する分析結果
  remarks TEXT,            -- 備考（騎手・調教師コメント、性格・気質）
  author TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS horse_race_notes (
  horse_name TEXT NOT NULL,
  race_date TEXT NOT NULL,
  racecourse TEXT NOT NULL,
  race_name TEXT NOT NULL,
  win_reason TEXT,         -- 1着、2-3着で記入
  lose_reason TEXT,        -- 2-16着で記入
  special_note TEXT,       -- 特記
  lose_tags TEXT,          -- 敗北理由タグ（展開不利/距離不向き/馬場不向き/出遅れ/不利/斤量・輸送/状態不足、カンマ区切り）
  running_style TEXT,      -- 脚質（逃げ/先行/差し/追込。予測の場合は「（えーくん予測）」を付ける）
  author TEXT,
  updated_at TEXT,
  PRIMARY KEY (horse_name, race_date, racecourse, race_name)
);

-- 血統テーブル（name/父/母だけ。祖父母は父・母の行をたどる。ゼット指定 2026-12-28）
CREATE TABLE IF NOT EXISTS pedigree (
  name TEXT PRIMARY KEY,  -- 日本名
  name_en TEXT,           -- 英名
  birth_date TEXT,        -- 生年月日（不明はNULL）
  sire_name TEXT,         -- 父（日本名）
  sire_name_en TEXT,      -- 父（英名）
  sire_birth_date TEXT,   -- 父（生年月日）
  dam_name TEXT,          -- 母（日本名）
  dam_name_en TEXT,       -- 母（英名）
  dam_birth_date TEXT,    -- 母（生年月日）
  verified_at TEXT,
  source_url TEXT,
  updated_at TEXT
);

-- レース分析（分析側。レース画面の着順表の下に折りたたみ表示。ゼット指定 2026-12-28）
CREATE TABLE IF NOT EXISTS race_profiles (
  race_date TEXT NOT NULL,
  racecourse TEXT NOT NULL,
  race_name TEXT NOT NULL,
  analysis TEXT,           -- 展開／馬場・コース／結果の読み／次回への教訓など
  author TEXT,
  updated_at TEXT,
  PRIMARY KEY (race_date, racecourse, race_name)
);

-- ===== JRDB構造の取り込み（2027-01-02、scripts/migrate_jrdb.py） =====
-- 既存表への追加列:
--   horses.blood_reg_no（血統登録番号）, horses.trainer_id
--   races.course_code（場コード）, races.kai（回）, races.nichi（日）,
--   races.going_code / weather_code / grade_code / condition_code / weight_type_code
--   race_entries.jockey_id, race_results.abnormal_code
CREATE TABLE IF NOT EXISTS codes (
  category TEXT NOT NULL, code TEXT NOT NULL, label TEXT NOT NULL,
  source TEXT, PRIMARY KEY (category, code));
CREATE TABLE IF NOT EXISTS jockeys (
  jockey_id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL UNIQUE, jrdb_code TEXT, affiliation TEXT,
  starts INTEGER, wins INTEGER, win_rate REAL, place_rate REAL,
  verified_at TEXT, source_url TEXT, note TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  updated_at TEXT NOT NULL DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS trainers (
  trainer_id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL UNIQUE, jrdb_code TEXT, affiliation TEXT,
  starts INTEGER, wins INTEGER, win_rate REAL, place_rate REAL,
  verified_at TEXT, source_url TEXT, note TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  updated_at TEXT NOT NULL DEFAULT (datetime('now')));
-- 前日情報（指数・調教・展開予想）。事実表とは分離し、取得日時で時点を区別する
CREATE TABLE IF NOT EXISTS race_horse_forecast (
  forecast_id INTEGER PRIMARY KEY AUTOINCREMENT,
  race_id INTEGER NOT NULL REFERENCES races(race_id),
  horse_id INTEGER NOT NULL REFERENCES horses(horse_id),
  captured_at TEXT NOT NULL,
  idm REAL, jockey_index REAL, info_index REAL, total_index REAL,
  training_index REAL, stable_index REAL, gekisou_index REAL,
  base_odds REAL, base_popularity INTEGER,
  running_style_code TEXT, distance_aptitude_code TEXT, trend_code TEXT,
  training_arrow_code TEXT, stable_eval_code TEXT, hoof_code TEXT,
  heavy_aptitude_code TEXT, class_code TEXT,
  pace_forecast TEXT,
  ten_index REAL, pace_index REAL, agari_index REAL, position_index REAL,
  mid_position INTEGER, mid_diff REAL, mid_course_code TEXT,
  last3f_position INTEGER, last3f_diff REAL, last3f_course_code TEXT,
  goal_position INTEGER, goal_diff REAL, goal_course_code TEXT,
  transport_type TEXT, rest_reason_code TEXT, stable_rank TEXT,
  author TEXT, source_url TEXT, note TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  UNIQUE (race_id, horse_id, captured_at));
