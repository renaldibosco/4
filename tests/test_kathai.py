import io
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader

from kathai import continuity, epub, kdp, pdf
from kathai.app import create_app
from kathai.importer import to_chapters
from kathai.project import load, new
from kathai.text import inline, parse, smart

SAMPLE = Path(__file__).parent.parent / "examples" / "last-bus"


def test_typography():
    assert smart('"Don\'t," she said -- "it\'s late..."') == "“Don’t,” she said — “it’s late…”"
    assert smart("in the '90s") == "in the ’90s"
    assert inline("a *quiet* and **loud** <thing> & more", "xhtml") == "a <em>quiet</em> and <strong>loud</strong> &lt;thing&gt; &amp; more"
    assert inline("snake_case_name stays", "rl") == "snake_case_name stays"


def test_parser_reads_a_chapter():
    title, blocks = parse("# The River\n\n> An epigraph.\n\nFirst para\nwraps here.\n\nSecond.\n\n* * *\n\nAfter the break.\n\n<!-- a note -->\n## Later\n\nText.")
    assert title == "The River"
    assert [b.kind for b in blocks] == ["quote", "p", "p", "break", "p", "h2", "p"]
    assert blocks[1].text == "First para wraps here." and blocks[1].first and not blocks[2].first and blocks[4].first
    assert "note" not in " ".join(b.text for b in blocks)


def test_epub_is_well_formed(tmp_path):
    book = load(SAMPLE)
    out = epub.build(book, tmp_path / "b.epub")
    z = zipfile.ZipFile(out)
    first = z.infolist()[0]
    assert first.filename == "mimetype" and first.compress_type == zipfile.ZIP_STORED and z.read("mimetype") == b"application/epub+zip"
    ns = {"o": "http://www.idpf.org/2007/opf"}
    opf = ET.fromstring(z.read("OEBPS/content.opf"))
    hrefs = {i.get("href"): i.get("id") for i in opf.find("o:manifest", ns)}
    for href in hrefs:
        assert f"OEBPS/{href}" in z.namelist()
        if href.endswith((".xhtml", ".ncx", ".opf")):
            ET.fromstring(z.read(f"OEBPS/{href}"))  # every document parses as XML
    ids = set(hrefs.values())
    spine = [i.get("idref") for i in opf.find("o:spine", ns)]
    assert set(spine) <= ids and len(spine) == 3 + len(book.chapters) + (1 if book.get("dedication") else 0)
    assert b'properties="nav"' in z.read("OEBPS/content.opf")
    ch1 = z.read("OEBPS/chapter-01.xhtml").decode()
    assert "Chapter One" in ch1 and "<em>thank you</em>" in ch1 and "“Tickets,”" in ch1


def test_print_pdf_follows_kdp_and_book_conventions(tmp_path):
    book = load(SAMPLE)
    data, lay = pdf.build(book, tmp_path / "b.pdf")
    r = PdfReader(io.BytesIO(data))
    assert len(r.pages) == lay.pages and lay.pages % 2 == 0
    w, h = (float(x) / 72 for x in r.pages[0].mediabox.upper_right)
    assert (round(w, 3), round(h, 3)) == (5.0, 8.0)
    assert all(p % 2 == 1 for p in lay.chapter_pages)  # chapters open on right-hand pages
    for n, page in enumerate(lay.chapter_pages):
        assert book.chapters[n].title in r.pages[page - 1].extract_text()
    toc = r.pages[lay.body_start - 3].extract_text() if "CONTENTS" in r.pages[lay.body_start - 3].extract_text() else \
        next(p.extract_text() for p in r.pages if "CONTENTS" in p.extract_text().replace(" ", ""))
    assert "The Ticket Book" in toc and str(lay.folio(lay.chapter_pages[1])) in toc
    fonts = {f for p in r.pages for f in (p.get("/Resources", {}).get("/Font", {}) or {}).values()}
    assert fonts  # fonts are embedded subsets, which KDP requires
    assert lay.inside >= pdf.kdp_inside_margin(lay.pages)


def test_gutter_grows_with_page_count():
    assert [pdf.kdp_inside_margin(n) for n in (24, 150, 151, 300, 301, 500, 700, 828)] == [0.375, 0.375, 0.5, 0.5, 0.625, 0.625, 0.75, 0.875]


def test_cover_and_spine_sizes():
    book = load(SAMPLE)
    assert kdp.spine_width(200, "white") == round(200 * 0.002252, 4)
    c = kdp.cover_size(book, 200)  # cream, 5 × 8
    assert c["spine_in"] == 0.5 and c["width_in"] == round(0.125 + 5 + 0.5 + 5 + 0.125, 4) and c["height_in"] == 8.25
    assert not kdp.cover_size(book, 79)["spine_text"] and kdp.cover_size(book, 80)["spine_text"]


