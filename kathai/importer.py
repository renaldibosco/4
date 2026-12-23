"""Bring a manuscript in from Word (.docx), Markdown or plain text, split into chapters."""
from __future__ import annotations

import io
import re

from .project import slug, split_manuscript


def docx_to_markdown(data: bytes) -> str:
    """Heading 1 (or Title) starts a chapter, other headings become sub-headings, italic and bold are kept."""
    from docx import Document

    doc = Document(io.BytesIO(data))
    out = []
    for p in doc.paragraphs:
        style = (p.style.name if p.style is not None else "") or ""
        text = "".join(_run(r) for r in p.runs).strip()
        if not text:
            continue
        if style.startswith("Heading 1") or style == "Title":
            out.append(f"\n# {p.text.strip()}\n")
        elif style.startswith("Heading"):
            out.append(f"\n## {p.text.strip()}\n")
        elif re.fullmatch(r"[*#⁂\s-]{3,}", p.text.strip()):
            out.append("\n* * *\n")
        else:
            out.append(text + "\n")
    return "\n".join(out)


def _run(r) -> str:
    t = r.text
    if not t.strip():
        return t
    lead, core, trail = re.match(r"^(\s*)(.*?)(\s*)$", t, re.S).groups()
    if r.bold:
        core = f"**{core}**"
    if r.italic:
        core = f"*{core}*"
    return lead + core + trail


def to_chapters(name: str, data: bytes) -> list[tuple[str, str]]:
    """(file name, Markdown) for each chapter found in an uploaded file."""
    if name.lower().endswith(".docx"):
        text = docx_to_markdown(data)
    else:
        text = data.decode("utf-8-sig", errors="replace")
    parts = split_manuscript(text) if re.search(r"(?m)^#\s", text) else [text]
    out = []
    for i, part in enumerate(parts, 1):
        m = re.match(r"\s*#\s+(.+)", part)
        title = m.group(1).strip() if m else re.sub(r"\.\w+$", "", name)
        out.append((f"{i:02d}-{slug(title)}.md", part.strip() + "\n"))
    return out
