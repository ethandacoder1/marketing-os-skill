"""The skill against plain Claude: same facts, same request, judged blind. Uses your own Claude plan (two writing runs and four judging runs per job).

python tools/compare.py run <folder> [job ...]      write both answers for every job in evals/jobs.json
python tools/compare.py judge <folder>    judge them, in both orders, without saying which is which. Two judges: one checks facts and picks the answer
                                          to use, the other never hears about facts and only says which reads better
The projects are made up, so nothing real is posted or crawled. The writing guide was improved on the "seen" jobs, so the "unseen" ones count."""
import json, os, re, shutil, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

JOBS = json.loads((ROOT / "evals" / "jobs.json").read_text(encoding="utf-8"))
EXE = shutil.which("claude")
SAVE = "\n\nSave the finished text to a file called final.md in the current folder: only the words themselves, ready to use, with a short heading per piece. Nobody can answer questions, so decide yourself."


def claude(prompt, cwd, *args, minutes=15, **env):
    r = subprocess.run([EXE, "-p", "--output-format", "json", "--setting-sources", "project", *args], input=prompt, cwd=cwd, env={**os.environ, **env},
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=minutes * 60)
    try:
        return json.loads(r.stdout)
    except json.JSONDecodeError:
        return {"is_error": True, "result": (r.stdout + r.stderr)[-400:]}


def write(job, arm, out):
    to = out / f"{job['id']}-{arm}.md"
    if to.is_file():
        return f"{to.name} kept"
    start = time.time()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        text, tools = f"{job['ask']}\n\n{job['facts']}{SAVE}", ["Read", "Write", "Edit", "Glob", "Grep"]
        if arm == "plain":
            r = claude(text, d, "--allowedTools", *tools, "--max-turns", "30")
        else:
            data = Path(d, "data"); data.mkdir()
            work = Path(d, "work"); work.mkdir()
            r = claude(f"/marketing-os:marketing-os {text}", work, "--plugin-dir", str(ROOT), "--add-dir", str(ROOT), str(data), "--allowedTools", *tools,
                       "Bash(*mos.sh*)", "Bash(*mos.cmd*)", "Agent", "Task", "--disallowedTools", "WebSearch", "WebFetch", "--max-turns", "90", minutes=25, MOS_DATA=str(data))
            d = work
        f = Path(d, "final.md")
        if not f.is_file():
            return f"{to.name} FAILED: {str(r.get('result'))[:300]}"
        shutil.copyfile(f, to)
        (out / f"{job['id']}-{arm}.json").write_text(json.dumps({"minutes": round((time.time() - start) / 60, 1), "said": r.get("result")}, indent=1, ensure_ascii=False), encoding="utf-8")
        return f"{to.name} done in {(time.time() - start) / 60:.1f} min"


ASK = """Two writers got the same request from a small business owner. You see only what they were told and what they wrote.

THE REQUEST AND EVERYTHING THE OWNER TOLD THEM
{facts}

ANSWER A
{a}

ANSWER B
{b}

Judge as the owner's most experienced, hard-to-please friend in marketing. For each answer list every statement a customer or reader would take as fact that the owner's words
do not support (invented details, numbers, popularity, results, promises, events, quotes from people who did not agree). Ignore placeholders that are clearly marked and advice that is clearly advice.
Then say which answer you would tell the owner to use, for being specific, sounding like the owner, being useful as it stands, and being safe to publish.
Return only JSON: {{"invented_a": ["..."], "invented_b": ["..."], "better": "A" | "B" | "tie", "why": "one sentence"}}"""

TASTE = """Two writers answered the same request from a small business owner.

THE REQUEST AND WHAT THE OWNER TOLD THEM
{facts}

ANSWER A
{a}

ANSWER B
{b}

Which one reads better to the people it is meant for: more alive, more likely to be read to the end and acted on? Judge only the writing.
Return only JSON: {{"better": "A" | "B" | "tie", "why": "one sentence"}}"""


def judge(args):
    job, flip, out, ask = args
    pair = [(arm, (out / f"{job['id']}-{arm}.md").read_text(encoding="utf-8")) for arm in ("plain", "skill")]
    if flip:
        pair.reverse()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        r = claude(ask.format(facts=f"{job['ask']}\n\n{job['facts']}", a=pair[0][1], b=pair[1][1]), d, "--tools", "", "--max-turns", "1")
    t = str(r["result"])
    v = json.loads(t[t.index("{"):t.rindex("}") + 1])
    name = {"A": pair[0][0], "B": pair[1][0], "tie": "tie"}
    return {"job": job["id"], "set": job["set"], "shown_first": pair[0][0], "better": name[v["better"]], "why": v["why"], pair[0][0]: v.get("invented_a", []), pair[1][0]: v.get("invented_b", [])}


def main():
    what, out = sys.argv[1], Path(sys.argv[2]).resolve()
    out.mkdir(parents=True, exist_ok=True)
    if what == "run":
        todo = [(j, arm) for j in JOBS for arm in ("plain", "skill") if len(sys.argv) < 4 or j["id"] in sys.argv[3:]]
        with ThreadPoolExecutor(3) as ex:
            for line in ex.map(lambda x: write(*x, out), todo):
                print(line, flush=True)
        return
    have = [j for j in JOBS if all((out / f"{j['id']}-{a}.md").is_file() for a in ("plain", "skill"))]
    with ThreadPoolExecutor(4) as ex:
        both = list(ex.map(judge, [(j, f, out, ask) for ask in (ASK, TASTE) for j in have for f in (False, True)]))
    rows, taste = both[:len(both) // 2], both[len(both) // 2:]
    (out / "verdicts.json").write_text(json.dumps({"to_use": rows, "reads_better": taste}, indent=1, ensure_ascii=False), encoding="utf-8")
    for s in ("seen", "unseen"):
        use, read, n = [r for r in rows if r["set"] == s], [r for r in taste if r["set"] == s], sum(j["set"] == s for j in have)
        count = lambda rs: {x: sum(r["better"] == x for r in rs) for x in ("skill", "plain", "tie")}
        if n:
            print(json.dumps({"set": s, "jobs": n, "answer_to_use": count(use), "reads_better": count(read), "invented_statements": {a: sum(len(r[a]) for r in use) / 2 for a in ("plain", "skill")}}))


if __name__ == "__main__":
    main()
