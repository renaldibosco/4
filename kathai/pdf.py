"""The print interior: a PDF at the trim size, laid out the way a printed novel is.

Mirrored margins with an inside margin wide enough for KDP at the final page count, chapters
that open on a right-hand page, running heads (author on the left, title on the right), page
numbers from the first chapter, no widows or orphans, hyphenation, and a contents page with real
page numbers. The page count decides the gutter and the gutter can change the page count, so it
lays the book out again until the two agree.
"""
from __future__ import annotations

import io
from dataclasses import dataclass, field
from pathlib import Path

from reportlab.lib.colors import Color
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.fonts import addMapping
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import ActionFlowable, BaseDocTemplate, Flowable, Frame, PageBreak, PageTemplate, Paragraph, Spacer, Table, TableStyle

from .project import Book
from .text import inline, number_word

FONTS = Path(__file__).parent / "fonts"
GUTTER = [(150, 0.375), (300, 0.5), (500, 0.625), (700, 0.75), (828, 0.875)]  # KDP: page count → minimum inside margin (in)
MIN_PAGES, MAX_PAGES = 24, 828
INK = Color(0.11, 0.1, 0.09)


def kdp_inside_margin(pages: int) -> float:
    for limit, margin in GUTTER:
        if pages <= limit:
            return margin
    return GUTTER[-1][1]


_registered = False


def register_fonts() -> None:
    global _registered
    if _registered:
        return
    for name, file in [("Crimson", "Regular"), ("Crimson-Italic", "Italic"), ("Crimson-Bold", "Bold"),
                       ("Crimson-BoldItalic", "BoldItalic"), ("Crimson-SemiBold", "SemiBold")]:
        pdfmetrics.registerFont(TTFont(name, str(FONTS / f"CrimsonText-{file}.ttf")))
    addMapping("Crimson", 0, 0, "Crimson")
    addMapping("Crimson", 0, 1, "Crimson-Italic")
    addMapping("Crimson", 1, 0, "Crimson-Bold")
    addMapping("Crimson", 1, 1, "Crimson-BoldItalic")
    _registered = True


def _hyphenation() -> str | None:
    try:
        import pyphen  # noqa: F401
        return "en_GB"
    except ImportError:
        return None


@dataclass
class Layout:
    pages: int = 0
    chapter_pages: list[int] = field(default_factory=list)   # physical page where each chapter opens
    body_start: int = 0
    inside: float = 0.0
    margins: dict = field(default_factory=dict)

    def folio(self, physical: int) -> int:
        return physical - self.body_start + 1


class Hook(ActionFlowable):
    """Runs a function on the document at this point of the flow (on the page that is current then)."""

    def __init__(self, fn):
        super().__init__()
        self.fn = fn

    def apply(self, doc):
        self.fn(doc)


class Placed(Flowable):
    """Takes a whole page and sets its contents at a height: at=0 top, 0.5 middle, 1 bottom."""

    def __init__(self, items, at=0.4):
        super().__init__()
        self.items, self.at = items, at

    def wrap(self, aw, ah):
        self.aw, self.ah = aw, ah
        self.sizes = [f.wrap(aw, ah) for f in self.items]
        self.total = sum(h for _, h in self.sizes)
        return aw, ah

    def draw(self):
        y = self.ah - max(0, self.ah - self.total) * self.at
        for f, (w, h) in zip(self.items, self.sizes):
            y -= h
            f.drawOn(self.canv, 0, y)


class Spaced(Flowable):
    """A centred line of capitals with letter-spacing, which Paragraph cannot do."""

    def __init__(self, text, font="Crimson", size=9.5, space=2.2, after=0):
        super().__init__()
        self.text, self.font, self.size, self.space, self.after = text, font, size, space, after

    def wrap(self, aw, ah):
        self.aw = aw
        return aw, self.size * 1.4 + self.after

    def draw(self):
        width = pdfmetrics.stringWidth(self.text, self.font, self.size) + self.space * (len(self.text) - 1)
        t = self.canv.beginText((self.aw - width) / 2, self.after + self.size * 0.3)
        t.setFont(self.font, self.size)
        t.setCharSpace(self.space)
        t.setFillColor(INK)
        t.textOut(self.text)
        self.canv.drawText(t)


