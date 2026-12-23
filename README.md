# Kathai — a book studio for independent authors

**Kathai** (கதை, "story") turns a manuscript into everything you need to publish it yourself: a Kindle-ready **EPUB**, a print-ready **paperback PDF** laid out to KDP's rules, a **full-wrap cover template** at the exact size, a **KDP sheet** with every field checked, and a **continuity report** that catches the slips a tired author misses. For a series, it keeps a **series bible** so book two stays true to book one.

Write in Markdown or Word. Use it from the command line, or run the web studio and work in a browser.

![The sample book's print pages](docs/print-pages.png)

## What you get

| File | What it is |
|---|---|
| `<title>.epub` | EPUB 3 with an EPUB 2 table of contents as well. Upload it to KDP as the eBook. Title page, copyright page, dedication, contents, chapters, series metadata. |
| `<title>-print.pdf` | The paperback interior at your trim size: mirrored margins, chapters opening on right-hand pages, running heads (author on the left, title on the right), page numbers from the first chapter, a contents page with real page numbers, no widows or orphans, hyphenation, fonts embedded. Always an even number of pages. |
| `<title>-cover-guide.pdf` | A blank full-wrap cover at KDP's size for your page count and paper, with the trim, the 0.125 in bleed and the spine marked. Design your cover on top of it. |
| `kdp-sheet.md` | Every field in the order KDP asks: title, series, keywords, categories, the description as the HTML KDP's editor keeps, spine width, cover size, the margin used, and whether your eBook prices fall in the 70 % royalty band. Then a list of problems to fix before uploading. |
| `continuity.md` | Spelling slips in names, every character and place with where they first appear, every date, age, season and festival in story order, phrases you repeat, crutch words, and the pace of each chapter. |

## KDP's rules it follows

Taken from Kindle Direct Publishing Help (checked December 2026):

- **Inside margin by page count**: 24–150 pages 0.375 in, 151–300 0.5 in, 301–500 0.625 in, 501–700 0.75 in, 701–828 0.875 in; outside margins at least 0.25 in. The page count decides the margin and the margin changes the page count, so Kathai lays the book out again until they agree. It never goes below a comfortable 15 % of the trim width.
- **Spine**: pages × 0.002252 in on white paper, × 0.0025 in on cream. **Cover**: bleed + back + spine + front + bleed wide, bleed + trim + bleed high, with 0.125 in bleed. Spine text only on books over 79 pages.
- **Keywords**: up to seven. **Series**: the name alone, the number as a digit. **Description**: counted with its HTML tags.
- **eBook 70 % royalty band**: $2.99–$12.99 on Amazon.com (from 7 July 2026) and ₹99–₹599 on Amazon.in. Bands change, so check KDP's *eBook List Price Requirements* page before you publish.

The KDP sheet tells you what it checked and why. Kathai is not affiliated with Amazon.

## Quick start

```bash
pip install -e .
kathai build examples/last-bus          # the sample: a short story in three chapters
open examples/last-bus/build/           # EPUB, print PDF, cover guide, KDP sheet, continuity report
```

Your own book:

```bash
kathai new my-novel --title "Arromantic Affair" --author "Paul Renaldi"
# edit my-novel/book.toml, write my-novel/chapters/01-....md, 02-....md …
kathai build my-novel
```

The web studio:

```bash
kathai serve                    # http://localhost:8070
STUDIO_KEY=choose-one kathai serve   # ask for a key on every request, when others can reach it
```

![Publishing in the studio](docs/studio-publish.png)

## Writing

One chapter per file in `chapters/`, in the order of their names. Or one `manuscript.md`, split at each `# ` heading. Or import a Word file in the studio: each Heading 1 starts a chapter, and italic and bold come through.

```markdown
# The Ninth Hairpin

> The hill keeps its own time. The bus only borrows it.

Meera had worked the Yelagiri route for three years, and in three years the
last bus had never once left Jolarpettai on time.

"Tickets," she said -- and the teacher said *thank you* in English.

* * *

She did not sell him a ticket.

<!-- notes to yourself stay out of every book file -->
```

Straight quotes become curly ones, `--` an em dash, `...` an ellipsis. The first paragraph of a chapter or after a scene break is set without an indent, as in printed books.

## Book details: `book.toml`

```toml
title = "The Last Bus to Yelagiri"
subtitle = "A Short Story in Three Parts"
author = "Kathai Sample"
series = ""            # the name alone
series_number = 0      # a digit
description = """Two or three short paragraphs. *Italic* and **bold** are kept."""
keywords = ["tamil nadu short story", "hill station fiction"]   # up to seven
dedication = "For everyone who has waited at a bus stop after dark."
also_by = []           # titles for the page opposite the title page
about_author = ""      # a last page, if you want one

[print]
trim = "5x8"           # 5x8, 5.25x8, 5.5x8.5 or 6x9
paper = "cream"        # cream or white
font_size = 11.5

[price]
ebook_inr = 149
ebook_usd = 2.99
```

## Continuity, and writing a sequel

```bash
kathai check my-novel                               # the report alone
kathai bible my-novel book-one.json                 # when book one is finished
kathai check my-novel-2 --bible book-one.json       # book two, checked against book one
```

![The continuity report](docs/studio-continuity.png)

Spelling slips are names used once or twice that are one letter from a name used far more, or that sound the same: *Meera* and *Mira*, *Lakshmi* and *Laxmi*, *Saravanan* and *Sharavanan*. With a bible, a name that was established in book one and is spelt differently in book two is flagged even if it is new to book two, and the report lists who returns and who is new.

## Studio API

| | |
|---|---|
| `GET /api/projects`, `POST /api/projects` `{"title", "author"}` or `{"sample": true}` | books |
| `GET`/`DELETE /api/projects/{id}` | a book's details and chapters |
| `PUT /api/projects/{id}/toml` `{"text"}` | save book.toml (checked before it is saved) |
| `GET`/`PUT`/`DELETE /api/projects/{id}/chapters/{name}` | a chapter |
| `POST /api/projects/{id}/import` (a .docx, .md or .txt file) | add chapters from a manuscript |
| `POST /api/projects/{id}/build` | build everything; returns pages, files and checks |
| `GET /api/projects/{id}/files/{name}` | download a built file |
| `GET /api/projects/{id}/check?bible={earlier id}` | the continuity report, optionally against an earlier book |

Books are plain folders under `STUDIO_DATA` (default `studio-data/`), so you can back them up, keep them in git, or build them with the command line too.

## Tests

```bash
pip install -e ".[dev]" && pytest -q
```

11 tests: typography; the Markdown parser; an EPUB whose every document parses and whose manifest and spine agree; a print PDF at 5 × 8 in with chapters on odd pages, a contents page whose numbers match, embedded fonts and a KDP-safe gutter; the gutter table; spine and cover sizes; the KDP checks; spelling slips, names and time cues; a sequel checked against a series bible; Word import; and the studio API end to end, including its key and path checks.

## Layout

```
kathai/
  text.py         the Markdown subset, curly quotes, emphasis
  project.py      book.toml + chapters → a Book
  epub.py         EPUB 3
  pdf.py          the print interior and the cover guide (reportlab)
  kdp.py          sizes, checks and the KDP sheet
  continuity.py   names, slips, timeline, echoes, pace, series bible
  importer.py     Word and Markdown import
  app.py          the web studio (FastAPI);  static/index.html
  cli.py          kathai new | build | check | bible | serve
  fonts/          Crimson Text (SIL Open Font Licence)
examples/last-bus/   a short sample book
```

MIT licence for the code. Crimson Text is © The Crimson Text Project Authors, under the SIL Open Font Licence (`kathai/fonts/OFL.txt`). The sample story is original and may be reused freely. Made by Paul Renaldi.
