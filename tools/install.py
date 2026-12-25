"""Makes /marketing-os available in every Claude Code chat on this computer. Safe to run again.

python tools/install.py            the skill itself; needs nothing else
python tools/install.py --video    also fetches the two open-source video tools, at the exact versions that were audited"""
import json, os, shutil, subprocess, sys
from pathlib import Path

if sys.version_info < (3, 11):
    sys.exit("Marketing OS needs Python 3.11 or newer")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from mos.registry import tree_hash  # noqa: E402

args = [a for a in sys.argv[1:] if a != "--video"]
home = Path(args[0]) if args else Path.home()
SKILLS = {n: e for n, e in json.loads((ROOT / "config" / "registry.json").read_text(encoding="utf-8"))["skills"].items()
          if e["status"] == "adopted" and e["path"].startswith("skills/")}


def launcher():
    to = home / ".claude" / "skills" / "marketing-os" / "SKILL.md"
    if to.exists() and "# Marketing OS, from any folder" not in to.read_text(encoding="utf-8"):
        sys.exit(f"{to} is a different skill; move it first")
    text = (ROOT / "launcher" / "SKILL.md").read_text(encoding="utf-8")
    to.parent.mkdir(parents=True, exist_ok=True)
    to.write_text(text.replace("{{ROOT}}", ROOT.as_posix()).replace("{{MOS}}", "mos.cmd" if os.name == "nt" else "mos.sh"), encoding="utf-8", newline="\n")
    print(f"Installed: {to}\nOpen a new Claude Code chat and type /marketing-os")


def video():
    for need in ("git", "npm"):
        if not shutil.which(need):
            sys.exit(f"--video needs {need}")
    for name, e in SKILLS.items():
        to = ROOT / e["path"]
        if not to.exists():
            to.mkdir(parents=True)
            print(f"Fetching {name} from github.com/{e['source']} at {e['commit'][:10]}")
            # Line endings are left alone, or the files would not match their audited hash on Windows.
            for cmd in (["init", "-q"], ["config", "core.autocrlf", "false"], ["remote", "add", "origin", f"https://github.com/{e['source']}"],
                        ["fetch", "-q", "--depth", "1", "origin", e["commit"]], ["checkout", "-q", "FETCH_HEAD"]):
                subprocess.run(["git", *cmd], cwd=to, check=True)
        if tree_hash(to) != e["tree_hash"]:
            sys.exit(f"{to} is not the audited version of {name}. Delete that folder and run this again.")
    demo = ROOT / SKILLS["demo-video"]["path"]
    if not (demo / "node_modules" / "playwright").is_dir():
        print("Installing Playwright (it drives your own Google Chrome; no browser is downloaded)")
        subprocess.run([shutil.which("npm"), "ci", "--ignore-scripts", "--no-audit", "--no-fund", "--silent"], cwd=demo, check=True,
                       env={**os.environ, "PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD": "1"})
    print("Video tools are ready")


if "--video" in sys.argv:
    video()
launcher()
keygen = shutil.which("ssh-keygen") or Path(os.environ.get("SystemRoot", "/"), "System32", "OpenSSH", "ssh-keygen.exe").is_file()
for ok, what, why in ((keygen, "ssh-keygen (OpenSSH)", "approvals"), (shutil.which("git"), "git", "product checks"),
                      (shutil.which("node"), "Node.js", "video and phone audits"), (shutil.which("ffmpeg"), "ffmpeg", "video")):
    if not ok:
        print(f"Missing {what}: needed for {why}")
if any(not (ROOT / e["path"] / "SKILL.md").is_file() for e in SKILLS.values()):
    print("For video and phone audits, run: python tools/install.py --video")
