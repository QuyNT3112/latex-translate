"""Pydantic schemas for API requests and responses."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


CompilerType = Literal["tectonic", "pdflatex", "xelatex", "lualatex"]


class ProjectCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)
    template: Literal["article", "blank", "report"] = "article"
    compiler: CompilerType = "tectonic"


class ProjectUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    main_file: str | None = Field(default=None, min_length=1, max_length=255)
    compiler: CompilerType | None = None


class ProjectFileOut(BaseModel):
    id: int
    project_id: int
    path: str
    is_binary: bool
    mime_type: str
    size_bytes: int
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ProjectFileDetailOut(ProjectFileOut):
    content_text: str | None = None


class ProjectFileCreate(BaseModel):
    path: str = Field(..., min_length=1, max_length=500)
    content_text: str = ""


class ProjectFileUpdate(BaseModel):
    content_text: str | None = None
    new_path: str | None = Field(default=None, min_length=1, max_length=500)


class ProjectSummaryOut(BaseModel):
    id: int
    name: str
    description: str
    main_file: str
    compiler: str
    last_status: str | None
    has_pdf: bool
    created_at: datetime
    updated_at: datetime
    file_count: int = 0


class ProjectDetailOut(ProjectSummaryOut):
    last_log: str | None = None
    files: list[ProjectFileOut] = []


class CompileIssue(BaseModel):
    level: Literal["error", "warning"]
    line: int | None = None
    file: str | None = None
    message: str


class CompileRequest(BaseModel):
    fast_mode: bool = True


class CompileResponse(BaseModel):
    status: Literal["success", "error"]
    compiler: str
    duration_ms: int
    log: str
    issues: list[CompileIssue] = []
    pdf_url: str | None = None
