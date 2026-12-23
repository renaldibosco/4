"""EPUB 3 (with an EPUB 2 table of contents too, for older readers). Kindle accepts it as it is."""
from __future__ import annotations

import datetime as dt
import html
import mimetypes
import zipfile
from pathlib import Path

from .project import Book
from .text import inline, number_word

CSS = """
body { margin: 0 5%; font-family: serif; line-height: 1.45; }
p { margin: 0; text-indent: 1.4em; text-align: justify; hyphens: auto; -webkit-hyphens: auto; }
p.first { text-indent: 0; }
p.first::first-line { font-variant: small-caps; letter-spacing: 0.04em; }
h1 { font-weight: normal; text-align: center; margin: 3em 0 0.3em; font-size: 1.5em; page-break-before: always; }
.label { text-align: center; text-indent: 0; font-variant: small-caps; letter-spacing: 0.25em; margin-top: 3em; font-size: 0.85em; }
.label + h1 { margin-top: 0.3em; }
h2 { font-weight: normal; font-style: italic; text-align: center; font-size: 1.1em; margin: 1.6em 0 0.8em; }
.break { text-align: center; text-indent: 0; margin: 0.9em 0; letter-spacing: 0.6em; }
blockquote { margin: 1em 2em; font-style: italic; }
blockquote p { text-indent: 0; }
.ornament { text-align: center; text-indent: 0; margin: 0.4em 0 2.2em; }
.center { text-align: center; text-indent: 0; }
.titlepage h1 { margin-top: 30%; font-size: 1.9em; page-break-before: avoid; }
.titlepage .sub { font-style: italic; margin-top: 0.4em; }
.titlepage .author { margin-top: 2.5em; font-variant: small-caps; letter-spacing: 0.12em; }
.copyright p { text-indent: 0; text-align: left; font-size: 0.85em; margin-bottom: 0.8em; }
.dedication { margin-top: 30%; font-style: italic; }
nav ol { list-style: none; padding: 0; }
nav li { margin: 0.4em 0; }
"""


def _x(s) -> str:
    return html.escape(str(s), quote=True)


def _page(lang: str, title: str, body: str, epub_type: str = "") -> str:
    t = f' epub:type="{epub_type}"' if epub_type else ""
    return (f'<?xml version="1.0" encoding="utf-8"?>\n<!DOCTYPE html>\n'
            f'<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" lang="{lang}" xml:lang="{lang}">\n'
            f'<head><meta charset="utf-8"/><title>{_x(title)}</title><link rel="stylesheet" type="text/css" href="style.css"/></head>\n'
            f'<body{t}>\n{body}\n</body>\n</html>\n')


def chapter_xhtml(book: Book, n: int) -> str:
    ch = book.chapters[n - 1]
    numbered = book.meta.get("numbered_chapters", True)
    out = [f'<section epub:type="chapter" role="doc-chapter" aria-labelledby="c{n}">']
    if numbered:
        out.append(f'<p class="label">Chapter {number_word(n)}</p>')
    out.append(f'<h1 id="c{n}">{inline(ch.title, "xhtml")}</h1>')
    out.append('<p class="ornament">❦</p>')
    for b in ch.blocks:
        if b.kind == "p":
            cls = ' class="first"' if b.first else ""
            out.append(f"<p{cls}>{inline(b.text, 'xhtml')}</p>")
        elif b.kind == "h2":
            out.append(f"<h2>{inline(b.text, 'xhtml')}</h2>")
        elif b.kind == "break":
            out.append('<p class="break" role="separator" aria-label="scene break">* * *</p>')
        elif b.kind == "quote":
            out.append(f"<blockquote><p>{inline(b.text, 'xhtml')}</p></blockquote>")
    out.append("</section>")
    return _page(book.get("language", "en"), ch.title, "\n".join(out), "bodymatter")


