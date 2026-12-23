"""The continuity editor: the things a careful reader notices and an author, rereading, does not.

- **Names**: every character and place, how often, and where they first appear; and spellings that are
  one letter away from a much commoner name (Meera … Mira), which are nearly always slips.
- **Time**: years, ages, weekdays, months, seasons and festivals, chapter by chapter, so a timeline can be checked.
- **Echoes**: four-word phrases used again and again, and favourite words used too often.
- **Pace**: words, reading time, dialogue share and sentence length per chapter.
- **Series bible**: the names of book one, so book two can be checked against them.
"""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from .project import Book
from .text import plain

NOT_NAMES = set("""I A An The And But Or Nor So Yet For If When While Then There Here This That These Those It Its He She They We You
His Her Their Our Your My Me Him Them Us What Who Why How Where Which Whose Whom Yes No Not Oh Ah Well Now Just Only Even
Mr Mrs Ms Dr Sir Madam Miss Saint St Chapter Part Book One Two Three Four Five Six Seven Eight Nine Ten Once After Before
Monday Tuesday Wednesday Thursday Friday Saturday Sunday January February March April May June July August September October
November December God Lord OK Okay All Some Every Each Both Neither Either Perhaps Maybe Still Again Later Soon Never Always
At In On Of To From By With Without Into Onto Over Under Above Below Between Through Across Around Behind Beside Along Up Down
Do Does Did Is Are Was Were Be Been Being Have Has Had Can Could Would Should Will Shall May Might Must Let Please Thank Thanks
Hello Goodbye Good Bye Sorry Look See Come Go Get Tell Said Says""".split())
DAYS = r"Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday"
MONTHS = r"January|February|March|April|May|June|July|August|September|October|November|December"
FESTIVALS = r"Diwali|Deepavali|Pongal|Onam|Holi|Eid|Christmas|Easter|New Year|Navaratri|Dussehra|Ramadan|Sankranti|Vishu|Ugadi"
SEASONS = r"monsoon|summer|winter|spring|autumn|harvest"
NUM = r"(?:\d{1,3}|(?:twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)(?:-(?:one|two|three|four|five|six|seven|eight|nine))?|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen)"
TIME = re.compile(
    rf"\b(?:(?:19|20)\d\d|(?:{DAYS})|(?:{MONTHS})(?:\s+\d{{1,2}})?|(?:{FESTIVALS})|(?:the\s+)?(?:{SEASONS})"
    rf"|{NUM}\s+(?:years?|months?|weeks?|days?)\s+(?:old|ago|later|before|after|earlier)|aged?\s+{NUM}|{NUM}-year-old|turned\s+{NUM}|\w+(?:th|st|nd|rd)\s+birthday"
    rf"|(?:the\s+)?(?:next|following|previous)\s+(?:morning|day|week|month|year))\b", re.I)
STOP = set("""the a an and or but of to in on at for with from by as is was were be been it its he she they we you i his her their our
your my me him them us that this these those there here not no so if then than when while what who which into out up down
over under just had has have did do does said says""".split())
ADVERB_SKIP = {"only", "family", "early", "likely", "reply", "supply", "fly", "july", "lily", "ugly", "holy", "daily", "belly",
               "rally", "bully", "jolly", "silly", "lonely", "lovely", "friendly", "elderly", "italy", "sally", "emily", "molly",
               "kelly", "billy", "rely", "apply", "ally", "folly", "chilly", "hilly", "jelly", "telly", "fully", "lily"}


def _sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?…])[”’\"]?\s+(?=[“‘\"A-Z])", text) if s.strip()]


def _edit1(a: str, b: str) -> bool:
    """True if a and b differ by one insertion, deletion, substitution or swap of neighbours."""
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        diff = [i for i in range(len(a)) if a[i] != b[i]]
        return len(diff) == 1 or (len(diff) == 2 and diff[1] == diff[0] + 1 and a[diff[0]] == b[diff[1]] and a[diff[1]] == b[diff[0]])
    if len(a) > len(b):
        a, b = b, a
    for i in range(len(b)):
        if a == b[:i] + b[i + 1:]:
            return True
    return False


SPEECH = {"said", "asked", "replied", "whispered", "shouted", "called", "says", "asks", "murmured", "answered", "cried", "laughed", "added"}


def _base(tok: str) -> str:
    if tok.endswith(("’s", "'s")):
        return tok[:-2]
    return tok.rstrip("’'")


def _all_sentences(ch):
    for para in ch.text.split("\n\n"):
        yield from _sentences(para)


def _is_name(tok: str) -> bool:
    return tok[:1].isupper() and tok not in NOT_NAMES and not tok.isupper() and len(tok) > 1


