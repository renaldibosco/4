"""Everything KDP asks for, worked out and checked, as a sheet you can copy from.

Sources (Kindle Direct Publishing Help, checked December 2026):
  margins:  "Set Trim Size, Bleed, and Margins" — inside margin by page count, outside at least 0.25 in
  cover:    "Create a Paperback Cover" — spine = pages × 0.002252 in (white) or 0.0025 in (cream);
            width = bleed + back + spine + front + bleed, height = bleed + trim + bleed, bleed 0.125 in;
            spine text only on books of more than 79 pages
  keywords: up to seven; series number as a digit only; descriptions count HTML tags as characters
  prices:   "eBook List Price Requirements" — 70 % royalty band $2.99–$12.99 on Amazon.com from 7 July 2026,
            ₹99–₹599 on Amazon.in. Bands change: check the page before you publish.
"""
from __future__ import annotations

import html
import re

from .pdf import kdp_inside_margin
from .project import Book
from .text import plain

SPINE_PER_PAGE = {"white": 0.002252, "cream": 0.0025}
BLEED = 0.125
DESCRIPTION_LIMIT = 4000
BANDS_70 = {"usd": (2.99, 12.99), "inr": (99, 599)}
DESCRIPTION_TAGS = {"b", "i", "u", "em", "strong", "br", "p", "h4", "h5", "h6", "ul", "ol", "li"}


def spine_width(pages: int, paper: str = "cream") -> float:
    return round(pages * SPINE_PER_PAGE[paper], 4)


def cover_size(book: Book, pages: int) -> dict:
    paper = book.meta.get("print", {}).get("paper", "cream")
    if paper not in SPINE_PER_PAGE:
        raise ValueError("paper is cream or white")
    w, h = book.trim
    spine = spine_width(pages, paper)
    return {"paper": paper, "spine_in": spine, "width_in": round(BLEED + w + spine + w + BLEED, 4), "height_in": round(BLEED + h + BLEED, 4),
            "width_mm": round((BLEED * 2 + w * 2 + spine) * 25.4, 1), "height_mm": round((BLEED * 2 + h) * 25.4, 1),
            "spine_text": pages > 79}


def description_html(text: str) -> str:
    """Plain paragraphs become <p>…</p>, *italic* and **bold** become <i> and <b>: the HTML KDP's editor keeps."""
    paras = [p.strip() for p in re.split(r"\n\s*\n", (text or "").strip()) if p.strip()]
    out = []
    for p in paras:
        t = html.escape(plain_marks(p), quote=False)
        t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
        t = re.sub(r"(?<![\w*])\*(.+?)\*(?![\w*])", r"<i>\1</i>", t)
        out.append(f"<p>{' '.join(t.split())}</p>")
    return "".join(out)


def plain_marks(text: str) -> str:
    from .text import smart
    return smart(text)


