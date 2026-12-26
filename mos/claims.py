"""What copy may say. A risky line passes only when the project has a proven claim for it: the exact words of a saved source.

The patterns also run as JavaScript on the landing page, so they use nothing Python-only."""
from __future__ import annotations

import datetime as dt
import html
import re
import uuid
from urllib.parse import urlsplit

from . import audit
from .core import SECRET, MosError, iso, now, parse_time
from .db import tx

GROUP = r"(?:\w+ ){0,2}(?:users?|customers?|clients?|students?|teachers?|subscribers?|members?|fans|followers|bakers|teams?|people|parents|families|creators|founders|developers|reviews?|schools?|companies|businesses|brands|downloads?|installs?|orders|homeowners|shoppers|locals)\b"
BIG = r"(?:\d{1,3}(?:,\d{3})+\+?|\d{3,}\+?|\d+\+|\d[\d.]*\s?[km]\b\+?|\d[\d.]*\s(?:thousand|million|billion)|(?:tens of |hundreds of )?thousands of|(?:half a |a |one |two |ten )(?:hundred|thousand|million|billion)|(?:hundreds|millions|billions|dozens) of)"
WHO = r"(?:every(?:one|body)|people|owners|students|clients|users|neighbou?rs|doctors?|dentists?|dermatologists?|experts?|scientists?|nurses?|vets?|trainers?|therapists?|chefs?|mechanics?|teachers?|parents?|mums?|moms?|professionals?|pros|celebrities|locals|critics|customers|investors)"
NOT_EST = r"(?:latest|rest|west|test|guest|forest|harvest|contest|request|nearest|closest|interest|chest|nest|vest|quest|protest|suggest|invest|digest|honest|modest|midwest|northwest|southwest|earliest|youngest)"
BODY = r"(?:immun\w+|metaboli\w+|gut|digestion|fat|weight|blood (?:pressure|sugar)|cholesterol|inflammation|wrinkles|ag(?:e?ing)|acne|anxiety|cancer|depression|diabetes|eczema|insomnia|pain|adhd|migraines?|arthritis|stress|toxins?|testosterone|hair loss|memory|focus|flu|colds?)"
# (kind, what is wrong, pattern, ignore capitals)
RULES = [
    ("number", "numeric claim without evidence or a label",
     r"\bper ?cent of\b|\b(?:\d[\d.]*|\w+) per ?cent\b|\d[\d,.]*\s?%(?! (?:rye|wholemeal|wholewheat|cotton|wool|linen|silk|leather|beef|arabica|beeswax|cocoa|cacao)\b)|[$€£]\s?\d|\b\d[\d,.]*\+?\s?x (?:\w+er\b|more|your|the|growth|roi|returns?|revenue|sales|results?|engagement|conversions?)"
     r"|\b\d[\d,.]*\+?\s?(?:users|customers|students|subscribers|reviews|schools|companies|downloads)", True),
    ("crowd", "numeric claim about people without evidence",
     rf"\b{BIG} {GROUP}|\b(?:trusted|loved|adored|preferred|chosen) by\b|\bused by (?:over |more than )?{BIG}|\bjoin (?:over |more than |the )?{BIG}|\b(?:helped|served|taught|saved|sold|shipped|delivered) (?:over |more than )?(?:{BIG}|thousands|millions|hundreds)\b|\bmore \w+ (?:choose|use|trust|prefer|pick)\b|\b(?:everyone|everybody) (?:in|at|from|is|we)\b|\bevery (?:single )?one of our\b|\beveryone(?:['’]s)? (?:loves|uses|switching|talking)\b"
     r"|\b[0-5]\.\d\s?(?:/\s?5|out of 5|stars?\b)|\b5\s?(?:/\s?5\b|out of 5|stars\b)|\b(?:five|5)-star\b"
     r"|\b(?:\d+|nine|eight|four|three) (?:out of|in) (?:every )?(?:\d+|ten|five|four) (?:\w+ ){0,3}(?:recommend|agree|prefer|choose|say|would|love|see|report|switch|trust)", True),
    ("speed", "numeric claim about results without evidence",
     r"\b(?:\d+|two|three|four|five|ten) times (?:faster|cheaper|better|more|as|longer|stronger)\b|\btwice (?:as|the)\b|\bsav(?:e|es|ing|ed) (?:you )?(?:up to )?\d+\+? (?:hours?|minutes?|days?)\b"
     r"|\b(?:by|up to|lose|gain|drop|add) (?:up to |over |an average of )?\d+ (?:points?|pounds?|lbs?|kilos?|kg|grades?|places|positions)\b"
     r"|\b(?:learn|master|speak|lose|gain|earn|grow|heal|transform|fluent(?:ly)?|results?)\b[^.!?\n]{0,40}\bin (?:(?:just|only|under|less than|as little as) (?:\d+|\w+) (?:minutes?|hours?|days?|weeks?|months?)|(?:\d+|\w+) (?:days?|weeks?))\b"
     r"|\b(?:sells?|sold|finds? you|hired|approved|visible|pain[- ]free|debt[- ]free) (?:\w+ ){0,2}(?:in|within) (?:\w+ )?(?:\d+|\w+) (?:hours?|days?|weeks?|months?)\b|\brise \d+ points\b|\b(?:six|seven)[- ]figures?\b|\bin (?:just|only|under|as little as) (?:\d+|one|two|three|four|five|six|seven|ten) (?:sessions?|lessons?|visits?|treatments?|uses|days|weeks)\b|\b(?:job|soulmate|body|body fat|fit|customers|clients|followers|sales|career) (?:in|within) (?:just )?(?:\d+|\w+) (?:days|weeks)\b|\bregrow\w*\b|\badds? (?:years|inches|pounds)\b", True),
    ("boast", "unsupported superlative or guarantee",
     r"#\s?1\b|\bno\.\s?1\b|\bnumber one\b|\btop[- ]rated\b|\baward[- ]winning\b|\b(?:world|industry|market)(?:['’]s)?[- ](?:leading|best|first|class)\b|\bleading \w+ (?:in|for)\b"
     r"|\bbest[- ](?:in|ever|selling)\b|\bthe best\b(?! (?:parts?|bits?|time|way|day)\b)|\bbest (?!served|enjoyed|eaten|kept|stored|used|before)(?:\w+ ){1,2}in \w+|\bunrival+ed\b|\bunbeatable\b|\bunmatched\b|\bsecond to none\b|\bhands down\b"
     rf"|\b(?:the|\w+['’]s) (?!{NOT_EST}\b)\w{{3,}}est (?:\w+[ -]){{1,3}}?(?:in|on|of|around|ever|anywhere|you|money|period|for miles)\b|\b(?!today|let|it|that|here|there|what)\w+['’]s (?!{NOT_EST}\b)(?:\w{{3,}}est|most \w+|favou?rite|only)\b"
     r"|\bmost[- ](?:downloaded|loved|trusted|popular|advanced|accurate|reliable|affordable|effective|powerful|awarded|recommended|reviewed)\b|\bthe (?:world['’]s )?most (?!of\b|people\b|common\b|recent\b|out\b)\w+ \w+\b|\bno other \w+\b|\bthe only \w+ (?:that|you|to)\b|\b(?:the )?future of \w+\b|\bbar none\b|\bby far\b|\bnothing (?:else )?(?:comes close|compares)\b"
     r"|\b(?:\w+er|better|more \w+|less) than (?:any|every|all|other|the competition|the others|most|your current|anyone|anything)\b|\blasts? longer\b|\bcosts? less\b|\b(?:unbreakable|unhackable|unmissable|indestructible|unstoppable|flawless|incomparable|unparalleled|legendary|world[- ]famous)\b", True),
    ("promise", "unsupported superlative or guarantee",
     r"\bguarantee[ds]?\b|\brisk[- ]free\b|\bgo viral\b|\b(?:double|triple|quadruple|10x|skyrocket) your\b|\bnever (?:fail|lose|worry|forget)\b|\bnever (?:[\w']+ ){1,5}again\b"
     r"|\byou(?:['’]ll| will) (?:definitely |always |never )?(?:rank|earn|pass|win|lose|get into|make [$€£]?\d)|\b(?:always|never) (?:works|fails|breaks|crashes|lets you down)\b|\b(?:fail[- ]?proof|foolproof|zero risk|no[- ]risk|pays? for itself|cannot fail|can['’]t fail)\b"
     r"|\bpromised?\b(?= *[.!]|$)|\bno exceptions\b|\b(?:every|each) time, |\bpass \w+(?: \w+){0,3} (?:the )?first time\b|\b(?:fix|solve|cure|remove|beat) any \w+\b|\bor your money back\b|\bwhile you sleep\b|\bno (?:diet|dieting|exercise|effort|experience|skill|willpower|work) (?:needed|required|necessary)\b|\b(?:rich|famous|success|results?|score|sales|followers)\b[^.!?\n]{0,30}\bovernight\b|\bor we(?:['’]ll)? pay\b|\b(?:first|1st) try\b|\bevery single (?:time|\w+er|customer|client|student|user)\b|\bsecret (?:method|formula|trick|system)\b|\bget rich\b|\bquit your (?:day )?job\b|\b(?:every|all) (?:student|customer|client|patient|graduate)s? (?:\w+ )?(?:pass|get|see|land|lose|earn|win)\w*\b", True),
    ("health", "health or science claim without proof",
     rf"\bproven to\b|\b(?:clinically|scientifically|medically|lab)[- ](?:proven|tested|backed|approved)\b|\bbacked by (?:science|research|studies)\b|\bstudies (?:show|prove)\b|\b(?:doctor|dentist|dermatologist|vet|expert|pediatrician)[- ](?:recommended|approved|backed)\b"
     rf"|\b(?:cur|heal|treat|prevent|boost|burn|melt|revers|reduc|reliev|eliminat|lower|strengthen|banish|fight|eras|detoxif|improv|restor|end|stop)(?:s|es|ing|e|ies|y)? (?:[\w'’]+ ){{0,3}}{BODY}\b|\bdetox\w*\b|\bimmunity\b|\bcures? \w+|\bkills? (?:\d[\d.]*|\w+) ?(?:%|per ?cent) of\b|\bvisibl[ey] (?:younger|\w+ reduction|results)\b|\bmiracle\b|\bFDA[- ]approved\b"
     r"|\b(?:chemical|toxin|side[- ]effect)[- ]free\b|\b(?:no|zero|without) side effects\b|\b(?:100%|completely|totally|perfectly) safe\b", True),
    ("scarcity", "urgency or scarcity without proof",
     r"\bonly (?:\d+|a few|a handful|two|three|four|five) (?:\w+ )?(?:left|remaining|spots?|seats?|places|slots?)\b|\b(?:just|last) (?:\d+|a few|two|three) (?:\w+ )?(?:left|remaining|spots?|seats?|slots?)\b|\b(?:offer|sale|deal|price|discount) ends\b|\bends (?:tonight|today|soon|tomorrow|at midnight)\b"
     r"|\blast chance\b|\bdemand is (?:so|very|really)\b|\bonly \w+ (?:of these|of them|exist|were made|will be made)\b|\bselling (?:out|fast)\b|\blimited[- ]time\b|\bprices? (?:are |is )?(?:going|go|goes) up\b|\bact (?:now|fast)\b|\bhurry\b|\bbefore (?:it['’]s|they['’]re) (?:gone|too late)\b|\b(?:almost|nearly) (?:gone|sold out|full)\b|\btoday only\b|\bdon['’]t miss out\b|\bwhile (?:supplies|stocks?) lasts?\b", True),
    ("endorsement", "endorsement without proof",
     rf"\bas (?:seen|featured|heard) (?:on|in|at)\b|\bfeatured (?:on|in|by)\b|(?<!not )(?<!made or )\b(?:recommended|endorsed|approved|used) by (?!you\b)(?:\w+ ){{0,2}}{WHO}\b|(?<!not )(?<!made or )\b(?:recommended|endorsed|approved) by\b"
     rf"|\b{WHO} (?:[\w-]+ ){{0,3}}?(?:trusts?|swears? by|recommends?|agrees?|prefers?|raves?|says? (?:our|we|it|this)|already (?:wear|us|own|switch|lov)\w*|(?:actually )?(?:use|choose|pick) themselves|can['’]t (?:get enough|stop|believe)|loves? (?:it|this|us|our)|(?:do not|don['’]t|won['’]t|hate)(?: \w+)? (?:want|tell|this))\b", True),
    ("endorsement", "a quoted person without proof", r"[\"“][^\"“”]{4,}[\"”]\s*(?:[-–—,]+\s*[A-Z][a-z]+|,?\s*(?:-|–|—)?\s*(?:says?|said|raves?|writes?|according to)\b)", False),
]
SELF_SERVING = {"crowd", "speed", "boast", "promise", "health", "endorsement"}  # the project's own website cannot prove these
NOT_ON_YOUR_WORD = {"health", "endorsement"}  # nor can the owner's say-so
SHORT_LIVED = {"scarcity": 48}  # hours
COMPILED = [(k, why, re.compile(rx, re.I if ci else 0)) for k, why, rx, ci in RULES]
LABEL = re.compile(r"\[(hypothesis|estimated|proposal|owner|gap|budget)\]", re.I)
REF = re.compile(r"\(ev:(ev-[0-9a-f]{10})\)")


