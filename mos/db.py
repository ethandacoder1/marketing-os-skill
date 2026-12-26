"""SQLite schema. Every tenant table carries business_id and composite foreign keys,
so a row in one business cannot reference a row in another."""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS businesses(
  id TEXT PRIMARY KEY, domain TEXT NOT NULL, created_at TEXT NOT NULL,
  profile_status TEXT NOT NULL DEFAULT 'draft', profile_hash TEXT);
CREATE TABLE IF NOT EXISTS accounts(
  business_id TEXT NOT NULL REFERENCES businesses(id), provider TEXT NOT NULL, account_id TEXT NOT NULL,
  scope TEXT NOT NULL CHECK(scope IN ('read','write')), secret_ref TEXT,
  status TEXT NOT NULL DEFAULT 'manual', PRIMARY KEY(provider, account_id));
CREATE TABLE IF NOT EXISTS campaigns(
  business_id TEXT NOT NULL REFERENCES businesses(id), id TEXT NOT NULL, objective TEXT NOT NULL, kpi TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'draft', created_at TEXT NOT NULL, PRIMARY KEY(business_id,id));
CREATE TABLE IF NOT EXISTS evidence(
  business_id TEXT NOT NULL REFERENCES businesses(id), id TEXT NOT NULL, source TEXT NOT NULL, observed_at TEXT NOT NULL,
  property TEXT, filters TEXT, kind TEXT NOT NULL, quality TEXT NOT NULL, path TEXT NOT NULL, hash TEXT NOT NULL,
  PRIMARY KEY(business_id,id));
CREATE TABLE IF NOT EXISTS tasks(
  business_id TEXT NOT NULL REFERENCES businesses(id), id TEXT NOT NULL, campaign_id TEXT, kind TEXT NOT NULL,
  state TEXT NOT NULL DEFAULT 'queued', local_only INTEGER NOT NULL DEFAULT 1, skill_version TEXT,
  handoff TEXT, qa_status TEXT, qa_hash TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
  PRIMARY KEY(business_id,id), FOREIGN KEY(business_id,campaign_id) REFERENCES campaigns(business_id,id));
CREATE TABLE IF NOT EXISTS task_evidence(
  business_id TEXT NOT NULL, task_id TEXT NOT NULL, evidence_id TEXT NOT NULL,
  PRIMARY KEY(business_id,task_id,evidence_id),
  FOREIGN KEY(business_id,task_id) REFERENCES tasks(business_id,id),
  FOREIGN KEY(business_id,evidence_id) REFERENCES evidence(business_id,id));
CREATE TABLE IF NOT EXISTS actions(
  id TEXT PRIMARY KEY, business_id TEXT NOT NULL REFERENCES businesses(id), task_id TEXT,
  type TEXT NOT NULL, status TEXT NOT NULL, manifest TEXT NOT NULL, payload TEXT NOT NULL, staged_by TEXT NOT NULL,
  signature TEXT, approved_at TEXT, receipt TEXT, updated_at TEXT NOT NULL,
  FOREIGN KEY(business_id,task_id) REFERENCES tasks(business_id,id));
CREATE TABLE IF NOT EXISTS costs(
  id TEXT PRIMARY KEY, business_id TEXT NOT NULL REFERENCES businesses(id), task_id TEXT, provider TEXT NOT NULL,
  sku TEXT NOT NULL, kind TEXT NOT NULL, reserved_micro INTEGER NOT NULL CHECK(reserved_micro>=0),
  actual_micro INTEGER CHECK(actual_micro>=0), status TEXT NOT NULL CHECK(status IN ('reserved','reconciled','released')),
  price_version TEXT NOT NULL, month TEXT NOT NULL, created_at TEXT NOT NULL,
  FOREIGN KEY(business_id,task_id) REFERENCES tasks(business_id,id));
CREATE TABLE IF NOT EXISTS assets(
  business_id TEXT NOT NULL REFERENCES businesses(id), path TEXT NOT NULL, hash TEXT NOT NULL, campaign TEXT NOT NULL,
  format TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('packaged','approved')), at TEXT NOT NULL, PRIMARY KEY(business_id,path));
CREATE TABLE IF NOT EXISTS leads(
  business_id TEXT NOT NULL REFERENCES businesses(id), domain TEXT NOT NULL, company TEXT NOT NULL, contact TEXT NOT NULL, role TEXT NOT NULL,
  evidence_id TEXT NOT NULL, fit TEXT NOT NULL, confidence TEXT NOT NULL CHECK(confidence IN ('high','medium','low')), created_at TEXT NOT NULL,
  PRIMARY KEY(business_id,domain), FOREIGN KEY(business_id,evidence_id) REFERENCES evidence(business_id,id));
CREATE TABLE IF NOT EXISTS suppression(
  business_id TEXT NOT NULL REFERENCES businesses(id), key TEXT NOT NULL, reason TEXT NOT NULL, at TEXT NOT NULL, PRIMARY KEY(business_id,key));
