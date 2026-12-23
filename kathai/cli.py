"""kathai new | build | check | bible | serve"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import continuity, epub, kdp, pdf
from .project import load, new


def build_all(root: Path, out: Path | None = None) -> dict:
    book = load(root)
    out = out or root / "build"
    out.mkdir(parents=True, exist_ok=True)
    epub.build(book, out / f"{book.slug}.epub")
    _, lay = pdf.build(book, out / f"{book.slug}-print.pdf")
    pdf.cover_guide(book, lay.pages, out / f"{book.slug}-cover-guide.pdf")
    (out / "kdp-sheet.md").write_text(kdp.sheet(book, lay.pages, lay.inside), encoding="utf-8")
    report = continuity.report(book)
    (out / "continuity.md").write_text(continuity.as_markdown(report), encoding="utf-8")
    return {"book": book, "layout": lay, "checks": kdp.checks(book, lay.pages), "report": report,
            "files": sorted(p.name for p in out.iterdir() if p.is_file())}


def main(argv=None):
    p = argparse.ArgumentParser(prog="kathai", description="a book studio: Markdown chapters in, EPUB, print PDF and KDP sheet out")
    sub = p.add_subparsers(dest="cmd", required=True)
    n = sub.add_parser("new", help="start a book"); n.add_argument("folder"); n.add_argument("--title", default="Untitled"); n.add_argument("--author", default="Anonymous")
    b = sub.add_parser("build", help="EPUB, print PDF, cover guide, KDP sheet and continuity report"); b.add_argument("folder"); b.add_argument("--out")
    c = sub.add_parser("check", help="the continuity report alone"); c.add_argument("folder"); c.add_argument("--bible", help="a series bible from the earlier book")
    c.add_argument("--json", action="store_true")
    bb = sub.add_parser("bible", help="save the names and timeline of a finished book, to check its sequel against"); bb.add_argument("folder"); bb.add_argument("out")
    s = sub.add_parser("serve", help="the web studio"); s.add_argument("--port", type=int, default=8070)
    a = p.parse_args(argv)
    if a.cmd == "new":
        root = new(a.folder, a.title, a.author)
        print(f"started {a.title!r} in {root}: edit book.toml and add chapters/*.md, then `kathai build {root}`")
    elif a.cmd == "build":
        r = build_all(Path(a.folder), Path(a.out) if a.out else None)
        lay = r["layout"]
        print(f"{r['book'].title}: {r['book'].word_count:,} words, {lay.pages} pages at {r['book'].trim[0]}×{r['book'].trim[1]} in, inside margin {lay.inside} in")
        for f in r["files"]:
            print("  ", f)
        for i in r["checks"]:
            print(f"  {'ERROR' if i['level'] == 'error' else 'note '} {i['field']}: {i['message']}")
        if r["report"]["slips"]:
            print("  possible slips: " + ", ".join(f"{s['name']} (→ {s['likely']}?)" for s in r["report"]["slips"]))
    elif a.cmd == "check":
        bible = json.loads(Path(a.bible).read_text(encoding="utf-8")) if a.bible else None
        r = continuity.report(load(a.folder), bible)
        sys.stdout.write(json.dumps(r, ensure_ascii=False, indent=1) if a.json else continuity.as_markdown(r))
    elif a.cmd == "bible":
        path = continuity.save_bible(load(a.folder), a.out)
        print(f"saved {path}: check the next book with `kathai check <folder> --bible {path}`")
    else:
        import uvicorn
        from .app import create_app
        uvicorn.run(create_app(), host="0.0.0.0", port=a.port)


if __name__ == "__main__":
    main()