class Ornament(Flowable):
    """A small fleuron drawn as lines and a diamond, so it needs no special glyph."""

    def __init__(self, size=4.0, before=6, after=18):
        super().__init__()
        self.size, self.before, self.after = size, before, after

    def wrap(self, aw, ah):
        self.aw = aw
        return aw, self.before + self.size * 2 + self.after

    def draw(self):
        c, s, cx, cy = self.canv, self.size, self.aw / 2, self.after + self.size
        c.setStrokeColor(INK)
        c.setFillColor(INK)
        c.setLineWidth(0.5)
        c.line(cx - 10 * s, cy, cx - 2.2 * s, cy)
        c.line(cx + 2.2 * s, cy, cx + 10 * s, cy)
        p = c.beginPath()
        p.moveTo(cx, cy + s); p.lineTo(cx + s, cy); p.lineTo(cx, cy - s); p.lineTo(cx - s, cy); p.close()
        c.drawPath(p, fill=1, stroke=0)


def styles(fs: float) -> dict[str, ParagraphStyle]:
    lead = round(fs * 1.38, 2)
    hy = _hyphenation()
    body = ParagraphStyle("body", fontName="Crimson", fontSize=fs, leading=lead, alignment=TA_JUSTIFY, firstLineIndent=fs * 1.3,
                          allowWidows=0, allowOrphans=0, textColor=INK, hyphenationLang=hy, embeddedHyphenation=1, uriWasteReduce=0.3)
    return {
        "body": body,
        "first": ParagraphStyle("first", parent=body, firstLineIndent=0),
        "h2": ParagraphStyle("h2", parent=body, fontName="Crimson-Italic", alignment=TA_CENTER, firstLineIndent=0,
                             spaceBefore=lead, spaceAfter=lead * 0.5, keepWithNext=1),
        "quote": ParagraphStyle("quote", parent=body, fontName="Crimson-Italic", leftIndent=fs * 1.6, rightIndent=fs * 1.6,
                                firstLineIndent=0, spaceBefore=lead * 0.6, spaceAfter=lead * 0.6),
        "break": ParagraphStyle("break", parent=body, alignment=TA_CENTER, firstLineIndent=0, spaceBefore=lead * 0.5,
                                spaceAfter=lead * 0.5, keepWithNext=1),
        "chapter": ParagraphStyle("chapter", parent=body, fontName="Crimson", fontSize=fs * 1.85, leading=fs * 2.3,
                                  alignment=TA_CENTER, firstLineIndent=0, hyphenationLang=None),
        "title": ParagraphStyle("title", parent=body, fontName="Crimson-SemiBold", fontSize=fs * 2.5, leading=fs * 3.0,
                                alignment=TA_CENTER, firstLineIndent=0, hyphenationLang=None),
        "half": ParagraphStyle("half", parent=body, fontSize=fs * 1.5, leading=fs * 1.9, alignment=TA_CENTER, firstLineIndent=0,
                               hyphenationLang=None),
        "sub": ParagraphStyle("sub", parent=body, fontName="Crimson-Italic", fontSize=fs * 1.25, leading=fs * 1.6,
                              alignment=TA_CENTER, firstLineIndent=0, hyphenationLang=None),
        "small": ParagraphStyle("small", parent=body, fontSize=fs * 0.78, leading=fs * 1.08, alignment=TA_LEFT, firstLineIndent=0,
                                spaceAfter=fs * 0.55, hyphenationLang=None),
        "center": ParagraphStyle("center", parent=body, alignment=TA_CENTER, firstLineIndent=0, hyphenationLang=None),
        "toc": ParagraphStyle("toc", parent=body, alignment=TA_LEFT, firstLineIndent=0, hyphenationLang=None),
        "ded": ParagraphStyle("ded", parent=body, fontName="Crimson-Italic", alignment=TA_CENTER, firstLineIndent=0, hyphenationLang=None),
    }


