-- Migration 001 : schéma initial (source : docs/03-specifications-techniques.md, « Modèles de données »).
CREATE TABLE replay (
  sha256      TEXT PRIMARY KEY,
  path        TEXT NOT NULL,
  played_at   TEXT,            -- ISO 8601, lu dans l'en-tête
  arena       TEXT, score_blue INTEGER, score_orange INTEGER,
  duration_s  REAL,
  analyzed_at TEXT             -- NULL tant que match.json n'existe pas
);
CREATE TABLE job (
  id          TEXT PRIMARY KEY,   -- ULID
  replay_sha  TEXT NOT NULL REFERENCES replay(sha256),
  created_at  TEXT NOT NULL,
  stage       TEXT NOT NULL,      -- analyze | score | capture | edit | done
  state       TEXT NOT NULL,      -- pending | running | failed | cancelled | ok
  error_code  TEXT, settings_json TEXT NOT NULL,
  output_path TEXT
);
CREATE TABLE stage_run (
  job_id TEXT REFERENCES job(id), stage TEXT, attempt INTEGER,
  started_at TEXT, ended_at TEXT, state TEXT, error_code TEXT,
  PRIMARY KEY (job_id, stage, attempt)
);
