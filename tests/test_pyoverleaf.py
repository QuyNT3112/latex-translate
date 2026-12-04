"""End-to-end tests for PyOverleaf: DB persistence, image upload, and real PDF compilation."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.templates import generate_sample_png


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "test_pyoverleaf.db"
    monkeypatch.setenv("PYOVERLEAF_DB_URL", f"sqlite:///{db_file.as_posix()}")

    # Reload database & main modules so they pick up the isolated test DB
    import importlib
    import app.database as db_mod
    import app.models as models_mod
    import app.main as main_mod

    importlib.reload(db_mod)
    importlib.reload(models_mod)
    importlib.reload(main_mod)

    with TestClient(main_mod.app) as c:
        yield c


def test_seed_and_list_projects(client: TestClient):
    res = client.get("/api/projects")
    assert res.status_code == 200
    projects = res.json()
    assert len(projects) == 1
    assert projects[0]["name"] == "PyOverleaf Demo Project"


def test_upload_image_edit_latex_and_compile_pdf(client: TestClient):
    # 1. Create a blank project
    create_res = client.post(
        "/api/projects",
        json={"name": "Test Image PDF", "template": "blank", "compiler": "tectonic"},
    )
    assert create_res.status_code == 201
    proj = create_res.json()
    pid = proj["id"]
    main_file = next(f for f in proj["files"] if f["path"] == "main.tex")

    # 2. Upload a PNG image
    png_bytes = generate_sample_png(160, 100)
    up_res = client.post(
        f"/api/projects/{pid}/upload",
        files={"files": ("chart.png", png_bytes, "image/png")},
    )
    assert up_res.status_code == 201
    uploaded = up_res.json()
    assert uploaded[0]["path"] == "images/chart.png"
    assert uploaded[0]["is_binary"] is True

    # Verify raw image endpoint serves exact PNG bytes
    raw_res = client.get(f"/api/projects/{pid}/raw/images/chart.png")
    assert raw_res.status_code == 200
    assert raw_res.content == png_bytes

    # 3. Edit main.tex to include the uploaded image
    tex_source = r"""\documentclass{article}
\usepackage{graphicx}
\begin{document}
Hello Overleaf!
\includegraphics[width=0.5\textwidth]{images/chart.png}
\end{document}
"""
    upd_res = client.put(
        f"/api/projects/{pid}/files/{main_file['id']}",
        json={"content_text": tex_source},
    )
    assert upd_res.status_code == 200

    # 4. Compile to PDF
    comp_res = client.post(f"/api/projects/{pid}/compile")
    assert comp_res.status_code == 200
    comp_data = comp_res.json()
    assert comp_data["status"] == "success", f"Compile failed: {comp_data['log']}"
    assert comp_data["pdf_url"] is not None

    # 5. Fetch persisted PDF from DB
    pdf_res = client.get(f"/api/projects/{pid}/pdf")
    assert pdf_res.status_code == 200
    assert pdf_res.headers["content-type"] == "application/pdf"
    assert pdf_res.content.startswith(b"%PDF-")

    # 6. Verify edits & PDF persist when fetching project again
    get_res = client.get(f"/api/projects/{pid}")
    assert get_res.status_code == 200
    assert get_res.json()["has_pdf"] is True
    assert get_res.json()["last_status"] == "success"


def test_compile_error_reports_issues(client: TestClient):
    create_res = client.post(
        "/api/projects",
        json={"name": "Broken TeX", "template": "blank", "compiler": "tectonic"},
    )
    proj = create_res.json()
    pid = proj["id"]
    main_file = next(f for f in proj["files"] if f["path"] == "main.tex")

    client.put(
        f"/api/projects/{pid}/files/{main_file['id']}",
        json={"content_text": r"\documentclass{article}\begin{document}\undefinedcommand\end{document}"},
    )
    comp_res = client.post(f"/api/projects/{pid}/compile")
    assert comp_res.status_code == 200
    data = comp_res.json()
    assert data["status"] == "error"
    assert len(data["issues"]) >= 1


def test_import_zip_project_with_images_and_compile(client: TestClient):
    import io
    import zipfile

    png_bytes = generate_sample_png(120, 80)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        # Simulate Overleaf/macOS zip export with a wrapper folder and __MACOSX junk
        zf.writestr("__MACOSX/._main.tex", b"junk")
        zf.writestr(
            "overleaf_export/main.tex",
            r"""\documentclass{article}
\usepackage{graphicx}
\begin{document}
Imported ZIP Project!
\includegraphics[width=0.4\textwidth]{images/fig.png}
\end{document}
""",
        )
        zf.writestr("overleaf_export/images/fig.png", png_bytes)
    buf.seek(0)

    res = client.post(
        "/api/projects/import",
        files={"file": ("my_thesis.zip", buf.getvalue(), "application/zip")},
        data={"name": "Thesis Imported"},
    )
    assert res.status_code == 201
    proj = res.json()
    assert proj["name"] == "Thesis Imported"
    assert proj["main_file"] == "main.tex"
    paths = {f["path"] for f in proj["files"]}
    assert paths == {"main.tex", "images/fig.png"}

    # Verify imported project compiles directly to PDF with the embedded image
    comp_res = client.post(f"/api/projects/{proj['id']}/compile")
    assert comp_res.status_code == 200
    assert comp_res.json()["status"] == "success"

    pdf_res = client.get(f"/api/projects/{proj['id']}/pdf")
    assert pdf_res.status_code == 200
    assert pdf_res.content.startswith(b"%PDF-")
