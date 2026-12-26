"""Numbers with their paperwork: every figure keeps its raw export, property and dates, and the report is re-derived from that file each time."""
from __future__ import annotations

import csv
import datetime as dt
import io
import json
import re
from pathlib import Path

from . import audit, workspace
from .core import MosError, iso, now, parse_time, sha_file
from .db import tx

# Only these can be added up. A rate, an average or a count of people cannot.
ADDITIVE = {"clicks", "impressions", "events", "signups", "sign_ups", "orders", "revenue", "views", "downloads", "bookings", "event_count", "key_events", "sessions", "screen_page_views", "purchase_revenue", "total_revenue"}
LOWER_IS_BETTER = {"position", "average_position", "bounce_rate"}
MAX_ROWS = 25_000


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")


def _number(s) -> float | None:
    """None means the source did not show a value. It is never read as zero."""
    if isinstance(s, bool):
        return None
    if isinstance(s, (int, float)):
        return float(s)
    t = str(s).strip().replace(",", "").lstrip("$€£")
    pct = t.endswith("%")
    return float(t.rstrip("%").strip()) if re.fullmatch(r"-?\d+(\.\d+)?\s*%?", t) and (pct or t) else None


def _api_table(d: dict) -> list[tuple[str, str, str, float]] | None:
    """The answers of Google's own tools as rows: an Analytics report, or a Search Console query. None when it is neither."""
    rows, pick = d.get("rows"), lambda o, *names: next((o[n] for n in names if n in o), [])
    if not isinstance(rows, list):
        return None
    if len(rows) > MAX_ROWS:
        raise MosError(f"{len(rows)} rows; ask for a shorter range")
    out, seen = [], set()
    if pick(d, "metric_headers", "metricHeaders"):
        dims, mets = ([h["name"] for h in pick(d, a, b)] for a, b in (("dimension_headers", "dimensionHeaders"), ("metric_headers", "metricHeaders")))
        table = [([v.get("value", "") for v in pick(r, "dimension_values", "dimensionValues")], dict(zip(mets, [v.get("value") for v in pick(r, "metric_values", "metricValues")]))) for r in rows]
    elif all(isinstance(r, dict) and ("keys" in r or len(rows) == 1) for r in rows):
        table = [([str(k) for k in r.get("keys", [])], {k: v for k, v in r.items() if k != "keys"}) for r in rows]
        kind = lambda s: "page" if s.startswith("http") else "date" if re.fullmatch(r"\d{4}-\d\d-\d\d", s) else "device" if s in ("MOBILE", "DESKTOP", "TABLET") else "query"
        dims = [kind(k) for k in (table[0][0] if table else [])]
    else:
        return None
    for keys, values in table:
        item = " | ".join(keys) or "total"
        if item in seen:
            raise MosError(f"two rows for {item!r}; ask for one row per item")
        seen.add(item)
        out += [(_slug("_".join(dims)) or "total", item, _slug(re.sub(r"(?<=[a-z])(?=[A-Z])", "_", k)), _number(v)) for k, v in values.items() if _number(v) is not None]
    if not out:
        raise MosError("the report has no numbers in it")
    return out