class Known(dict):
    """{evidence id: state}, plus the claims that evidence proves. A plain dict works too and proves nothing."""
    proven: list = []
    prices: frozenset = frozenset()


def flat(s: str) -> str:
    s = s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    return " ".join(s.split()).casefold()


def page_text(t: str) -> str:
    """The words on a page, one line per block, without code or styles."""
    t = re.sub(r"(?is)<(script|style|noscript|template)\b.*?</\1>|<!--.*?-->", " ", t)
    t = re.sub(r"(?i)</?(?:p|div|h\d|li|ul|ol|section|article|header|footer|main|nav|tr|td|th|table|br|button|figcaption|blockquote|title)\b[^>]*>", "\n", t)
    return html.unescape(re.sub(r"<[^>]+>", " ", t))


def visible(data: bytes, path: str) -> str:
    """The words a reader of this source would see."""
    t = data.decode("utf-8", "replace")
    return flat(page_text(t) if path.lower().endswith((".html", ".htm")) else t)


def known(ctx, bid: str) -> Known:
    from . import posting, workspace
    states = workspace.evidence_state(ctx, bid)
    k, at = Known((e["id"], e["state"]) for e in states), {e["id"]: parse_time(e["observed_at"]) for e in states}
    paths = dict(ctx.db.execute("SELECT id,path FROM evidence WHERE business_id=?", (bid,)).fetchall())
    read: dict[str, str] = {}

    def source(eid):
        if eid not in read:
            read[eid] = visible(ctx.ws(bid, paths[eid]).read_bytes(), paths[eid]) if k.get(eid) == "fresh" else ""
        return read[eid]
    k.source, k.proven = source, []
    k.prices = frozenset(f"{float(x):.2f}" for x in (posting.product(ctx, bid) or {}).get("prices", []))
    for r in ctx.db.execute("SELECT * FROM claims WHERE business_id=? AND dropped_at IS NULL", (bid,)):
        hours = min([SHORT_LIVED[x] for x in kinds(r["text"]) if x in SHORT_LIVED], default=None)
        if k.get(r["evidence_id"]) == "fresh" and flat(r["quote"]) in source(r["evidence_id"]) and (hours is None or now() - at[r["evidence_id"]] < dt.timedelta(hours=hours)):
            k.proven.append(r["text"])
    return k


