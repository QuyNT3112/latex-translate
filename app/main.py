"""FastAPI application for PyOverleaf — Overleaf-like LaTeX editor & PDF compiler."""

from __future__ import annotations

import io
import mimetypes
import sys
import unicodedata
import zipfile
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import quote

from fastapi import Body, Depends, FastAPI, File, Form, HTTPException, Response, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.compiler import clear_project_cache, compile_project, get_available_compilers, normalize_rel_path
from app.database import SessionLocal, get_db, init_db
from app.models import Project, ProjectFile, utcnow
from app.schemas import (
    CompileRequest,
    CompileResponse,
    ProjectCreate,
    ProjectDetailOut,
    ProjectFileCreate,
    ProjectFileDetailOut,
    ProjectFileOut,
    ProjectFileUpdate,
    ProjectSummaryOut,
    ProjectUpdate,
)
from app.templates import get_template_files

STATIC_DIR = (
    Path(sys._MEIPASS) / "app" / "static"
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS")
    else Path(__file__).resolve().parent / "static"
)

TEXT_EXTENSIONS = {
    ".tex",
    ".bib",
    ".cls",
    ".sty",
    ".bst",
    ".txt",
    ".md",
    ".csv",
    ".json",
    ".yaml",
    ".yml",
    ".tikz",
}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".eps", ".bmp"}
IGNORED_ZIP_EXTS = {".aux", ".log", ".out", ".toc", ".fls", ".fdb_latexmk", ".gz", ".xdv", ".bbl", ".blg"}


def _seed_demo_project() -> None:
    """Create a starter demo project if the database has no projects yet."""
    with SessionLocal() as db:
        existing = db.scalar(select(Project.id).limit(1))
        if existing is not None:
            return

        project = Project(
            name="PyOverleaf Demo Project",
            description="Dự án mẫu có sẵn mã LaTeX và hình ảnh nhúng.",
            main_file="main.tex",
            compiler="tectonic",
        )
        db.add(project)
        db.flush()

        for f in get_template_files("article"):
            is_bin = f["is_binary"]
            blob = f.get("content_blob")
            text = f.get("content_text")
            size = len(blob) if is_bin and blob is not None else len((text or "").encode("utf-8"))
            db.add(
                ProjectFile(
                    project_id=project.id,
                    path=f["path"],
                    is_binary=is_bin,
                    content_text=text,
                    content_blob=blob,
                    mime_type=f["mime_type"],
                    size_bytes=size,
                )
            )
        db.commit()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    _seed_demo_project()
    yield


