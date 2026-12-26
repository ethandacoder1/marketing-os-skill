"""Writes the plugin's copy of the launcher, so there is one text to edit.
usage: python tools/plugin.py     (tests/test_public.py fails when it is out of date)"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def build() -> str:
    t = (ROOT / "launcher" / "SKILL.md").read_text(encoding="utf-8")
    t = t.replace('command: "{{PYTHON}}"\n          args: ["{{ROOT}}/tools/guard.py"]', "command: 'sh \"{{ROOT}}/mos.sh\" guard'")
    t = t.replace("   Pass JSON as a file", "   On Windows without Git Bash, use `mos.cmd` in place of `mos.sh`. Pass JSON as a file")
    return t.replace("{{ROOT}}", "${CLAUDE_PLUGIN_ROOT}").replace("{{MOS}}", "mos.sh").replace("{{DATA}}", "~/.marketing-os")


if __name__ == "__main__":
    to = ROOT / "plugin" / "marketing-os" / "SKILL.md"
    to.parent.mkdir(parents=True, exist_ok=True)
    to.write_text(build(), encoding="utf-8", newline="\n")
    print(f"{to} written")