def build(book: Book, out: str | Path, now: dt.datetime | None = None) -> Path:
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    lang = book.get("language", "en")
    now = (now or dt.datetime.now(dt.timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ")
    files: dict[str, tuple[str, str, str]] = {}   # href → (content, media type, properties)

    def add(href, content, media="application/xhtml+xml", props=""):
        files[href] = (content, media, props)

    add("style.css", CSS, "text/css")
    sub = f'<p class="center sub">{inline(book.get("subtitle"), "xhtml")}</p>' if book.get("subtitle") else ""
    add("title.xhtml", _page(lang, book.title, f'<section class="titlepage" epub:type="titlepage"><h1>{inline(book.title, "xhtml")}</h1>{sub}'
                                              f'<p class="center author">{_x(book.author)}</p></section>', "frontmatter"))
    year = book.get("year", dt.date.today().year)
    rights = [f"Copyright © {year} {_x(book.author)}", _x(book.get("rights", "All rights reserved."))]
    if book.meta.get("fiction_notice", True):
        rights.append("This is a work of fiction. Names, characters, places and incidents are the product of the author’s "
                      "imagination or are used fictitiously, and any resemblance to actual persons, living or dead, is coincidental.")
    if book.get("publisher"):
        rights.append(f"Published by {_x(book.get('publisher'))}")
    add("copyright.xhtml", _page(lang, "Copyright", '<section class="copyright" epub:type="copyright-page">' +
                                 "".join(f"<p>{r}</p>" for r in rights) + "</section>", "frontmatter"))
    if book.get("dedication"):
        add("dedication.xhtml", _page(lang, "Dedication", f'<section epub:type="dedication"><p class="center dedication">'
                                      f'{inline(book.get("dedication"), "xhtml")}</p></section>', "frontmatter"))
    for n in range(1, len(book.chapters) + 1):
        add(f"chapter-{n:02d}.xhtml", chapter_xhtml(book, n))
    toc = "".join(f'<li><a href="chapter-{n:02d}.xhtml">{inline(c.title, "xhtml")}</a></li>' for n, c in enumerate(book.chapters, 1))
    add("nav.xhtml", _page(lang, "Contents",
                           f'<nav epub:type="toc" role="doc-toc" id="toc"><h1>Contents</h1><ol>{toc}</ol></nav>'
                           f'<nav epub:type="landmarks" hidden=""><ol><li><a epub:type="toc" href="nav.xhtml">Contents</a></li>'
                           f'<li><a epub:type="bodymatter" href="chapter-01.xhtml">Begin reading</a></li></ol></nav>'), props="nav")
    points = "".join(f'<navPoint id="np{n}" playOrder="{n}"><navLabel><text>{_x(c.title)}</text></navLabel>'
                     f'<content src="chapter-{n:02d}.xhtml"/></navPoint>' for n, c in enumerate(book.chapters, 1))
    add("toc.ncx", f'<?xml version="1.0" encoding="utf-8"?>\n<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">'
                   f'<head><meta name="dtb:uid" content="{_x(book.identifier)}"/></head><docTitle><text>{_x(book.title)}</text></docTitle>'
                   f'<navMap>{points}</navMap></ncx>', "application/x-dtbncx+xml")
    cover_meta = ""
    if book.cover:
        media = mimetypes.guess_type(book.cover.name)[0] or "image/jpeg"
        files["cover" + book.cover.suffix.lower()] = (book.cover.read_bytes(), media, "cover-image")
        add("cover.xhtml", _page(lang, "Cover", f'<section epub:type="cover"><img src="cover{book.cover.suffix.lower()}" '
                                                f'alt="{_x(book.title)}" style="max-width:100%;max-height:100%"/></section>'))
        cover_meta = '<meta name="cover" content="cover-image"/>'

    order = (["cover.xhtml"] if book.cover else []) + ["title.xhtml", "copyright.xhtml"] + \
            (["dedication.xhtml"] if "dedication.xhtml" in files else []) + ["nav.xhtml"] + \
            [f"chapter-{n:02d}.xhtml" for n in range(1, len(book.chapters) + 1)]
    ids = {href: ("cover-image" if props == "cover-image" else "item-" + href.replace(".", "-")) for href, (_, _, props) in files.items()}
    prop = lambda p: f' properties="{p}"' if p else ""
    manifest = "\n".join(f'<item id="{ids[h]}" href="{h}" media-type="{m}"{prop(p)}/>' for h, (_, m, p) in files.items())
    linear = lambda h: ' linear="no"' if h == "nav.xhtml" else ""
    spine = "\n".join(f'<itemref idref="{ids[h]}"{linear(h)}/>' for h in order)
    extra = []
    if book.get("subtitle"):
        extra.append(f'<meta refines="#title" property="title-type">main</meta>'
                     f'<dc:title id="subtitle">{_x(book.get("subtitle"))}</dc:title><meta refines="#subtitle" property="title-type">subtitle</meta>')
    if book.get("series"):
        extra.append(f'<meta property="belongs-to-collection" id="series">{_x(book.get("series"))}</meta>'
                     f'<meta refines="#series" property="collection-type">series</meta>'
                     + (f'<meta refines="#series" property="group-position">{int(book.get("series_number"))}</meta>' if book.get("series_number") else ""))
    if book.get("description"):
        extra.append(f"<dc:description>{_x(book.get('description').strip())}</dc:description>")
    if book.get("publisher"):
        extra.append(f"<dc:publisher>{_x(book.get('publisher'))}</dc:publisher>")
    for k in book.get("keywords", []) or []:
        extra.append(f"<dc:subject>{_x(k)}</dc:subject>")
    if book.get("isbn"):
        extra.append(f'<dc:source>urn:isbn:{_x(book.get("isbn"))}</dc:source>')
    opf = (f'<?xml version="1.0" encoding="utf-8"?>\n<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="bookid" xml:lang="{lang}">\n'
           f'<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">\n<dc:identifier id="bookid">{_x(book.identifier)}</dc:identifier>\n'
           f'<dc:title id="title">{_x(book.title)}</dc:title>\n<dc:creator id="author">{_x(book.author)}</dc:creator>\n'
           f'<meta refines="#author" property="role" scheme="marc:relators">aut</meta>\n<dc:language>{_x(lang)}</dc:language>\n'
           f'<dc:date>{_x(year)}</dc:date>\n<dc:rights>{_x(book.get("rights", "All rights reserved."))}</dc:rights>\n'
           f'<meta property="dcterms:modified">{now}</meta>\n{cover_meta}\n' + "\n".join(extra) +
           f'\n</metadata>\n<manifest>\n{manifest}\n</manifest>\n<spine toc="{ids["toc.ncx"]}">\n{spine}\n</spine>\n</package>\n')

    with zipfile.ZipFile(out, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        z.writestr("META-INF/container.xml", '<?xml version="1.0" encoding="utf-8"?>\n<container version="1.0" '
                   'xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="OEBPS/content.opf" '
                   'media-type="application/oebps-package+xml"/></rootfiles></container>\n', compress_type=zipfile.ZIP_DEFLATED)
        z.writestr("OEBPS/content.opf", opf, compress_type=zipfile.ZIP_DEFLATED)
        for href, (content, media, _) in files.items():
            z.writestr(f"OEBPS/{href}", content, compress_type=zipfile.ZIP_STORED if media.startswith("image/") else zipfile.ZIP_DEFLATED)
    return out