app = FastAPI(title="PyOverleaf", version="1.0.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


def _to_project_summary(project: Project, file_count: int | None = None) -> ProjectSummaryOut:
    count = file_count if file_count is not None else len(project.files)
    return ProjectSummaryOut(
        id=project.id,
        name=project.name,
        description=project.description,
        main_file=project.main_file,
        compiler=project.compiler,
        last_status=project.last_status,
        has_pdf=project.last_pdf is not None,
        created_at=project.created_at,
        updated_at=project.updated_at,
        file_count=count,
    )


def _get_project_or_404(db: Session, project_id: int, with_files: bool = False) -> Project:
    stmt = select(Project).where(Project.id == project_id)
    if with_files:
        stmt = stmt.options(selectinload(Project.files))
    project = db.scalar(stmt)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return project


@app.get("/", include_in_schema=False)
def serve_index():
    return FileResponse(str(STATIC_DIR / "index.html"))


@app.get("/api/compilers")
def list_compilers():
    return {"compilers": get_available_compilers()}


@app.get("/api/projects", response_model=list[ProjectSummaryOut])
def list_projects(db: Session = Depends(get_db)):
    projects = db.scalars(
        select(Project).options(selectinload(Project.files)).order_by(Project.updated_at.desc())
    ).all()
    return [_to_project_summary(p) for p in projects]


@app.post("/api/projects", response_model=ProjectDetailOut, status_code=201)
def create_project(payload: ProjectCreate, db: Session = Depends(get_db)):
    project = Project(
        name=payload.name.strip(),
        description=payload.description.strip(),
        main_file="main.tex",
        compiler=payload.compiler,
    )
    db.add(project)
    db.flush()

    for f in get_template_files(payload.template):
        is_bin = f["is_binary"]
        blob = f.get("content_blob")
        text = f.get("content_text")
        size = len(blob) if is_bin and blob is not None else len((text or "").encode("utf-8"))
        db.add(
            ProjectFile(
                project_id=project.id,
                path=f["path"],
                is_binary=is_bin,
                content_text=text,
                content_blob=blob,
                mime_type=f["mime_type"],
                size_bytes=size,
            )
        )
    db.commit()
    project = _get_project_or_404(db, project.id, with_files=True)
    return ProjectDetailOut(
        **_to_project_summary(project).model_dump(),
        last_log=project.last_log,
        files=[ProjectFileOut.model_validate(f) for f in project.files],
    )


@app.post("/api/projects/import", response_model=ProjectDetailOut, status_code=201)
async def import_project_zip(
    file: UploadFile = File(...),
    name: str = Form(default=""),
    compiler: str = Form(default="tectonic"),
    db: Session = Depends(get_db),
):
    """Import a LaTeX project from a .zip archive (including images) into SQLite."""
    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Empty zip file")

    try:
        zf = zipfile.ZipFile(io.BytesIO(raw_bytes))
    except zipfile.BadZipFile as exc:
        raise HTTPException(status_code=400, detail="File không phải định dạng .zip hợp lệ") from exc

    raw_entries: list[tuple[str, bytes]] = []
    with zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            raw_name = info.filename.replace("\\", "/").strip("/")
            if not raw_name:
                continue
            parts = raw_name.split("/")
            if any(p in ("__MACOSX", ".git") or p in (".DS_Store", "Thumbs.db") for p in parts):
                continue
            ext = Path(raw_name).suffix.lower()
            if ext in IGNORED_ZIP_EXTS:
                continue
            try:
                norm = normalize_rel_path(raw_name)
            except ValueError:
                continue
            raw_entries.append((norm, zf.read(info.filename)))

    if not raw_entries:
        raise HTTPException(status_code=400, detail="File zip không chứa tệp dự án hợp lệ nào")

    # Strip common single top-level wrapper folder (common in Overleaf/GitHub zip exports)
    first_segments = {p.split("/", 1)[0] for p, _ in raw_entries if "/" in p}
    has_root_files = any("/" not in p for p, _ in raw_entries)
    if len(first_segments) == 1 and not has_root_files:
        prefix = next(iter(first_segments)) + "/"
        raw_entries = [(p[len(prefix):], data) for p, data in raw_entries]

    project_name = name.strip() or Path(file.filename or "Imported Project").stem or "Imported Project"
    valid_compiler = compiler if compiler in ("tectonic", "pdflatex", "xelatex", "lualatex") else "tectonic"

    # Auto-detect main .tex file
    tex_candidates: list[tuple[int, str, str]] = []
    parsed_files: list[dict] = []
    seen_paths: set[str] = set()

    for rel_path, data in raw_entries:
        if rel_path in seen_paths:
            continue
        seen_paths.add(rel_path)

        ext = Path(rel_path).suffix.lower()
        mime, _ = mimetypes.guess_type(rel_path)
        is_text = ext in TEXT_EXTENSIONS
        text_val: str | None = None
        is_bin = True

        if is_text:
            try:
                text_val = data.decode("utf-8")
                is_bin = False
            except UnicodeDecodeError:
                try:
                    text_val = data.decode("latin-1")
                    is_bin = False
                except UnicodeDecodeError:
                    is_bin = True

        parsed_files.append(
            {
                "path": rel_path,
                "is_binary": is_bin,
                "content_text": text_val,
                "content_blob": data if is_bin else None,
                "mime_type": mime or ("text/x-tex" if not is_bin else "application/octet-stream"),
                "size_bytes": len(data),
            }
        )

        if not is_bin and ext == ".tex" and text_val is not None:
            score = 0
            if rel_path == "main.tex":
                score += 100
            if "\\documentclass" in text_val:
                score += 50
            if "/" not in rel_path:
                score += 20
            tex_candidates.append((score, rel_path, text_val))

    tex_candidates.sort(key=lambda item: (-item[0], item[1]))
    main_file = tex_candidates[0][1] if tex_candidates else "main.tex"

    project = Project(
        name=project_name[:200],
        description=f"Imported from {Path(file.filename or 'archive.zip').name}",
        main_file=main_file,
        compiler=valid_compiler,
    )
    db.add(project)
    db.flush()

    for f in parsed_files:
        db.add(ProjectFile(project_id=project.id, **f))

    db.commit()
    project = _get_project_or_404(db, project.id, with_files=True)
    return ProjectDetailOut(
        **_to_project_summary(project).model_dump(),
        last_log=project.last_log,
        files=[ProjectFileOut.model_validate(f) for f in project.files],
    )


@app.get("/api/projects/{project_id}", response_model=ProjectDetailOut)
def get_project(project_id: int, db: Session = Depends(get_db)):
    project = _get_project_or_404(db, project_id, with_files=True)
    return ProjectDetailOut(
        **_to_project_summary(project).model_dump(),
        last_log=project.last_log,
        files=[ProjectFileOut.model_validate(f) for f in project.files],
    )


@app.post("/api/projects/import", response_model=ProjectDetailOut, status_code=201)
async def import_project_zip(
    file: UploadFile = File(...),
    name: str = Form(default=""),
    compiler: str = Form(default="tectonic"),
    db: Session = Depends(get_db),
):
    """Import a LaTeX project from a .zip archive (including images) into SQLite."""
    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Empty zip file")

    try:
        zf = zipfile.ZipFile(io.BytesIO(raw_bytes))
    except zipfile.BadZipFile as exc:
        raise HTTPException(status_code=400, detail="File không phải định dạng .zip hợp lệ") from exc

    raw_entries: list[tuple[str, bytes]] = []
    with zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            raw_name = info.filename.replace("\\", "/").strip("/")
            if not raw_name:
                continue
            parts = raw_name.split("/")
            if any(p in ("__MACOSX", ".git") or p in (".DS_Store", "Thumbs.db") for p in parts):
                continue
            ext = Path(raw_name).suffix.lower()
            if ext in IGNORED_ZIP_EXTS:
                continue
            try:
                norm = normalize_rel_path(raw_name)
            except ValueError:
                continue
            raw_entries.append((norm, zf.read(info.filename)))

    if not raw_entries:
        raise HTTPException(status_code=400, detail="File zip không chứa tệp dự án hợp lệ nào")

    # Strip common single top-level wrapper folder (common in Overleaf/GitHub zip exports)
    first_segments = {p.split("/", 1)[0] for p, _ in raw_entries if "/" in p}
    has_root_files = any("/" not in p for p, _ in raw_entries)
    if len(first_segments) == 1 and not has_root_files:
        prefix = next(iter(first_segments)) + "/"
        raw_entries = [(p[len(prefix):], data) for p, data in raw_entries]

    project_name = name.strip() or Path(file.filename or "Imported Project").stem or "Imported Project"
    valid_compiler = compiler if compiler in ("tectonic", "pdflatex", "xelatex", "lualatex") else "tectonic"

    # Auto-detect main .tex file
    tex_candidates: list[tuple[int, str, str]] = []
    parsed_files: list[dict] = []
    seen_paths: set[str] = set()

    for rel_path, data in raw_entries:
        if rel_path in seen_paths:
            continue
        seen_paths.add(rel_path)

        ext = Path(rel_path).suffix.lower()
        mime, _ = mimetypes.guess_type(rel_path)
        is_text = ext in TEXT_EXTENSIONS
        text_val: str | None = None
        is_bin = True

        if is_text:
            try:
                text_val = data.decode("utf-8")
                is_bin = False
            except UnicodeDecodeError:
                try:
                    text_val = data.decode("latin-1")
                    is_bin = False
                except UnicodeDecodeError:
                    is_bin = True

        parsed_files.append(
            {
                "path": rel_path,
                "is_binary": is_bin,
                "content_text": text_val,
                "content_blob": data if is_bin else None,
                "mime_type": mime or ("text/x-tex" if not is_bin else "application/octet-stream"),
                "size_bytes": len(data),
            }
        )

        if not is_bin and ext == ".tex" and text_val is not None:
            score = 0
            if rel_path == "main.tex":
                score += 100
            if "\\documentclass" in text_val:
                score += 50
            if "/" not in rel_path:
                score += 20
            tex_candidates.append((score, rel_path, text_val))

    tex_candidates.sort(key=lambda item: (-item[0], item[1]))
    main_file = tex_candidates[0][1] if tex_candidates else "main.tex"

    project = Project(
        name=project_name[:200],
        description=f"Imported from {Path(file.filename or 'archive.zip').name}",
        main_file=main_file,
        compiler=valid_compiler,
    )
    db.add(project)
    db.flush()

    for f in parsed_files:
        db.add(ProjectFile(project_id=project.id, **f))

    db.commit()
    project = _get_project_or_404(db, project.id, with_files=True)
    return ProjectDetailOut(
        **_to_project_summary(project).model_dump(),
        last_log=project.last_log,
        files=[ProjectFileOut.model_validate(f) for f in project.files],
    )


@app.patch("/api/projects/{project_id}", response_model=ProjectSummaryOut)
def update_project(project_id: int, payload: ProjectUpdate, db: Session = Depends(get_db)):
    project = _get_project_or_404(db, project_id, with_files=True)
    if payload.name is not None:
        project.name = payload.name.strip()
    if payload.description is not None:
        project.description = payload.description.strip()
    if payload.main_file is not None:
        project.main_file = normalize_rel_path(payload.main_file)
    if payload.compiler is not None:
        project.compiler = payload.compiler
    project.updated_at = utcnow()
    db.commit()
    db.refresh(project)
    return _to_project_summary(project)


@app.delete("/api/projects/{project_id}", status_code=204)
def delete_project(project_id: int, db: Session = Depends(get_db)):
    project = _get_project_or_404(db, project_id)
    db.delete(project)
    db.commit()
    clear_project_cache(project_id)
    return Response(status_code=204)


@app.get("/api/projects/{project_id}/files/{file_id}", response_model=ProjectFileDetailOut)
def get_project_file(project_id: int, file_id: int, db: Session = Depends(get_db)):
    pf = db.scalar(
        select(ProjectFile).where(ProjectFile.id == file_id, ProjectFile.project_id == project_id)
    )
    if pf is None:
        raise HTTPException(status_code=404, detail="File not found")
    return ProjectFileDetailOut.model_validate(pf)


@app.get("/api/projects/{project_id}/raw/{file_path:path}")
def get_raw_file(project_id: int, file_path: str, db: Session = Depends(get_db)):
    try:
        norm_path = normalize_rel_path(file_path)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    pf = db.scalar(
        select(ProjectFile).where(
            ProjectFile.project_id == project_id, ProjectFile.path == norm_path
        )
    )
    if pf is None:
        raise HTTPException(status_code=404, detail="File not found")

    if pf.is_binary:
        data = pf.content_blob or b""
    else:
        data = (pf.content_text or "").encode("utf-8")

    return Response(
        content=data,
        media_type=pf.mime_type or "application/octet-stream",
        headers={"Cache-Control": "no-store"},
    )


@app.post("/api/projects/{project_id}/files", response_model=ProjectFileDetailOut, status_code=201)
def create_project_file(project_id: int, payload: ProjectFileCreate, db: Session = Depends(get_db)):
    project = _get_project_or_404(db, project_id)
    try:
        norm_path = normalize_rel_path(payload.path)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    existing = db.scalar(
        select(ProjectFile).where(
            ProjectFile.project_id == project_id, ProjectFile.path == norm_path
        )
    )
    if existing is not None:
        raise HTTPException(status_code=409, detail=f"File '{norm_path}' already exists")

    mime, _ = mimetypes.guess_type(norm_path)
    pf = ProjectFile(
        project_id=project.id,
        path=norm_path,
        is_binary=False,
        content_text=payload.content_text,
        mime_type=mime or "text/x-tex",
        size_bytes=len(payload.content_text.encode("utf-8")),
    )
    project.updated_at = utcnow()
    db.add(pf)
    db.commit()
    db.refresh(pf)
    return ProjectFileDetailOut.model_validate(pf)


@app.put("/api/projects/{project_id}/files/{file_id}", response_model=ProjectFileDetailOut)
def update_project_file(
    project_id: int, file_id: int, payload: ProjectFileUpdate, db: Session = Depends(get_db)
):
    project = _get_project_or_404(db, project_id)
    pf = db.scalar(
        select(ProjectFile).where(ProjectFile.id == file_id, ProjectFile.project_id == project_id)
    )
    if pf is None:
        raise HTTPException(status_code=404, detail="File not found")

    if payload.new_path is not None:
        try:
            new_norm = normalize_rel_path(payload.new_path)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if new_norm != pf.path:
            conflict = db.scalar(
                select(ProjectFile).where(
                    ProjectFile.project_id == project_id, ProjectFile.path == new_norm
                )
            )
            if conflict is not None:
                raise HTTPException(status_code=409, detail=f"File '{new_norm}' already exists")
            if project.main_file == pf.path:
                project.main_file = new_norm
            pf.path = new_norm

    if payload.content_text is not None:
        if pf.is_binary:
            raise HTTPException(status_code=400, detail="Cannot edit binary file as text")
        pf.content_text = payload.content_text
        pf.size_bytes = len(payload.content_text.encode("utf-8"))

    pf.updated_at = utcnow()
    project.updated_at = utcnow()
    db.commit()
    db.refresh(pf)
    return ProjectFileDetailOut.model_validate(pf)


@app.delete("/api/projects/{project_id}/files/{file_id}", status_code=204)
def delete_project_file(project_id: int, file_id: int, db: Session = Depends(get_db)):
    project = _get_project_or_404(db, project_id)
    pf = db.scalar(
        select(ProjectFile).where(ProjectFile.id == file_id, ProjectFile.project_id == project_id)
    )
    if pf is None:
        raise HTTPException(status_code=404, detail="File not found")

    db.delete(pf)
    project.updated_at = utcnow()
    db.commit()
    return Response(status_code=204)


@app.post("/api/projects/{project_id}/upload", response_model=list[ProjectFileOut], status_code=201)
async def upload_project_files(
    project_id: int,
    files: list[UploadFile] = File(...),
    folder: str = Form(default=""),
    db: Session = Depends(get_db),
):
    """Upload images or text/LaTeX files into the project and store them in SQLite."""
    project = _get_project_or_404(db, project_id)
    clean_folder = folder.replace("\\", "/").strip().strip("/")
    saved: list[ProjectFile] = []

    for upload in files:
        filename = Path(upload.filename or "untitled").name
        ext = Path(filename).suffix.lower()

        target_folder = clean_folder
        if not target_folder and ext in IMAGE_EXTENSIONS:
            target_folder = "images"

        raw_rel = f"{target_folder}/{filename}" if target_folder else filename
        try:
            norm_path = normalize_rel_path(raw_rel)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        data = await upload.read()
        mime, _ = mimetypes.guess_type(filename)
        if not mime:
            mime = upload.content_type or "application/octet-stream"

        is_text = ext in TEXT_EXTENSIONS
        existing = db.scalar(
            select(ProjectFile).where(
                ProjectFile.project_id == project_id, ProjectFile.path == norm_path
            )
        )

        if is_text:
            try:
                text_val = data.decode("utf-8")
                is_bin = False
            except UnicodeDecodeError:
                text_val = None
                is_bin = True
        else:
            text_val = None
            is_bin = True

        if existing is not None:
            existing.is_binary = is_bin
            existing.content_text = text_val
            existing.content_blob = data if is_bin else None
            existing.mime_type = mime
            existing.size_bytes = len(data)
            existing.updated_at = utcnow()
            saved.append(existing)
        else:
            pf = ProjectFile(
                project_id=project.id,
                path=norm_path,
                is_binary=is_bin,
                content_text=text_val,
                content_blob=data if is_bin else None,
                mime_type=mime,
                size_bytes=len(data),
            )
            db.add(pf)
            db.flush()
            saved.append(pf)

    project.updated_at = utcnow()
    db.commit()
    for pf in saved:
        db.refresh(pf)
    return [ProjectFileOut.model_validate(pf) for pf in saved]


@app.post("/api/projects/{project_id}/compile", response_model=CompileResponse)
def compile_project_endpoint(
    project_id: int,
    payload: CompileRequest | None = Body(default=None),
    db: Session = Depends(get_db),
):
    project = _get_project_or_404(db, project_id, with_files=True)
    fast_mode = payload.fast_mode if payload is not None else True
    result = compile_project(project, fast_mode=fast_mode)

    project.last_status = result.status
    project.last_log = result.log
    if result.pdf_bytes is not None:
        project.last_pdf = result.pdf_bytes
    project.updated_at = utcnow()
    db.commit()

    pdf_url = f"/api/projects/{project.id}/pdf?t={int(utcnow().timestamp() * 1000)}" if project.last_pdf else None
    return CompileResponse(
        status=result.status,  # type: ignore[arg-type]
        compiler=result.compiler,
        duration_ms=result.duration_ms,
        log=result.log,
        issues=result.issues,
        pdf_url=pdf_url,
    )


def _ascii_safe_filename(name: str, fallback: str = "document") -> str:
    """Normalize a project name to an ASCII-safe filename for HTTP headers."""
    normalized = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    cleaned = "".join(c if (c.isascii() and (c.isalnum() or c in "-_ ")) else "_" for c in normalized).strip()
    return cleaned or fallback


@app.get("/api/projects/{project_id}/pdf")
def get_project_pdf(project_id: int, download: bool = False, db: Session = Depends(get_db)):
    project = _get_project_or_404(db, project_id)
    if not project.last_pdf:
        raise HTTPException(status_code=404, detail="No compiled PDF available yet")

    disposition = "attachment" if download else "inline"
    ascii_name = _ascii_safe_filename(project.name, "document")
    return Response(
        content=project.last_pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'{disposition}; filename="{ascii_name}.pdf"',
            "Cache-Control": "no-store",
        },
    )