def _story(book: Book, st: dict, prev: Layout | None, extra_blank: bool, layout: Layout) -> list:
    """Everything that goes into the PDF, in order."""
    def recto():  # the next content starts on a right-hand page
        def check(doc):
            if doc.page % 2 == 0:
                doc.blank_pages.add(doc.page)
                doc.handle_pageBreak()
        return [PageBreak(), Hook(check)]

    def mark_blank(doc):
        doc.blank_pages.add(doc.page)

    s: list = []
    # half title, then the back of it (a list of other books, or nothing)
    s.append(Placed([Paragraph(inline(book.title, "rl"), st["half"])], at=0.32))
    s.append(PageBreak())
    also = book.get("also_by") or []
    if also:
        s.append(Placed([Spaced(f"ALSO BY {book.author.upper()}", after=10)] + [Paragraph(inline(t, "rl"), st["center"]) for t in also], at=0.25))
    else:
        s += [Hook(mark_blank), Spacer(1, 1)]
    # title page
    s.append(PageBreak())
    items = [Paragraph(inline(book.title, "rl"), st["title"])]
    if book.get("subtitle"):
        items += [Spacer(1, 8), Paragraph(inline(book.get("subtitle"), "rl"), st["sub"])]
    items += [Spacer(1, 64), Spaced(book.author.upper(), size=st["body"].fontSize * 0.95, space=2.6)]
    if book.get("publisher"):
        items += [Spacer(1, 120), Spaced(book.get("publisher").upper(), size=st["body"].fontSize * 0.7, space=1.6)]
    s.append(Placed(items, at=0.28))
    # copyright page, set at the foot of the page
    s.append(PageBreak())
    year = book.get("year", 2026)
    lines = [f"Copyright © {year} {book.author}", book.get("rights", "All rights reserved.")]
    if book.meta.get("fiction_notice", True):
        lines.append("This is a work of fiction. Names, characters, places and incidents are the product of the author’s "
                     "imagination or are used fictitiously, and any resemblance to actual persons, living or dead, is coincidental.")
    if book.get("isbn"):
        lines.append(f"ISBN {book.get('isbn')}")
    if book.get("publisher"):
        lines.append(f"Published by {book.get('publisher')}")
    lines.append("Set in Crimson Text.")
    s.append(Placed([Paragraph(inline(t, "rl"), st["small"]) for t in lines], at=1.0))
    if book.get("dedication"):
        s += recto()
        s.append(Placed([Paragraph(inline(book.get("dedication"), "rl"), st["ded"])], at=0.3))
    # contents, with the page numbers of the last layout
    s += recto()
    s += [Spacer(1, 40), Spaced("CONTENTS", size=st["body"].fontSize, space=3.0, after=24)]
    rows = []
    for n, ch in enumerate(book.chapters, 1):
        folio = str(prev.folio(prev.chapter_pages[n - 1])) if prev and len(prev.chapter_pages) == len(book.chapters) else "00"
        rows.append([Paragraph(inline(ch.title, "rl"), st["toc"]), Paragraph(folio, ParagraphStyle("f", parent=st["toc"], alignment=2))])
    if rows:
        t = Table(rows, colWidths=["86%", "14%"])
        t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "BOTTOM"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                               ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 3), ("TOPPADDING", (0, 0), (-1, -1), 3)]))
        s.append(t)
    # the chapters
    numbered = book.meta.get("numbered_chapters", True)
    for n, ch in enumerate(book.chapters, 1):
        s += recto()

        def opened(doc, n=n, title=ch.title):
            if n == 1:
                doc.layout.body_start = doc.page
            doc.layout.chapter_pages.append(doc.page)
            doc.chapter_open.add(doc.page)
            key = f"ch{n}"
            doc.canv.bookmarkPage(key)
            doc.canv.addOutlineEntry(title, key, level=0)
        s.append(Hook(opened))
        s.append(Spacer(1, layout.margins["sink"]))
        if numbered:
            s.append(Spaced(f"CHAPTER {number_word(n).upper()}", size=st["body"].fontSize * 0.82, space=2.4, after=10))
        s.append(Paragraph(inline(ch.title, "rl"), st["chapter"]))
        s.append(Ornament(before=8, after=26))
        for b in ch.blocks:
            if b.kind == "p":
                s.append(Paragraph(inline(b.text, "rl"), st["first" if b.first else "body"]))
            elif b.kind == "h2":
                s.append(Paragraph(inline(b.text, "rl"), st["h2"]))
            elif b.kind == "break":
                s.append(Paragraph("*&nbsp;&nbsp;&nbsp;*&nbsp;&nbsp;&nbsp;*", st["break"]))
            elif b.kind == "quote":
                s.append(Paragraph(inline(b.text, "rl"), st["quote"]))
    if book.get("about_author"):
        s += recto()
        s += [Hook(lambda doc: doc.chapter_open.add(doc.page)), Spacer(1, 40), Spaced("ABOUT THE AUTHOR", size=st["body"].fontSize, space=2.6, after=20),
              Paragraph(inline(book.get("about_author"), "rl"), st["first"])]
    if extra_blank:  # KDP prints in leaves: make the page count even
        s += [PageBreak(), Hook(mark_blank), Spacer(1, 1)]
    return s