def checks(book: Book, pages: int | None = None) -> list[dict]:
    """Problems KDP would refuse or readers would notice. level is 'error' or 'warn'."""
    out = []

    def add(level, field, msg):
        out.append({"level": level, "field": field, "message": msg})

    title, sub = book.title, book.get("subtitle", "")
    if not book.get("title"):
        add("error", "title", "the book has no title")
    if re.search(r"\b(box(ed)? set|bundle|collection of \d+)\b", f"{title} {sub}", re.I):
        add("warn", "title", "KDP does not want a title to suggest a bundled or boxed set")
    if re.search(r"\b(book|vol(ume)?|part)\s*\d+\b", book.get("series", ""), re.I):
        add("error", "series", "give the series name alone; the number goes in series_number")
    sn = book.meta.get("series_number", 0)
    if book.get("series") and not (isinstance(sn, int) and sn > 0):
        add("error", "series_number", "a series book needs its number as a digit, like 2")
    kws = [k for k in (book.get("keywords") or []) if str(k).strip()]
    if len(kws) > 7:
        add("error", "keywords", f"KDP takes up to seven keywords; there are {len(kws)}")
    if not kws:
        add("warn", "keywords", "no keywords: add up to seven words or short phrases readers would search for")
    for k in kws:
        if re.search(r"\b(free|bestsell|#1|kindle unlimited|new release)\b", str(k), re.I):
            add("error", "keywords", f"“{k}”: claims about price, sales or programmes are not allowed as keywords")
        if title and str(k).strip().lower() == title.lower():
            add("warn", "keywords", f"“{k}” repeats the title, which is already searched")
    desc = description_html(book.get("description", ""))
    if not plain(book.get("description", "")).strip():
        add("error", "description", "the book needs a description")
    elif len(desc) > DESCRIPTION_LIMIT:
        add("error", "description", f"the description is {len(desc)} characters with its HTML tags; KDP's limit is {DESCRIPTION_LIMIT}")
    elif len(plain(book.get("description", "")).split()) < 60:
        add("warn", "description", "the description is under 60 words; KDP suggests about 150")
    price = book.meta.get("price", {})
    for cur, (lo, hi) in BANDS_70.items():
        v = price.get(f"ebook_{cur}")
        if v is not None and not lo <= float(v) <= hi:
            sym = "$" if cur == "usd" else "₹"
            add("warn", f"price.ebook_{cur}", f"{sym}{v} is outside the 70 % royalty band ({sym}{lo}–{sym}{hi}); it would earn 35 %")
    if pages is not None:
        if pages < 24:
            add("error", "pages", f"a KDP paperback needs at least 24 pages; this is {pages}")
        elif pages > 828:
            add("error", "pages", f"{pages} pages is more than KDP prints in one paperback")
        elif pages <= 79:
            add("warn", "pages", "79 pages or fewer: KDP will not print text on the spine")
    if book.get("isbn") and not re.fullmatch(r"(97[89])?\d{9}[\dX]", re.sub(r"[\s-]", "", book.get("isbn"))):
        add("error", "isbn", "that does not look like an ISBN-10 or ISBN-13")
    return out


def sheet(book: Book, pages: int, inside_margin: float) -> str:
    """A Markdown sheet with every field in the order KDP asks for it."""
    c = cover_size(book, pages)
    w, h = book.trim
    kws = [k for k in (book.get("keywords") or []) if str(k).strip()]
    issues = checks(book, pages)
    lines = [f"# {book.title} — KDP sheet", "",
             "## Book details", "",
             f"- **Language:** {book.get('language', 'en')}",
             f"- **Title:** {book.title}",
             f"- **Subtitle:** {book.get('subtitle', '—')}",
             f"- **Series:** {book.get('series', '—')}" + (f", number {book.meta.get('series_number')}" if book.get("series") else ""),
             f"- **Author:** {book.author}",
             f"- **Keywords ({len(kws)} of 7):** " + ("; ".join(kws) or "—"),
             f"- **Categories:** " + ("; ".join(book.get("categories") or []) or "—"),
             "", "**Description** (paste into the editor's source view):", "", "```html", description_html(book.get("description", "")), "```", "",
             "## Paperback", "",
             f"- **Trim:** {w} × {h} in, no bleed; **paper:** {c['paper']}",
             f"- **Pages:** {pages} (even, as KDP prints them)",
             f"- **Inside margin used:** {inside_margin:.3f} in (KDP's minimum at this length: {kdp_inside_margin(pages)} in)",
             f"- **Spine:** {c['spine_in']:.4f} in" + ("" if c["spine_text"] else " (too thin for spine text)"),
             f"- **Full-wrap cover:** {c['width_in']:.3f} × {c['height_in']:.3f} in ({c['width_mm']} × {c['height_mm']} mm), with 0.125 in bleed",
             f"- **Words:** {book.word_count:,} in {len(book.chapters)} chapters",
             "", "## eBook price", ""]
    price = book.meta.get("price", {})
    for cur, (lo, hi) in BANDS_70.items():
        v = price.get(f"ebook_{cur}")
        if v is not None:
            sym = "$" if cur == "usd" else "₹"
            ok = lo <= float(v) <= hi
            lines.append(f"- {sym}{v}: {'in' if ok else 'outside'} the 70 % royalty band ({sym}{lo}–{sym}{hi})")
    lines += ["", "Price bands change; check KDP's *eBook List Price Requirements* page before publishing.", "", "## Checks", ""]
    lines += [f"- {'⛔' if i['level'] == 'error' else '⚠️'} **{i['field']}**: {i['message']}" for i in issues] or ["- ✅ nothing to fix"]
    return "\n".join(lines) + "\n"
