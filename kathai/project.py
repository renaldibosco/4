"""A book on disk: book.toml for the details, chapters/*.md for the text, cover.jpg if there is one."""
from __future__ import annotations

import re
import tomllib
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from .text import Block, parse, plain, words

TRIMS = {"5x8": (5.0, 8.0), "5.25x8": (5.25, 8.0), "5.5x8.5": (5.5, 8.5), "6x9": (6.0, 9.0)}

TEMPLATE = '''title = "{title}"
subtitle = ""
author = "{author}"
language = "en"

# a series: the name alone, and the number as a digit
series = ""
series_number = 0

publisher = ""
year = {year}
isbn = ""          # the paperback's ISBN, if you have one (KDP can give a free one)
identifier = ""    # left empty, a stable id is made from the title and author

description = """
Two or three short paragraphs that make a stranger want to read the first page.
"""
keywords = []      # up to seven words or short phrases readers would search for
categories = []
dedication = ""
fiction_notice = true
also_by = []
rights = "All rights reserved."

[print]
trim = "5x8"       # 5x8, 5.25x8, 5.5x8.5 or 6x9 inches
paper = "cream"    # cream or white
font_size = 11.5

[price]
ebook_inr = 149
ebook_usd = 2.99
'''


@dataclass
class Chapter:
    name: str                 # file name, e.g. 01-the-bus.md
    title: str
    blocks: list[Block]
    source: str

    @property
    def text(self) -> str:
        return "\n\n".join(plain(b.text) for b in self.blocks if b.text)

    @property
    def word_count(self) -> int:
        return len(words(self.text))


@dataclass
class Book:
    root: Path
    meta: dict
    chapters: list[Chapter] = field(default_factory=list)
    cover: Path | None = None

    def get(self, key, default=None):
        v = self.meta.get(key, default)
        return default if v in (None, "") else v

    @property
    def title(self) -> str:
        return self.get("title", "Untitled")

    @property
    def author(self) -> str:
        return self.get("author", "Anonymous")

    @property
    def trim(self) -> tuple[float, float]:
        t = str(self.meta.get("print", {}).get("trim", "5x8"))
        if t not in TRIMS:
            raise ValueError(f"trim must be one of {', '.join(TRIMS)}, not {t!r}")
        return TRIMS[t]

    @property
    def identifier(self) -> str:
        return self.get("identifier") or f"urn:uuid:{uuid.uuid5(uuid.NAMESPACE_URL, 'kathai:' + self.title + '|' + self.author)}"

    @property
    def word_count(self) -> int:
        return sum(c.word_count for c in self.chapters)

    @property
    def slug(self) -> str:
        return re.sub(r"[^a-z0-9]+", "-", self.title.lower()).strip("-") or "book"


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40] or "chapter"


def load(root: str | Path) -> Book:
    root = Path(root)
    meta_file = root / "book.toml"
    if not meta_file.exists():
        raise FileNotFoundError(f"no book.toml in {root}: make one with `kathai new {root}`")
    meta = tomllib.loads(meta_file.read_text(encoding="utf-8"))
    book = Book(root, meta)
    files = sorted((root / "chapters").glob("*.md")) if (root / "chapters").is_dir() else []
    if not files and (root / "manuscript.md").exists():
        for i, part in enumerate(split_manuscript((root / "manuscript.md").read_text(encoding="utf-8")), 1):
            title, blocks = parse(part)
            book.chapters.append(Chapter(f"{i:02d}.md", title or f"Chapter {i}", blocks, part))
    for i, f in enumerate(files, 1):
        src = f.read_text(encoding="utf-8")
        title, blocks = parse(src)
        if not blocks and not title:
            continue
        book.chapters.append(Chapter(f.name, title or re.sub(r"^\d+[-_ ]*", "", f.stem).replace("-", " ").title() or f"Chapter {i}", blocks, src))
    for name in ("cover.jpg", "cover.jpeg", "cover.png"):
        if (root / name).exists():
            book.cover = root / name
            break
    return book


def split_manuscript(text: str) -> list[str]:
    """One long file, split before each '# ' heading."""
    parts = re.split(r"(?m)^(?=#\s)", text)
    return [p for p in parts if p.strip()]


def new(root: str | Path, title: str = "Untitled", author: str = "Anonymous", year: int = 2026) -> Path:
    root = Path(root)
    (root / "chapters").mkdir(parents=True, exist_ok=True)
    if not (root / "book.toml").exists():
        esc = lambda s: s.replace("\\", "\\\\").replace('"', '\\"')
        (root / "book.toml").write_text(TEMPLATE.format(title=esc(title), author=esc(author), year=year), encoding="utf-8")
    if not any((root / "chapters").glob("*.md")):
        (root / "chapters" / "01-chapter-one.md").write_text("# Chapter One\n\nThe first sentence goes here.\n", encoding="utf-8")
    return root
