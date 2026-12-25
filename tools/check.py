"""The whole suite, in small groups, a few at a time. Same tests as `unittest discover`, in a fraction of the time."""
import os, re, subprocess, sys, time, unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
T = Path(__file__).resolve().parents[1] / "tests"
sys.path.insert(0, str(T))
found = {}
def walk(s):
    for x in s:
        walk(x) if isinstance(x, unittest.TestSuite) else found.setdefault(f"{type(x).__module__}.{type(x).__qualname__}", []).append(x)
walk(unittest.defaultTestLoader.discover(str(T)))
bad = [n for n in found if n.startswith("unittest.")]
def run(names):
    name = names[0].rsplit(".", 1)[0]
    r = subprocess.run([sys.executable, "-W", "ignore", "-m", "unittest", *names], cwd=T, capture_output=True, text=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL)
    m = re.search(r"Ran (\d+) test", r.stderr)
    return name, r.returncode, int(m[1]) if m else 0, r.stderr
# Six tests at most per process, so one long class cannot hold up the rest.
jobs = [ids[i:i + 6] for ids in ([x.id() for x in v] for n, v in found.items() if n not in bad) for i in range(0, len(ids), 6)]
jobs.sort(key=lambda j: ("Recorder" not in j[0], -len(j)))  # the browser tests are the slowest: start them first
t = time.time()
with ThreadPoolExecutor(int(os.environ.get("MOS_JOBS", 4))) as ex:
    res = list(ex.map(run, jobs))
total, want = sum(r[2] for r in res), sum(map(len, found.values()))
for n, code, _, err in res:
    if code:
        print(f"--- {n}\n{err[-2500:]}")
ok = not bad and not any(r[1] for r in res) and total == want
print(f"{'OK' if ok else 'FAILED'}: ran {total} of {want} tests in {time.time() - t:.0f}s{' ; could not load ' + str(bad) if bad else ''}")
sys.exit(not ok)