def risky(text: str) -> list[tuple[int, int, str, str]]:
    return [(m.start(), m.end(), kind, why) for kind, why, rx in COMPILED for m in rx.finditer(text)]


def kinds(text: str) -> set[str]:
    return {k for _, _, k, _ in risky(text)}


def _covered(line: str, proven: list[str]) -> list[tuple[int, int]]:
    out = []
    for p in proven:
        rx = r"(?<!\w)" + r"[\s]+".join(re.escape(w).replace("'", "['’]") for w in p.split()) + r"(?!\w)"
        out += [m.span() for m in re.finditer(rx, line, re.I)]
    return out


def check_text(text: str, k: dict[str, str], public: bool = False, evidence: list[str] = ()) -> list[str]:
    """`public` is for words customers will read: labels and evidence tags excuse nothing there, only a proven claim does.
    Deterministic checks only. Judgement about relevance and tone belongs to the mos-qa agent."""
    out, proven, prices = [], getattr(k, "proven", []), getattr(k, "prices", ())
    source = getattr(k, "source", lambda e: "")
    out += [f"evidence {e} is {k.get(e, 'not in this business')}" for e in evidence if k.get(e) != "fresh"]
    for n, line in enumerate(text.splitlines(), 1):
        refs = REF.findall(line)
        out += [f"line {n}: evidence {e} is {k.get(e, 'not in this business')}" for e in refs if k.get(e) != "fresh"]
        observed = "[observed]" in line
        if observed and not refs:
            out.append(f"line {n}: [observed] without an evidence reference")
        if public and (refs or observed or LABEL.search(line)):
            out.append(f"line {n}: a draft label or evidence tag was left in published text")
        spans, said = _covered(line, proven), set()
        for a, b, kind, why in risky(line):
            if any(x <= a and b <= y for x, y in spans) or why in said:
                continue
            if not public and ((observed and refs) or (kind not in ("boast", "promise") and LABEL.search(line))):
                continue  # a working note, which says plainly what it is
            price = re.match(r"[$€£]\s?(\d+(?:\.\d+)?)", line[a:]) if kind == "number" else None
            if price and f"{float(price[1]):.2f}" in prices:
                continue  # listed in product.toml
            if kind == "number" and any(flat(line[a:b]) in source(e) for e in evidence):
                continue  # the figure itself stands in the source this line names
            said.add(why)
            out.append(f"line {n}: {why}: {line[a:b].strip()[:60]!r}")
        if SECRET.search(line):
            out.append(f"line {n}: looks like a credential")
    return out


