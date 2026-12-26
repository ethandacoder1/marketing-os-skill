"""The owner's own voice: samples they wrote, edits they made, and a check for copy that sounds like a machine wrote it."""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

from . import audit
from .core import SECRET, MosError, iso

EMOJI = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF]")
COMMON = set("about above after again also always because been before being both could does doing done down each even every from have here into just like made make many more most much need only other "
             "over really same should some such than that their them then there these they this those through time under very want were what when where which while will with would your yours".split())
ENOUGH = 3


def _file(ctx, bid: str) -> Path:
    ctx.require_business(bid)
    return ctx.ws(bid, "voice.json")


def load(ctx, bid: str) -> dict:
    f = _file(ctx, bid)
    empty = {"samples": [], "edits": [], "rules": [], "allow": []}
    if not f.is_file():
        return empty
    try:
        return {**empty, **json.loads(f.read_text(encoding="utf-8"))}
    except json.JSONDecodeError as e:
        raise MosError(f"voice.json unreadable: {e}") from None


def _save(ctx, bid: str, v: dict, action: str):
    _file(ctx, bid).write_text(json.dumps(v, indent=1, ensure_ascii=False), encoding="utf-8", newline="\n")
    audit.log(ctx.db, "agent", f"voice.{action}", bid)


def _clean(s: str) -> str:
    s = s.replace("\r\n", "\n").strip()
    if SECRET.search(s):
        raise MosError("that text holds something that looks like a credential")
    return s


def learn(ctx, bid: str, text: str, source: str) -> dict:
    """Samples are things the owner wrote themselves, with a line of --- between them."""
    v = load(ctx, bid)
    have = {x["text"] for x in v["samples"]}
    new = [s for s in (_clean(x) for x in re.split(r"(?m)^---+\s*$", text)) if len(s.split()) >= 4 and s not in have]
    if not new:
        raise MosError("no new samples found; put --- on a line between them")
    v["samples"] = (v["samples"] + [{"at": iso(), "source": source, "text": s[:3000]} for s in new])[-60:]
    _save(ctx, bid, v, "learn")
    return brief(ctx, bid)


def edit(ctx, bid: str, before: str, after: str, why: str = "") -> dict:
    """What the owner changed is the best lesson there is, so it is kept word for word."""
    before, after = _clean(before), _clean(after)
    if not before or not after or before == after:
        raise MosError("give the draft and what the owner changed it to")
    v = load(ctx, bid)
    v["edits"] = (v["edits"] + [{"at": iso(), "before": before[:3000], "after": after[:3000], "why": why.strip()}])[-60:]
    _save(ctx, bid, v, "edit")
    return {"edits_kept": len(v["edits"]), "you_keep_cutting": cut_words(v)}


def rule(ctx, bid: str, text: str, allow: bool = False) -> dict:
    """A standing instruction in the owner's words, or a phrase the check should let through for this project."""
    v, text = load(ctx, bid), _clean(text)
    if not text:
        raise MosError("the rule is empty")
    key = "allow" if allow else "rules"
    v[key] = list(dict.fromkeys(v[key] + [text]))
    _save(ctx, bid, v, "rule")
    return {key: v[key]}


def _words(s: str) -> list[str]:
    return re.findall(r"[a-z][a-z'’-]{3,}", s.lower())


def cut_words(v: dict) -> list[str]:
    """Words the owner took out of at least two different drafts and never puts in themselves."""
    n = Counter(w for e in v["edits"] for w in set(_words(e["before"])) - set(_words(e["after"])) - COMMON)
    own = {w for s in v["samples"] for w in _words(s["text"])} | {w for e in v["edits"] for w in _words(e["after"])}
    return sorted(w for w, c in n.items() if c >= 2 and w not in own)


def brief(ctx, bid: str) -> dict:
    v = load(ctx, bid)
    s = [x["text"] for x in v["samples"]] + [e["after"] for e in v["edits"]]
    out = {"samples": len(v["samples"]), "edits": len(v["edits"]), "rules": v["rules"], "allowed_phrases": v["allow"], "you_keep_cutting": cut_words(v),
           "recent_edits": v["edits"][-6:], "examples": [x["text"][:700] for x in v["samples"][-4:]]}
    if len(s) < ENOUGH:
        return {**out, "habits": f"insufficient data: {len(s)} of {ENOUGH} texts. Look for posts, emails or pages the owner wrote"}
    text = "\n".join(s)
    sent = [x for x in re.split(r"[.!?\n]+", text) if x.strip()]
    words = len(text.split())
    share = lambda f: f"{sum(map(bool, map(f, s)))} of {len(s)}"
    return {**out, "habits": {"words_per_sentence": round(words / max(1, len(sent)), 1), "words_per_text": round(words / len(s)), "texts_with_emoji": share(EMOJI.search),
                              "texts_with_an_exclamation_mark": share(lambda x: "!" in x), "texts_with_a_question": share(lambda x: "?" in x), "texts_with_hashtags": share(lambda x: re.search(r"(?<!\w)#\w", x)),
                              "texts_starting_in_lower_case": share(lambda x: x[0].islower()), "contractions_per_100_words": round(100 * len(re.findall(r"\w['’](?:s|t|re|ll|ve|m|d)\b", text)) / max(1, words), 1),
                              "usual_first_words": [w for w, _ in Counter(" ".join(x.split()[:2]).lower() for x in s).most_common(3)]}}


def problems(ctx, bid: str, text: str) -> list[str]:
    """Phrases a reader has learned to skip, and habits this owner has already corrected."""
    cfg, v = ctx.config("style.json"), load(ctx, bid)
    own = "\n".join([x["text"] for x in v["samples"]] + v["allow"]).lower()
    out = []
    for rx in cfg["cliches"]:
        m = re.search(rx, text, re.I)
        if m and m[0].lower().strip() not in own and not re.search(rx, own, re.I):
            out.append(f"sounds machine-made: {m[0].strip()[:60]!r}")
    words = len(text.split())
    dashes = len(re.findall(r"—| – ", text))
    if dashes > 1 and 100 * dashes / max(1, words) > cfg["max_dashes_per_100_words"] and "—" not in own:
        out.append(f"{dashes} long dashes in {words} words; use full stops or commas")
    bad = [w for w in cut_words(v) if re.search(rf"\b{re.escape(w)}\b", text, re.I)]
    if bad:
        out.append(f"the owner keeps cutting: {', '.join(bad)}")
    return out