def _sound(name: str) -> str:
    """A rough key for names that are spelt several ways in English: Meera/Mira, Saravanan/Sharavanan, Lakshmi/Laxmi."""
    t = name.lower()
    for a, b in (("ksh", "x"), ("ks", "x"), ("ee", "i"), ("ii", "i"), ("oo", "u"), ("uu", "u"), ("aa", "a"), ("th", "t"), ("dh", "d"), ("sh", "s"),
                 ("kh", "k"), ("ph", "f"), ("bh", "b"), ("gh", "g"), ("w", "v"), ("z", "s")):
        t = t.replace(a, b)
    t = re.sub(r"(.)\1+", r"\1", t)
    return re.sub(r"y$", "i", t)


def names(book: Book) -> dict[str, dict]:
    """Capitalised words and runs of them that do not begin a sentence: the people and places."""
    found: dict[str, dict] = {}

    def count(name, ci):
        d = found.setdefault(name, {"count": 0, "first": ci, "chapters": Counter()})
        d["count"] += 1
        d["chapters"][ci] += 1

    starts = []  # sentence-initial words, decided once every chapter has been read
    for ci, ch in enumerate(book.chapters, 1):
        for sent in _all_sentences(ch):
            pairs = re.findall(r"[“‘\"(]*([A-Za-z\u00C0-\u024F][\w’'-]*)([,.;:!?…”’\")—–]*)", sent)
            toks = [_base(t) for t, _ in pairs]
            stops = [bool(p.strip("’")) for _, p in pairs]  # punctuation after this word ends a run of names
            if not toks:
                continue
            starts.append((toks[0], toks[1].lower() if len(toks) > 1 else "", ci))
            i = 1  # the first word of a sentence is capitalised anyway
            while i < len(toks):
                if _is_name(toks[i]):
                    j = i + 1
                    while j < len(toks) and _is_name(toks[j]) and not stops[j - 1]:
                        j += 1
                    run = toks[i:j]
                    for name in [" ".join(run)] + (run if len(run) > 1 else []):
                        count(name, ci)
                    i = j
                else:
                    i += 1
    # a sentence-initial word counts if the name is known from elsewhere, or if a speech verb follows ("Meera said")
    for tok, nxt, ci in starts:
        if _is_name(tok) and (tok in found or nxt in SPEECH):
            count(tok, ci)
    return {k: {"count": v["count"], "first": min(v["chapters"]), "chapters": dict(v["chapters"])} for k, v in found.items()}


def spelling_slips(found: dict[str, dict], known: dict[str, dict] | None = None) -> list[dict]:
    """Rare names one letter from a common one. With `known` (a series bible), checks against the earlier books too."""
    single = {k: v for k, v in found.items() if " " not in k and len(k) >= 4}
    pool = {k: dict(v) for k, v in single.items()}
    for k, v in (known or {}).items():  # names from the earlier book count towards how established a spelling is
        if " " not in k and len(k) >= 4:
            old = pool.get(k, {"count": 0, "first": 0, "chapters": {}})
            pool[k] = {**old, "count": old["count"] + v.get("count", 1), "earlier": True}
    out = []
    for rare, rv in single.items():
        for common, cv in pool.items():
            if rare == common or not (_edit1(rare.lower(), common.lower()) or _sound(rare) == _sound(common)):
                continue
            earlier = cv.get("earlier") and rare not in (known or {})
            if earlier or (rv["count"] <= 2 and cv["count"] >= 3 * rv["count"]):
                out.append({"name": rare, "count": rv["count"], "chapters": sorted(rv["chapters"]), "likely": common,
                            "likely_count": cv["count"], "from_earlier_book": bool(earlier)})
    return sorted(out, key=lambda d: (-d["likely_count"], d["name"]))


def timeline(book: Book) -> list[dict]:
    out = []
    for ci, ch in enumerate(book.chapters, 1):
        text = ch.text
        for m in TIME.finditer(text):
            a, b = max(0, m.start() - 60), min(len(text), m.end() + 60)
            out.append({"chapter": ci, "cue": m.group(0), "context": ("…" if a else "") + " ".join(text[a:b].split()) + ("…" if b < len(text) else "")})
    return out


def echoes(book: Book, n: int = 4, min_count: int = 3) -> list[dict]:
    grams: Counter = Counter()
    where: dict[str, set] = defaultdict(set)
    for ci, ch in enumerate(book.chapters, 1):
        for sent in _sentences(ch.text.replace("\n\n", " ")):
            w = re.findall(r"[a-z’']+", sent.lower())
            for i in range(len(w) - n + 1):
                g = w[i:i + n]
                if sum(x not in STOP for x in g) >= 2:
                    k = " ".join(g)
                    grams[k] += 1
                    where[k].add(ci)
    return [{"phrase": k, "count": c, "chapters": sorted(where[k])} for k, c in grams.most_common(40) if c >= min_count][:20]