def parse(data: bytes, ext: str) -> list[tuple[str, str, str, float]]:
    """-> [(dimension, key, metric, value)] from a CSV export, or from JSON readings such as {"signups": 31}."""
    try:
        text = data.decode("utf-16" if data[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig")
    except UnicodeDecodeError:
        raise MosError("the export is not a text file") from None
    if ext.lstrip(".").lower() == "json":
        try:
            d = json.loads(text)
        except json.JSONDecodeError as e:
            raise MosError(f"bad JSON: {e}") from None
        table = _api_table(d) if isinstance(d, dict) else None
        if table:
            return table
        if not isinstance(d, dict) or not d or any(_number(v) is None for v in d.values()):
            raise MosError('a JSON reading looks like {"signups": 31}; leave out anything the page did not show')
        return [("total", "total", _slug(k), _number(v)) for k, v in d.items()]
    rows = [r for r in csv.reader(io.StringIO(text)) if any(x.strip() for x in r) and not r[0].startswith("#")]
    if len(rows) < 2:
        raise MosError("the export has no data rows")
    head, body = rows[0], rows[1:]
    if len(body) > MAX_ROWS:
        raise MosError(f"{len(body)} rows; export a shorter range")
    if any(len(r) != len(head) for r in body):
        raise MosError("rows have different lengths; this is not a plain table")
    blank = {"", "-", "—", "--", "n/a", "(not set)"}
    numeric = [i for i in range(1, len(head)) if any(_number(r[i]) is not None for r in body)
               and all(_number(r[i]) is not None or r[i].strip().lower() in blank for r in body)]
    if not numeric:
        raise MosError("no number columns found")
    names = [i for i in range(len(head)) if i not in numeric]
    dim, out, seen = _slug("_".join(head[i] for i in names)), [], set()
    for r in body:
        key = " | ".join(r[i].strip() for i in names)
        if key in seen:
            raise MosError(f"two rows for {key!r}; the export needs one row per item")
        seen.add(key)
        out += [(dim, key, _slug(head[i]), _number(r[i])) for i in numeric if _number(r[i]) is not None]
    return out


def _day(s: str) -> dt.date:
    try:
        return dt.date.fromisoformat(s)
    except ValueError:
        raise MosError(f"dates look like 2026-12-01, not {s!r}") from None


def ingest(ctx, bid: str, file: str, source: str, prop: str, start: str, end: str, note: str, observed_at: str | None = None) -> dict:
    """Refuses a property the owner never listed for this project, so one account's numbers cannot land under another."""
    a, b = _day(start), _day(end)
    if not a <= b <= now().date() + dt.timedelta(days=1):
        raise MosError("the period ends before it starts, or is in the future")
    allowed = ctx.business_config(bid)["allowed_accounts"]
    if f"{source}:{prop}" not in allowed and f"browser:{prop}" not in allowed:
        raise MosError(f'{source}:{prop} is not an account of {bid}; the owner adds "{source}:{prop}" to allowed_accounts')
    if not note.strip():
        raise MosError("say which report and filters this is, for example 'Performance > Queries, web, all countries'")
    p = Path(file)
    data = p.read_bytes()
    rows = parse(data, p.suffix)
    eid = workspace.add_evidence(ctx, bid, "metric" if p.suffix.lower() == ".json" else "export", source, data, p.suffix, quality="observed",
                                 observed_at=observed_at, prop=prop, filters=f"{start}..{end}; {note}")
    with tx(ctx.db) as c:
        c.executemany("INSERT INTO metrics VALUES(?,?,?,?,?,?,?,?,?,?)", [(bid, eid, source, prop, start, end, *r) for r in rows])
        audit.log(c, "agent", "metrics.import", bid, evidence=eid, rows=len(rows))
    return {"evidence": eid, "rows": len(rows), "metrics": sorted({r[2] for r in rows}), "period": f"{start}..{end}"}


def verified(ctx, bid: str, eid: str) -> list[tuple]:
    """The stored rows, after proving they still equal the raw export they came from."""
    e = ctx.db.execute("SELECT * FROM evidence WHERE business_id=? AND id=?", (bid, eid)).fetchone()
    f = ctx.ws(bid, e["path"]) if e else None
    if not f or not f.is_file() or sha_file(f) != e["hash"]:
        raise MosError(f"the raw export behind {eid} is missing or was changed; import it again")
    got = sorted(tuple(r) for r in ctx.db.execute("SELECT dimension,item,metric,value FROM metrics WHERE business_id=? AND evidence_id=?", (bid, eid)))
    if got != sorted(parse(f.read_bytes(), f.suffix)):
        raise MosError(f"stored numbers for {eid} no longer match the raw export; import it again")
    return got


def _imports(ctx, bid: str) -> list:
    return ctx.db.execute("SELECT DISTINCT m.evidence_id,m.source,m.property,m.start,m.end,m.dimension,e.observed_at,e.filters FROM metrics m JOIN evidence e "
                          "ON e.business_id=m.business_id AND e.id=m.evidence_id WHERE m.business_id=? ORDER BY m.end DESC,e.observed_at DESC", (bid,)).fetchall()


def report(ctx, bid: str, top: int = 10) -> dict:
    """Latest import of each report, beside the one before it when both cover the same number of days."""
    ctx.require_business(bid)
    states = {e["id"]: e["state"] for e in workspace.evidence_state(ctx, bid)}
    groups: dict[tuple, list] = {}
    for r in _imports(ctx, bid):
        groups.setdefault((r["source"], r["property"], r["dimension"], r["filters"].split("; ", 1)[-1]), []).append(r)
    out = []
    for (source, prop, dim, what), runs in groups.items():
        cur = runs[0]
        rows = verified(ctx, bid, cur["evidence_id"])
        days = (_day(cur["end"]) - _day(cur["start"])).days + 1
        prev = next((r for r in runs[1:] if r["end"] < cur["start"] and (_day(r["end"]) - _day(r["start"])).days + 1 == days), None)
        old = {(k, m): v for _, k, m, v in verified(ctx, bid, prev["evidence_id"])} if prev else {}
        vals: dict[str, dict] = {}
        for _, k, m, v in rows:
            vals.setdefault(m, {})[k] = v
        totals = {}
        for m, by in vals.items():
            if m in ADDITIVE or dim == "total":
                was = [v for (k, x), v in old.items() if x == m]
                totals[m] = {"now": round(sum(by.values()), 4), "before": round(sum(was), 4) if was else None}
        lead = next((m for m in ("clicks", "signups", "sign_ups", "views") if m in vals), next(iter(vals)))
        items = [{"item": k, **{m: vals[m][k] for m in vals if k in vals[m]},
                  **({"before": old[(k, lead)]} if (k, lead) in old else {"before": "not in the earlier export"} if prev else {})}
                 for k in sorted(vals[lead], key=lambda k: -vals[lead][k])[:top]] if dim != "total" else []
        out.append({"source": source, "property": prop, "report": what, "by": dim, "period": f"{cur['start']}..{cur['end']}", "evidence": cur["evidence_id"],
                    "state": states[cur["evidence_id"]], "compared_with": f"{prev['start']}..{prev['end']}" if prev else None,
                    "totals": totals, "top": items})
    if not out:
        return {"reports": [], "note": "insufficient data: no analytics have been imported"}
    return {"reports": out, "note": "Totals cover only the rows in each export; tools leave rows out. A change between periods is not proof of a cause."}


def lines(ctx, bid: str) -> list[str]:
    """One line per number for a written report, each with its evidence."""
    try:
        r = report(ctx, bid)["reports"]
    except MosError as e:
        return [f"[gap] {e}"]
    out = []
    for x in r:
        for m, t in list(x["totals"].items())[:8]:
            change = f", was {t['before']:g} in {x['compared_with']}" if t["before"] is not None else ""
            tag = "[observed]" if x["state"] == "fresh" else "[gap] out of date:"
            out.append(f"{tag} {x['source']} {m.replace('_', ' ')}: {t['now']:g} ({x['period']}{change})" + (f" (ev:{x['evidence']})" if x["state"] == "fresh" else ""))
    return out


# ---------- campaigns ----------

def campaign(ctx, bid: str, cid: str, objective: str, kpi: str) -> dict:
    from .creative import CAMPAIGN
    ctx.require_business(bid)
    if not CAMPAIGN.fullmatch(cid) or not objective.strip() or not kpi.strip():
        raise MosError("a campaign needs a short id, one objective and one number to judge it by")
    with tx(ctx.db) as c:
        if c.execute("SELECT 1 FROM campaigns WHERE business_id=? AND id=?", (bid, cid)).fetchone():
            raise MosError(f"campaign {cid} exists already")
        c.execute("INSERT INTO campaigns VALUES(?,?,?,?,'draft',?)", (bid, cid, objective.strip(), kpi.strip(), iso()))
        audit.log(c, "agent", "campaign.new", bid, id=cid)
    return {"campaign": cid}


def campaigns(ctx, bid: str) -> list[dict]:
    ctx.require_business(bid)
    return [{**{k: r[k] for k in ("id", "objective", "kpi", "status", "created_at")},
             "posts": ctx.db.execute("SELECT COUNT(*) FROM posts WHERE business_id=? AND campaign=?", (bid, r["id"])).fetchone()[0]}
            for r in ctx.db.execute("SELECT * FROM campaigns WHERE business_id=? ORDER BY created_at DESC", (bid,))]