def test_kdp_checks_catch_real_problems():
    book = load(SAMPLE)
    book.meta.update(series="Hill Stories Book 2", series_number=0, keywords=[f"k{i}" for i in range(9)] + ["free bestseller"],
                     isbn="12345", price={"ebook_inr": 49, "ebook_usd": 3.99})
    found = {(c["field"], c["level"]) for c in kdp.checks(book, 16)}
    for want in [("series", "error"), ("series_number", "error"), ("keywords", "error"), ("isbn", "error"),
                 ("price.ebook_inr", "warn"), ("pages", "error")]:
        assert want in found, want
    assert ("price.ebook_usd", "warn") not in found
    assert kdp.description_html("One *two*.\n\nThree **four**.") == "<p>One <i>two</i>.</p><p>Three <b>four</b>.</p>"


def test_continuity_finds_slips_names_and_time():
    book = load(SAMPLE)
    r = continuity.report(book)
    assert r["slips"][0]["name"] == "Mira" and r["slips"][0]["likely"] == "Meera"
    names = {n["name"] for n in r["names"]}
    assert {"Meera", "Pongal", "Yelagiri"} <= names and "Athanavur Nilavoor" not in names
    cues = [t["cue"] for t in r["timeline"]]
    assert "1987" in cues and "turned seventeen" in cues
    assert continuity._edit1("raghavan", "ragavan") and continuity._sound("Lakshmi") == continuity._sound("Laxmi")


def test_series_bible_checks_the_sequel(tmp_path):
    one = load(SAMPLE)
    two_dir = new(tmp_path / "two", "Book Two", "Kathai Sample")
    (two_dir / "chapters" / "01-chapter-one.md").write_text(
        "# Return\n\nThe bus was late again, and Meera knew it. Later that night Meeraa sold one more ticket to Arun. "
        "Arun said nothing. The road to Yelagiri was wet.\n", encoding="utf-8")
    r = continuity.report(load(two_dir), continuity.bible(one))
    assert any(s["name"] == "Meeraa" and s["likely"] == "Meera" and s["from_earlier_book"] for s in r["slips"])
    assert "Meera" in r["returning"] and "Arun" in r["new"]


def test_docx_import_splits_chapters():
    from docx import Document
    d = Document()
    d.add_heading("The First", level=1)
    p = d.add_paragraph("Plain and ")
    p.add_run("slanted").italic = True
    d.add_paragraph("***")
    d.add_heading("The Second", level=1)
    d.add_paragraph("More.")
    buf = io.BytesIO(); d.save(buf)
    chapters = to_chapters("draft.docx", buf.getvalue())
    assert [c[0] for c in chapters] == ["01-the-first.md", "02-the-second.md"]
    assert "Plain and *slanted*" in chapters[0][1] and "* * *" in chapters[0][1]


def test_studio_api_end_to_end(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_KEY", "s3cret")
    c = TestClient(create_app(tmp_path))
    assert c.get("/api/projects").status_code == 401
    H = {"x-studio-key": "s3cret"}
    pid = c.post("/api/projects", json={"sample": True}, headers=H).json()["id"]
    p = c.get(f"/api/projects/{pid}", headers=H).json()
    assert len(p["chapters"]) == 3 and p["meta"]["title"] == "The Last Bus to Yelagiri"
    assert c.put(f"/api/projects/{pid}/chapters/../../evil.md", json={"text": "x"}, headers=H).status_code in (404, 405, 422)
    assert c.put(f"/api/projects/{pid}/chapters/%2e%2e%2fevil.md", json={"text": "x"}, headers=H).status_code in (404, 422)
    assert not list(tmp_path.rglob("evil.md"))
    assert c.put(f"/api/projects/{pid}/toml", json={"text": "title = "}, headers=H).status_code == 422
    c.put(f"/api/projects/{pid}/chapters/04-coda.md", json={"text": "# Coda\n\nMeera slept."}, headers=H)
    b = c.post(f"/api/projects/{pid}/build", headers=H).json()
    assert b["pages"] % 2 == 0 and any(f.endswith(".epub") for f in b["files"]) and b["slips"][0]["name"] == "Mira"
    pdf_name = next(f for f in b["files"] if f.endswith("-print.pdf"))
    r = c.get(f"/api/projects/{pid}/files/{pdf_name}?key=s3cret")
    assert r.status_code == 200 and r.content[:4] == b"%PDF"
    assert c.get(f"/api/projects/{pid}/check", headers=H).json()["pace"][-1]["title"] == "Coda"
    up = c.post(f"/api/projects/{pid}/import", files={"file": ("more.md", b"# Five\n\nA.\n\n# Six\n\nB.\n", "text/markdown")}, headers=H).json()
    assert up["added"] == ["05-five.md", "06-six.md"]
    assert "<title>" in c.get("/").text