def favourite_words(book: Book, top: int = 12) -> list[dict]:
    words = [w for ch in book.chapters for w in re.findall(r"[a-z’']+", ch.text.lower())]
    total = max(1, len(words))
    c = Counter(w for w in words if w not in STOP and len(w) > 3)
    # crutch words writers lean on; a rate over ~1 per 1,000 words is worth a look
    crutch = ["just", "really", "very", "suddenly", "somehow", "almost", "seemed", "felt", "realised", "realized", "began", "started",
              "looked", "turned", "nodded", "sighed", "shrugged", "smiled", "quite", "rather", "actually", "literally"]
    out = [{"word": w, "count": c[w], "per_1000": round(1000 * c[w] / total, 2)} for w in crutch if c[w]]
    return sorted(out, key=lambda d: -d["per_1000"])[:top]


def pace(book: Book) -> list[dict]:
    rows = []
    for ci, ch in enumerate(book.chapters, 1):
        text = ch.text
        words = re.findall(r"[A-Za-z’']+", text)
        quoted = sum(len(re.findall(r"[A-Za-z’']+", a or b)) for a, b in re.findall(r"“([^”]*)”|\"([^\"]*)\"", text))
        sents = _sentences(text.replace("\n\n", " "))
        adverbs = [w for w in words if w.lower().endswith("ly") and len(w) > 4 and w.lower() not in ADVERB_SKIP]
        rows.append({"chapter": ci, "title": ch.title, "words": len(words), "minutes": round(len(words) / 230, 1),
                     "dialogue": round(quoted / max(1, len(words)), 2), "sentence_words": round(len(words) / max(1, len(sents)), 1),
                     "ly_adverbs": len(adverbs)})
    return rows


def report(book: Book, bible: dict | None = None) -> dict:
    found = names(book)
    people = sorted(({"name": k, **v} for k, v in found.items() if v["count"] >= 2 or " " in k), key=lambda d: -d["count"])
    out = {"title": book.title, "words": book.word_count, "chapters": len(book.chapters),
           "names": people[:60], "slips": spelling_slips(found, (bible or {}).get("names")), "timeline": timeline(book),
           "echoes": echoes(book), "crutch_words": favourite_words(book), "pace": pace(book)}
    if bible:
        old = set((bible or {}).get("names", {}))
        out["returning"] = sorted(n for n in found if n in old)
        out["new"] = sorted(n for n, v in found.items() if n not in old and v["count"] >= 2)
    return out


def bible(book: Book) -> dict:
    """What a sequel must stay true to: names with counts and first chapters, and the time cues."""
    return {"title": book.title, "series": book.get("series", ""), "number": book.meta.get("series_number", 0),
            "names": {k: {"count": v["count"], "first": v["first"]} for k, v in names(book).items() if v["count"] >= 2},
            "timeline": [{"chapter": t["chapter"], "cue": t["cue"]} for t in timeline(book)]}


def save_bible(book: Book, path: str | Path) -> Path:
    Path(path).write_text(json.dumps(bible(book), ensure_ascii=False, indent=1), encoding="utf-8")
    return Path(path)


def as_markdown(r: dict) -> str:
    L = [f"# Continuity — {r['title']}", "", f"{r['words']:,} words in {r['chapters']} chapters.", ""]
    L += ["## Possible spelling slips", ""]
    L += [f"- **{s['name']}** ({s['count']}×, ch. {', '.join(map(str, s['chapters']))}) — did you mean **{s['likely']}**"
          f" ({s['likely_count']}×{', in the earlier book' if s['from_earlier_book'] else ''})?" for s in r["slips"]] or ["- none found"]
    L += ["", "## Names", "", "| Name | Times | First chapter |", "|---|---|---|"]
    L += [f"| {n['name']} | {n['count']} | {n['first']} |" for n in r["names"][:30]]
    if "returning" in r:
        L += ["", f"**Returning from the earlier book:** {', '.join(r['returning']) or '—'}", "",
              f"**New in this book:** {', '.join(r['new']) or '—'}"]
    L += ["", "## Time", ""]
    L += [f"- ch. {t['chapter']}: **{t['cue']}** — {t['context']}" for t in r["timeline"]] or ["- no dates, ages or seasons mentioned"]
    L += ["", "## Echoes", ""]
    L += [f"- “{e['phrase']}” ×{e['count']} (ch. {', '.join(map(str, e['chapters']))})" for e in r["echoes"]] or ["- none repeated three times"]
    L += ["", "## Crutch words (per 1,000 words)", ""]
    L += [f"- {w['word']}: {w['count']} ({w['per_1000']})" for w in r["crutch_words"]] or ["- none"]
    L += ["", "## Pace", "", "| # | Chapter | Words | Minutes | Dialogue | Words per sentence | -ly adverbs |", "|---|---|---|---|---|---|---|"]
    L += [f"| {p['chapter']} | {p['title']} | {p['words']:,} | {p['minutes']} | {int(p['dialogue'] * 100)} % | {p['sentence_words']} | {p['ly_adverbs']} |"
          for p in r["pace"]]
    return "\n".join(L) + "\n"
