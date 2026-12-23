"""The studio as a web app: books, chapters, one-click builds and the continuity report.

Each book is a folder under STUDIO_DATA (book.toml, chapters/, build/), so everything stays
plain files you can back up, put in git, or open with `kathai build`. Set STUDIO_KEY to require
a key on every API call when the studio is reachable by others.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import tomllib
import uuid
from pathlib import Path

from fastapi import Depends, FastAPI, File, Header, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from . import continuity
from .cli import build_all
from .importer import to_chapters
from .project import load, new

STATIC = Path(__file__).parent / "static"
SAMPLE = Path(__file__).parent.parent / "examples" / "last-bus"
NAME = re.compile(r"^[\w][\w.-]{0,80}\.md$")
PID = re.compile(r"^[a-f0-9]{12}$")


class NewBook(BaseModel):
    title: str = "Untitled"
    author: str = "Anonymous"
    sample: bool = False


class Text(BaseModel):
    text: str


def create_app(data: str | Path | None = None) -> FastAPI:
    root = Path(data or os.environ.get("STUDIO_DATA", "studio-data"))
    root.mkdir(parents=True, exist_ok=True)
    key = os.environ.get("STUDIO_KEY")
    app = FastAPI(title="Kathai", version="1.0.0")

    def guard(x_studio_key: str | None = Header(default=None), k: str | None = Query(default=None, alias="key")):
        if key and key not in (x_studio_key, k):
            raise HTTPException(401, "this studio needs its key")

    def folder(pid: str) -> Path:
        if not PID.match(pid) or not (root / pid / "book.toml").exists():
            raise HTTPException(404, "no such book")
        return root / pid

    def chapter_path(pid: str, name: str) -> Path:
        if not NAME.match(name):
            raise HTTPException(422, "chapter names are like 03-the-river.md")
        return folder(pid) / "chapters" / name

    def summary(pid: str) -> dict:
        try:
            b = load(root / pid)
        except Exception as e:  # a broken book.toml still lists, so it can be fixed
            return {"id": pid, "title": pid, "author": "", "words": 0, "chapters": 0, "error": str(e)}
        return {"id": pid, "title": b.title, "author": b.author, "words": b.word_count, "chapters": len(b.chapters),
                "updated": max((p.stat().st_mtime for p in (root / pid).rglob("*") if p.is_file()), default=0)}

    @app.get("/")
    def page():
        return FileResponse(STATIC / "index.html")

    @app.get("/api/projects", dependencies=[Depends(guard)])
    def projects():
        rows = [summary(p.name) for p in root.iterdir() if p.is_dir() and PID.match(p.name)]
        return sorted(rows, key=lambda r: -r.get("updated", 0))

    @app.post("/api/projects", dependencies=[Depends(guard)])
    def create(body: NewBook):
        pid = uuid.uuid4().hex[:12]
        if body.sample and SAMPLE.exists():
            shutil.copytree(SAMPLE, root / pid, ignore=shutil.ignore_patterns("build"))
        else:
            new(root / pid, body.title.strip() or "Untitled", body.author.strip() or "Anonymous")
        return {"id": pid}

    @app.get("/api/projects/{pid}", dependencies=[Depends(guard)])
    def project(pid: str):
        f = folder(pid)
        out = {"id": pid, "toml": (f / "book.toml").read_text(encoding="utf-8"), "chapters": [], "builds": []}
        try:
            b = load(f)
            out["meta"] = {k: v for k, v in b.meta.items()}
            by_name = {c.name: c for c in b.chapters}
        except Exception as e:
            out["error"], by_name = str(e), {}
        for p in sorted((f / "chapters").glob("*.md")):
            c = by_name.get(p.name)
            out["chapters"].append({"name": p.name, "title": c.title if c else p.stem, "words": c.word_count if c else 0})
        if (f / "build").is_dir():
            out["builds"] = sorted(p.name for p in (f / "build").iterdir() if p.is_file())
        return out

    @app.delete("/api/projects/{pid}", dependencies=[Depends(guard)])
    def delete(pid: str):
        shutil.rmtree(folder(pid))
        return {"deleted": pid}

    @app.put("/api/projects/{pid}/toml", dependencies=[Depends(guard)])
    def save_toml(pid: str, body: Text):
        try:
            meta = tomllib.loads(body.text)
        except tomllib.TOMLDecodeError as e:
            raise HTTPException(422, f"book.toml: {e}") from e
        if not str(meta.get("title", "")).strip():
            raise HTTPException(422, "book.toml needs a title")
        (folder(pid) / "book.toml").write_text(body.text, encoding="utf-8")
        return {"saved": True}

    @app.get("/api/projects/{pid}/chapters/{name}", dependencies=[Depends(guard)])
    def read_chapter(pid: str, name: str):
        p = chapter_path(pid, name)
        if not p.exists():
            raise HTTPException(404, "no such chapter")
        return {"name": name, "text": p.read_text(encoding="utf-8")}

    @app.put("/api/projects/{pid}/chapters/{name}", dependencies=[Depends(guard)])
    def write_chapter(pid: str, name: str, body: Text):
        p = chapter_path(pid, name)
        p.parent.mkdir(exist_ok=True)
        p.write_text(body.text, encoding="utf-8")
        return {"saved": name}

    @app.delete("/api/projects/{pid}/chapters/{name}", dependencies=[Depends(guard)])
    def delete_chapter(pid: str, name: str):
        p = chapter_path(pid, name)
        if not p.exists():
            raise HTTPException(404, "no such chapter")
        p.unlink()
        return {"deleted": name}

    @app.post("/api/projects/{pid}/import", dependencies=[Depends(guard)])
    async def import_file(pid: str, file: UploadFile = File(...)):
        data = await file.read()
        if len(data) > 20_000_000:
            raise HTTPException(413, "that file is over 20 MB")
        if not re.search(r"\.(md|markdown|txt|docx)$", file.filename or "", re.I):
            raise HTTPException(422, "send a .docx, .md or .txt file")
        f = folder(pid) / "chapters"
        f.mkdir(exist_ok=True)
        start = len(list(f.glob("*.md")))
        added = []
        for i, (name, text) in enumerate(to_chapters(file.filename, data), start + 1):
            name = f"{i:02d}-" + name.split("-", 1)[1]
            (f / name).write_text(text, encoding="utf-8")
            added.append(name)
        return {"added": added}

    @app.post("/api/projects/{pid}/build", dependencies=[Depends(guard)])
    def build(pid: str):
        try:
            r = build_all(folder(pid))
        except (ValueError, FileNotFoundError, tomllib.TOMLDecodeError) as e:
            raise HTTPException(422, str(e)) from e
        lay = r["layout"]
        return {"files": r["files"], "pages": lay.pages, "inside_margin": lay.inside, "checks": r["checks"],
                "words": r["book"].word_count, "slips": r["report"]["slips"]}

    @app.get("/api/projects/{pid}/files/{name}", dependencies=[Depends(guard)])
    def download(pid: str, name: str):
        p = folder(pid) / "build" / name
        if "/" in name or ".." in name or not p.is_file():
            raise HTTPException(404, "build the book first")
        media = {".epub": "application/epub+zip", ".pdf": "application/pdf", ".md": "text/markdown; charset=utf-8"}.get(p.suffix)
        return FileResponse(p, media_type=media, filename=name, content_disposition_type="inline" if p.suffix != ".epub" else "attachment")

    @app.get("/api/projects/{pid}/check", dependencies=[Depends(guard)])
    def check(pid: str, bible: str | None = None):
        b = load(folder(pid))
        earlier = continuity.bible(load(folder(bible))) if bible else None
        return continuity.report(b, earlier)

    @app.get("/api/projects/{pid}/bible", dependencies=[Depends(guard)])
    def get_bible(pid: str):
        return json.loads(json.dumps(continuity.bible(load(folder(pid))), ensure_ascii=False))

    return app