CREATE TABLE IF NOT EXISTS outreach_log(
  business_id TEXT NOT NULL, domain TEXT NOT NULL, event TEXT NOT NULL CHECK(event IN ('sent','replied','bounced','opted_out','closed')),
  action_id TEXT, at TEXT NOT NULL, FOREIGN KEY(business_id,domain) REFERENCES leads(business_id,domain));
CREATE TABLE IF NOT EXISTS posts(
  business_id TEXT NOT NULL REFERENCES businesses(id), campaign TEXT NOT NULL, platform TEXT NOT NULL, url TEXT NOT NULL, hook TEXT NOT NULL,
  posted_at TEXT NOT NULL, PRIMARY KEY(business_id,url));
CREATE TABLE IF NOT EXISTS post_results(
  business_id TEXT NOT NULL, url TEXT NOT NULL, observed_at TEXT NOT NULL, metrics TEXT NOT NULL,
  PRIMARY KEY(business_id,url,observed_at), FOREIGN KEY(business_id,url) REFERENCES posts(business_id,url));
CREATE TABLE IF NOT EXISTS metrics(
  business_id TEXT NOT NULL, evidence_id TEXT NOT NULL, source TEXT NOT NULL, property TEXT NOT NULL, start TEXT NOT NULL, end TEXT NOT NULL,
  dimension TEXT NOT NULL, item TEXT NOT NULL, metric TEXT NOT NULL, value REAL NOT NULL,
  PRIMARY KEY(business_id,evidence_id,item,metric), FOREIGN KEY(business_id,evidence_id) REFERENCES evidence(business_id,id));
CREATE TABLE IF NOT EXISTS claims(
  business_id TEXT NOT NULL, id TEXT NOT NULL, text TEXT NOT NULL, evidence_id TEXT NOT NULL, quote TEXT NOT NULL, created_at TEXT NOT NULL, dropped_at TEXT,
  PRIMARY KEY(business_id,id), FOREIGN KEY(business_id,evidence_id) REFERENCES evidence(business_id,id));
CREATE TRIGGER IF NOT EXISTS claim_immutable BEFORE UPDATE OF text,evidence_id,quote ON claims BEGIN SELECT RAISE(ABORT,'a claim cannot be rewritten; drop it and add another'); END;
CREATE TABLE IF NOT EXISTS experiments(
  business_id TEXT NOT NULL REFERENCES businesses(id), id TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('planned','running','decided')),
  plan TEXT NOT NULL, started_at TEXT, result TEXT, created_at TEXT NOT NULL, PRIMARY KEY(business_id,id));
CREATE TRIGGER IF NOT EXISTS plan_immutable BEFORE UPDATE OF plan ON experiments BEGIN SELECT RAISE(ABORT,'an experiment plan cannot be rewritten'); END;
CREATE TRIGGER IF NOT EXISTS result_immutable BEFORE UPDATE OF result ON experiments WHEN OLD.result IS NOT NULL
  BEGIN SELECT RAISE(ABORT,'a recorded result cannot be rewritten'); END;
CREATE TABLE IF NOT EXISTS runs(
  id TEXT PRIMARY KEY, business_id TEXT REFERENCES businesses(id), kind TEXT NOT NULL, started_at TEXT NOT NULL, ended_at TEXT, status TEXT NOT NULL, detail TEXT);
CREATE TABLE IF NOT EXISTS kill(scope TEXT PRIMARY KEY, reason TEXT NOT NULL, at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS locks(business_id TEXT PRIMARY KEY, holder TEXT NOT NULL, expires_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS audit_log(
  seq INTEGER PRIMARY KEY, at TEXT NOT NULL, actor TEXT NOT NULL, business_id TEXT, action TEXT NOT NULL,
  detail TEXT NOT NULL, prev_hash TEXT NOT NULL, hash TEXT NOT NULL);
CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit_log BEGIN SELECT RAISE(ABORT,'audit log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit_log BEGIN SELECT RAISE(ABORT,'audit log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS manifest_immutable BEFORE UPDATE OF manifest,payload,business_id,type,staged_by ON actions
  BEGIN SELECT RAISE(ABORT,'staged actions are immutable'); END;
CREATE TRIGGER IF NOT EXISTS receipt_immutable BEFORE UPDATE OF receipt ON actions WHEN OLD.receipt IS NOT NULL
  BEGIN SELECT RAISE(ABORT,'receipts are immutable'); END;
"""


def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(path, timeout=15, isolation_level=None)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    c.executescript(SCHEMA)
    return c


@contextmanager
def tx(c: sqlite3.Connection):
    """Write lock is taken up front, so check-then-write is atomic across processes."""
    c.execute("BEGIN IMMEDIATE")
    try:
        yield c
    except BaseException:
        c.execute("ROLLBACK")
        raise
    c.execute("COMMIT")