class BookDoc(BaseDocTemplate):
    def __init__(self, target, book: Book, layout: Layout, fs: float):
        w, h = book.trim
        self.book, self.layout, self.fs = book, layout, fs
        self.blank_pages: set[int] = set()
        self.chapter_open: set[int] = set()
        m = layout.margins
        W, H = w * inch, h * inch
        frame_h = H - m["top"] - m["bottom"]
        frame_w = W - m["inside"] - m["outside"]
        recto = PageTemplate("recto", [Frame(m["inside"], m["bottom"], frame_w, frame_h, 0, 0, 0, 0, id="r")], onPageEnd=self._furniture,
                             autoNextPageTemplate="verso")
        verso = PageTemplate("verso", [Frame(m["outside"], m["bottom"], frame_w, frame_h, 0, 0, 0, 0, id="v")], onPageEnd=self._furniture,
                             autoNextPageTemplate="recto")
        super().__init__(target, pagesize=(W, H), pageTemplates=[recto, verso], title=book.title, author=book.author,
                         subject=(book.get("subtitle") or ""), creator="Kathai", producer="Kathai", keywords=", ".join(book.get("keywords") or []),
                         leftMargin=0, rightMargin=0, topMargin=0, bottomMargin=0, invariant=1)

    def _furniture(self, canv, doc):
        """Running heads and page numbers, drawn when a page ends (so blank and opening pages can be told apart)."""
        page, lay = doc.page, self.layout
        if page in self.blank_pages or not lay.body_start or page < lay.body_start:
            return
        W, H = self.pagesize
        m = lay.margins
        fs = self.fs
        left = m["inside"] if page % 2 else m["outside"]
        width = W - m["inside"] - m["outside"]
        canv.saveState()
        canv.setFillColor(INK)
        folio = str(lay.folio(page))
        canv.setFont("Crimson", fs * 0.86)
        canv.drawCentredString(left + width / 2, m["bottom"] * 0.5, folio)
        if page not in self.chapter_open:
            text = self.book.author.upper() if page % 2 == 0 else self.book.title.upper()
            size, space = fs * 0.72, 1.8
            tw = pdfmetrics.stringWidth(text, "Crimson", size) + space * (len(text) - 1)
            t = canv.beginText(left + (width - tw) / 2, H - m["top"] * 0.62)
            t.setFont("Crimson", size)
            t.setCharSpace(space)
            t.textOut(text)
            canv.drawText(t)
        canv.restoreState()