@app.get("/api/projects/{project_id}/files/{file_id}/download")
def download_project_file(project_id: int, file_id: int, db: Session = Depends(get_db)):
    pf = db.scalar(
        select(ProjectFile).where(
            ProjectFile.id == file_id,
            ProjectFile.project_id == project_id,
        )
    )
    if not pf:
        raise HTTPException(status_code=404, detail="File not found")

    raw_name = Path(pf.path).name
    stem = _ascii_safe_filename(Path(raw_name).stem, "file")
    suffix = Path(raw_name).suffix
    safe_filename = f"{stem}{suffix}"
    content = (pf.content_blob or b"") if pf.is_binary else (pf.content_text or "").encode("utf-8")
    media_type = pf.mime_type or mimetypes.guess_type(raw_name)[0] or "application/octet-stream"
    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{safe_filename}"',
            "Cache-Control": "no-store",
        },
    )


@app.get("/api/projects/{project_id}/export")
def export_project_zip(project_id: int, db: Session = Depends(get_db)):
    project = _get_project_or_404(db, project_id, with_files=True)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for pf in project.files:
            if pf.is_binary:
                zf.writestr(pf.path, pf.content_blob or b"")
            else:
                zf.writestr(pf.path, (pf.content_text or "").encode("utf-8"))
        if project.last_pdf:
            pdf_name = Path(project.main_file).with_suffix(".pdf").name
            zf.writestr(pdf_name, project.last_pdf)
    buf.seek(0)
    ascii_name = _ascii_safe_filename(project.name, "project")
    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{ascii_name}.zip"'},
    )