def check(ctx, bid: str, text: str) -> list[str]:
    """Everything the checks have to say about words meant for customers."""
    from . import voice
    ctx.require_business(bid)
    return check_text(text, known(ctx, bid), public=True) + voice.problems(ctx, bid, text)


# ---------- the claims a project has proved ----------

def _numbers(s: str) -> set[str]:
    return {x.replace(",", "").rstrip(".") for x in re.findall(r"\d[\d,.]*", s)} | set(re.findall(r"\b(?:hundred|thousand|million|billion|dozen|twice|double|triple|half)(?=s?\b)", s.lower()))


def add(ctx, bid: str, text: str, eid: str, quote: str) -> dict:
    """Records a claim word for word, with the words in the source that prove it."""
    from . import workspace
    ctx.require_business(bid)
    text, quote = " ".join(text.split()), " ".join(quote.split())
    e = ctx.db.execute("SELECT * FROM evidence WHERE business_id=? AND id=?", (bid, eid)).fetchone()
    if not e:
        raise MosError(f"evidence {eid} is not in this business")
    state = next(x["state"] for x in workspace.evidence_state(ctx, bid) if x["id"] == eid)
    if state != "fresh":
        raise MosError(f"evidence {eid} is {state}; capture the source again")
    kind = kinds(text)
    if not kind:
        raise MosError("nothing in that line needs proof; write it as it is")
    if len(text) > 160:
        raise MosError("a claim is one short line, 160 characters at most")
    if len(quote) < 8 or len(quote.split()) < 2:
        raise MosError("quote at least two words of the source, so a reader can see what it says")
    if flat(quote) not in visible(ctx.ws(bid, e["path"]).read_bytes(), e["path"]):
        raise MosError("those exact words are not in the source; copy them from it")
    gone = _numbers(text) - _numbers(quote)
    if gone:
        raise MosError(f"the quote does not contain {', '.join(sorted(gone))}")
    host = (urlsplit(e["source"]).hostname or "").removeprefix("www.")
    if e["kind"] == "page" and host in ctx.business_config(bid)["allowed_domains"] and kind & SELF_SERVING:
        raise MosError("the project's own website saying so is not proof of that; use a count, an outside page, or the owner's own statement")
    if e["quality"] == "owner_stated" and kind & NOT_ON_YOUR_WORD:
        raise MosError("a health claim or an endorsement needs the outside source itself, not only the owner's word")
    if e["quality"] == "estimated":
        raise MosError("an estimate cannot prove a claim")
    cid = "c-" + uuid.uuid4().hex[:8]
    with tx(ctx.db) as c:
        c.execute("INSERT INTO claims VALUES(?,?,?,?,?,?,NULL)", (bid, cid, text, eid, quote, iso()))
        audit.log(c, "agent", "claim.add", bid, id=cid, text=text, evidence=eid)
    return {"claim": cid, "text": text, "rests_on": "the owner's word" if e["quality"] == "owner_stated" else e["source"]}


def listing(ctx, bid: str) -> list[dict]:
    ctx.require_business(bid)
    good = set(known(ctx, bid).proven)
    return [{"id": r["id"], "claim": r["text"], "proof": r["quote"], "source": r["source"], "rests_on": "the owner's word" if r["quality"] == "owner_stated" else "a saved source",
             "usable": r["text"] in good} for r in
            ctx.db.execute("SELECT c.*,e.source,e.quality FROM claims c JOIN evidence e ON e.business_id=c.business_id AND e.id=c.evidence_id "
                           "WHERE c.business_id=? AND c.dropped_at IS NULL ORDER BY c.created_at", (bid,))]


def drop(ctx, bid: str, cid: str) -> dict:
    with tx(ctx.db) as c:
        if not c.execute("UPDATE claims SET dropped_at=? WHERE business_id=? AND id=? AND dropped_at IS NULL", (iso(), bid, cid)).rowcount:
            raise MosError(f"no claim {cid} in {bid}")
        audit.log(c, "operator", "claim.drop", bid, id=cid)
    return {"dropped": cid}