def margins_for(book: Book, pages: int) -> dict:
    w, h = book.trim
    inside = max(kdp_inside_margin(pages), round(0.15 * w, 3))
    return {"inside": inside * inch, "outside": 0.12 * w * inch, "top": 0.094 * h * inch, "bottom": 0.1 * h * inch,
            "sink": 0.17 * h * inch, "inside_in": inside}


def build(book: Book, out: str | Path | None = None, font_size: float | None = None) -> tuple[bytes, Layout]:
    """Lay the book out (two or three times, until the page count, the gutter and the contents agree)."""
    if not book.chapters:
        raise ValueError("the book has no chapters yet")
    register_fonts()
    fs = float(font_size or book.meta.get("print", {}).get("font_size", 11.5))
    st = styles(fs)
    estimate = 8 + int(book.word_count / 260)
    prev, extra_blank, data, lay = None, False, b"", None
    for _ in range(4):
        lay = Layout()
        lay.margins = margins_for(book, prev.pages if prev else estimate)
        lay.inside = lay.margins["inside_in"]
        buf = io.BytesIO()
        doc = BookDoc(buf, book, lay, fs)
        doc.build(_story(book, st, prev, extra_blank, lay))
        lay.pages = doc.page
        data = buf.getvalue()
        stable = prev and prev.pages == lay.pages and prev.chapter_pages == lay.chapter_pages and prev.inside == lay.inside
        if lay.pages % 2 and not extra_blank:
            extra_blank, prev = True, lay
            continue
        if stable:
            break
        prev = lay
    if out:
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_bytes(data)
    return data, lay


def cover_guide(book: Book, pages: int, out: str | Path) -> dict:
    """A full-wrap cover template at KDP's size for this page count: bleed, trim and spine marked."""
    from reportlab.pdfgen import canvas
    from .kdp import cover_size
    register_fonts()
    size = cover_size(book, pages)
    W, H, b = size["width_in"] * inch, size["height_in"] * inch, 0.125 * inch
    tw, sp = book.trim[0] * inch, size["spine_in"] * inch
    c = canvas.Canvas(str(out), pagesize=(W, H))
    c.setTitle(f"{book.title} — cover guide")
    c.setFillColor(Color(0.97, 0.96, 0.93)); c.rect(0, 0, W, H, fill=1, stroke=0)
    c.setFillColor(Color(0.9, 0.87, 0.8)); c.rect(b + tw, 0, sp, H, fill=1, stroke=0)
    c.setStrokeColor(Color(0.8, 0.2, 0.15)); c.setDash(4, 3); c.setLineWidth(0.6)
    c.rect(b, b, W - 2 * b, H - 2 * b)          # the trim line
    c.setStrokeColor(Color(0.2, 0.3, 0.7)); c.setDash()
    c.line(b + tw, 0, b + tw, H); c.line(b + tw + sp, 0, b + tw + sp, H)
    c.setFillColor(INK)
    c.setFont("Crimson-SemiBold", 22); c.drawCentredString(b + tw + sp + tw / 2, H * 0.62, book.title)
    c.setFont("Crimson", 13); c.drawCentredString(b + tw + sp + tw / 2, H * 0.62 - 26, book.author)
    c.setFont("Crimson", 10)
    c.drawCentredString(b + tw / 2, H * 0.5, "BACK COVER")
    c.drawCentredString(b + tw / 2, H * 0.5 - 14, "blurb here; KDP adds the barcode at the lower right")
    notes = [f"Full wrap {size['width_in']:.3f} × {size['height_in']:.3f} in at {pages} pages on {size['paper']} paper.",
             f"Spine {size['spine_in']:.3f} in (blue lines). Red dashes: the trim. Everything past them is the 0.125 in bleed.",
             "Spine text only if the book has more than 79 pages." if pages <= 79 else "Keep spine text well inside the blue lines."]
    for i, n in enumerate(notes):
        c.drawString(b + 12, b + 12 + 13 * (len(notes) - 1 - i), n)
    c.showPage(); c.save()
    return size
