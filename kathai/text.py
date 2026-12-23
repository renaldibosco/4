"""A small, strict Markdown for novels, and the typography that makes it look printed.

One parser feeds both the EPUB and the print PDF, so the two never disagree:

    # Chapter title           the chapter's title (first line of a chapter file)
    ## A heading               a heading inside a chapter
    plain paragraphs           separated by a blank line; single line breaks are joined
    ***  or  * * *  or  ---    a scene break
    > a quotation              an epigraph or a letter, set apart
    *italic*  _italic_  **bold**
    <!-- a note to yourself -->   left out of every book file
"""
from __future__ import annotations

import html
import re
from dataclasses import dataclass

BREAK = re.compile(r"^\s*(\*\s*\*\s*\*|-{3,}|_{3,}|#\s*#\s*#|⁂)\s*$")
COMMENT = re.compile(r"<!--.*?-->", re.S)


@dataclass
class Block:
    kind: str          # "p" | "h2" | "break" | "quote"
    text: str = ""     # raw text with *emphasis* marks still in it
    first: bool = False  # the first paragraph after a heading or a break: no indent


def smart(text: str) -> str:
    """Straight quotes to curly ones, -- to an em dash, ... to an ellipsis."""
    t = text.replace("...", "…").replace(" -- ", " — ").replace("--", "—")
    t = re.sub(r"(?<=\w)'(?=\w)", "’", t)                       # don't, it's, Krishnagiri's
    t = re.sub(r"'(?=\d0s\b)", "’", t)                            # the '90s
    t = re.sub(r'(^|[\s(\[{—–-])"', "\\1“", t)                   # opening double
    t = t.replace('"', "”")
    t = re.sub(r"(^|[\s(\[{—–-])'", "\\1‘", t)                   # opening single
    t = t.replace("'", "’")
    return t


INLINE = [
    (re.compile(r"\*\*(?=\S)(.+?)(?<=\S)\*\*"), "b"),
    (re.compile(r"(?<![\w*])\*(?=\S)(.+?)(?<=\S)\*(?![\w*])"), "i"),
    (re.compile(r"(?<![\w_])_(?=\S)(.+?)(?<=\S)_(?![\w_])"), "i"),
]


def inline(text: str, flavour: str) -> str:
    """Escape the text and turn emphasis marks into tags. flavour is 'xhtml' (em/strong) or 'rl' (reportlab i/b)."""
    t = html.escape(smart(text), quote=False)
    tags = {"b": "strong", "i": "em"} if flavour == "xhtml" else {"b": "b", "i": "i"}
    for rx, kind in INLINE:
        t = rx.sub(lambda m: f"<{tags[kind]}>{m.group(1)}</{tags[kind]}>", t)
    return t


def plain(text: str) -> str:
    """The words alone, for counting and checking."""
    t = smart(text)
    for rx, _ in INLINE:
        t = rx.sub(r"\1", t)
    return t


def parse(markdown: str) -> tuple[str | None, list[Block]]:
    """A chapter's title (its first '# ' line, if any) and its blocks."""
    text = COMMENT.sub("", markdown.replace("\r\n", "\n").replace("\t", "    "))
    title, blocks, para, quote = None, [], [], []
    after_break = True

    def flush():
        nonlocal para, quote, after_break
        if para:
            blocks.append(Block("p", " ".join(s.strip() for s in para), first=after_break))
            after_break = False
        if quote:
            blocks.append(Block("quote", " ".join(s.strip() for s in quote)))
            after_break = True
        para, quote = [], []

    for line in text.split("\n"):
        s = line.strip()
        if not s:
            flush()
            continue
        if BREAK.match(s):
            flush()
            if blocks and blocks[-1].kind != "break":
                blocks.append(Block("break"))
            after_break = True
            continue
        m = re.match(r"^(#{1,3})\s+(.*)$", s)
        if m:
            flush()
            if len(m.group(1)) == 1 and title is None and not blocks:
                title = m.group(2).strip()
            else:
                blocks.append(Block("h2", m.group(2).strip()))
            after_break = True
            continue
        if s.startswith(">"):
            if para:
                flush()
            quote.append(s.lstrip(">").strip())
            continue
        if quote:
            flush()
        para.append(s)
    flush()
    while blocks and blocks[-1].kind == "break":
        blocks.pop()
    return title, blocks


def words(text: str) -> list[str]:
    return re.findall(r"[A-Za-z\u00C0-\u024F\u0B80-\u0BFF\u0900-\u097F]+(?:[’'][A-Za-z]+)?", plain(text))


NUMBER_WORDS = ["Zero", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten", "Eleven", "Twelve",
                "Thirteen", "Fourteen", "Fifteen", "Sixteen", "Seventeen", "Eighteen", "Nineteen", "Twenty"]
TENS = {20: "Twenty", 30: "Thirty", 40: "Forty", 50: "Fifty", 60: "Sixty", 70: "Seventy", 80: "Eighty", 90: "Ninety"}


def number_word(n: int) -> str:
    """Chapter numbers in words: One … Ninety-Nine (digits after that)."""
    if n <= 20:
        return NUMBER_WORDS[n]
    if n < 100:
        tens, ones = n // 10 * 10, n % 10
        return TENS[tens] + (f"-{NUMBER_WORDS[ones]}" if ones else "")
    return str(n)
