"""LaTeX compilation engine with incremental build cache and fast single-pass mode."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

from app.models import Project
from app.schemas import CompileIssue

BASE_DIR = (
    Path(sys.executable).resolve().parent
    if getattr(sys, "frozen", False)
    else Path(__file__).resolve().parent.parent
)
BUNDLE_DIR = (
    Path(sys._MEIPASS)
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS")
    else Path(__file__).resolve().parent.parent
)
LOCAL_BIN_DIR = BASE_DIR / "bin"
BUNDLED_BIN_DIR = BUNDLE_DIR / "bin"
BUNDLED_FONTS_DIR = BUNDLE_DIR / "assets" / "fonts"
BUILD_CACHE_DIR = BASE_DIR / "build_cache"

SUPPORTED_COMPILERS = ("tectonic", "pdflatex", "xelatex", "lualatex")
_FONTS_INITIALIZED = False


def _ensure_bundled_fonts_installed() -> None:
    """Register bundled Overleaf fonts (e.g. DejaVu Sans Mono) in Windows user fonts once."""
    global _FONTS_INITIALIZED
    if _FONTS_INITIALIZED or os.name != "nt" or not BUNDLED_FONTS_DIR.is_dir():
        _FONTS_INITIALIZED = True
        return
    _FONTS_INITIALIZED = True

    try:
        import ctypes
        import winreg

        local_app_data = os.environ.get("LOCALAPPDATA")
        if not local_app_data:
            return
        user_fonts_dir = Path(local_app_data) / "Microsoft" / "Windows" / "Fonts"
        user_fonts_dir.mkdir(parents=True, exist_ok=True)
        gdi32 = ctypes.windll.gdi32
        reg_path = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts"

        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, reg_path) as key:
            for font_file in BUNDLED_FONTS_DIR.glob("*.ttf"):
                dest = user_fonts_dir / font_file.name
                if not dest.is_file():
                    shutil.copy2(font_file, dest)
                    winreg.SetValueEx(key, f"{font_file.stem} (TrueType)", 0, winreg.REG_SZ, str(dest))
                    gdi32.AddFontResourceW(str(dest))
    except Exception:
        pass


@dataclass
class CompileResult:
    status: str  # "success" | "error"
    compiler: str
    duration_ms: int
    log: str
    issues: list[CompileIssue] = field(default_factory=list)
    pdf_bytes: bytes | None = None


def _windows_tex_bin_dirs() -> list[Path]:
    """Return common MiKTeX / TeX Live bin directories on Windows."""
    if os.name != "nt":
        return []
    candidates = [
        Path(r"D:\latex\miktex\bin\x64"),
        Path(r"C:\Program Files\MiKTeX\miktex\bin\x64"),
        Path.home() / "AppData" / "Local" / "Programs" / "MiKTeX" / "miktex" / "bin" / "x64",
        Path(r"C:\texlive\2025\bin\windows"),
        Path(r"C:\texlive\2024\bin\windows"),
    ]
    return [p for p in candidates if p.is_dir()]


def resolve_compiler_executable(compiler: str) -> str | None:
    """Find the executable path for a given compiler name."""
    if compiler not in SUPPORTED_COMPILERS:
        return None

    exe_names = [f"{compiler}.exe", compiler] if os.name == "nt" else [compiler]
    for bin_dir in (LOCAL_BIN_DIR, BUNDLED_BIN_DIR):
        for name in exe_names:
            candidate = bin_dir / name
            if candidate.is_file():
                return str(candidate)

    found = shutil.which(compiler)
    if found:
        return found

    for tex_dir in _windows_tex_bin_dirs():
        for name in exe_names:
            candidate = tex_dir / name
            if candidate.is_file():
                return str(candidate)

    return None


def get_available_compilers() -> list[dict]:
    """Return list of supported compilers and their availability status."""
    result = []
    for name in SUPPORTED_COMPILERS:
        exe = resolve_compiler_executable(name)
        result.append({"name": name, "available": exe is not None, "path": exe})
    return result


def normalize_rel_path(raw_path: str) -> str:
    """Normalize and validate a relative POSIX-style file path inside a project."""
    cleaned = raw_path.replace("\\", "/").strip().lstrip("/")
    if not cleaned:
        raise ValueError("File path cannot be empty.")

    parts = [p for p in cleaned.split("/") if p and p != "."]
    if not parts or any(p == ".." for p in parts):
        raise ValueError(f"Invalid relative path: {raw_path}")

    return "/".join(parts)


def parse_tex_issues(log_text: str) -> list[CompileIssue]:
    """Extract structured errors and warnings from LaTeX / Tectonic output."""
    issues: list[CompileIssue] = []
    seen: set[tuple[str, int | None, str]] = set()
    lines = log_text.splitlines()

    file_line_err_re = re.compile(r"^([^\s:]+\.tex):(\d+):\s*(.+)$")
    line_num_re = re.compile(r"^l\.(\d+)\s*(.*)$")
    tectonic_err_re = re.compile(r"^error:\s*(.+)$", re.IGNORECASE)
    warning_re = re.compile(r"^(?:LaTeX|Package\s+\S+|warning:)\s*(?:Warning:)?\s*(.+)$", re.IGNORECASE)

    i = 0
    while i < len(lines):
        line = lines[i].strip()

        m_fl = file_line_err_re.match(line)
        if m_fl:
            file_name, ln, msg = m_fl.group(1), int(m_fl.group(2)), m_fl.group(3)
            key = ("error", ln, msg)
            if key not in seen:
                seen.add(key)
                issues.append(CompileIssue(level="error", file=file_name, line=ln, message=msg))
            i += 1
            continue

        if line.startswith("! "):
            msg = line[2:].strip()
            ln = None
            for j in range(i + 1, min(i + 6, len(lines))):
                m_ln = line_num_re.match(lines[j].strip())
                if m_ln:
                    ln = int(m_ln.group(1))
                    break
            key = ("error", ln, msg)
            if key not in seen:
                seen.add(key)
                issues.append(CompileIssue(level="error", line=ln, message=msg))
            i += 1
            continue

        m_tec = tectonic_err_re.match(line)
        if m_tec:
            msg = m_tec.group(1).strip()
            key = ("error", None, msg)
            if key not in seen:
                seen.add(key)
                issues.append(CompileIssue(level="error", message=msg))
            i += 1
            continue

        m_warn = warning_re.match(line)
        if m_warn and "warning" in line.lower():
            msg = line
            ln_match = re.search(r"on input line (\d+)", msg)
            ln = int(ln_match.group(1)) if ln_match else None
            key = ("warning", ln, msg)
            if key not in seen:
                seen.add(key)
                issues.append(CompileIssue(level="warning", line=ln, message=msg))

        i += 1

    return issues


def _sync_project_to_cache(project: Project) -> Path:
    """Incrementally sync project files from DB into a persistent per-project build directory."""
    work_dir = (BUILD_CACHE_DIR / f"project_{project.id}").resolve()
    work_dir.mkdir(parents=True, exist_ok=True)

    expected_paths: set[Path] = set()
    for pf in project.files:
        rel = normalize_rel_path(pf.path)
        target = (work_dir / rel).resolve()
        if not str(target).startswith(str(work_dir)):
            raise ValueError(f"Unsafe file path: {pf.path}")
        expected_paths.add(target)
        target.parent.mkdir(parents=True, exist_ok=True)

        if pf.is_binary:
            data = pf.content_blob or b""
            # Skip rewriting unchanged binary assets (e.g. large images)
            if target.is_file() and target.stat().st_size == len(data):
                continue
            target.write_bytes(data)
        else:
            data = (pf.content_text or "").encode("utf-8")
            if target.is_file() and target.read_bytes() == data:
                continue
            target.write_bytes(data)

    # Remove stale source/asset files that were deleted from DB (keep TeX intermediates)
    intermediate_exts = {".aux", ".log", ".out", ".toc", ".lof", ".lot", ".bbl", ".blg", ".pdf", ".xdv", ".gz"}
    for existing in list(work_dir.rglob("*")):
        if existing.is_file() and existing not in expected_paths:
            if existing.suffix.lower() not in intermediate_exts:
                existing.unlink(missing_ok=True)

    return work_dir


def clear_project_cache(project_id: int) -> None:
    """Remove persistent build cache when a project is deleted."""
    cache_dir = BUILD_CACHE_DIR / f"project_{project_id}"
    if cache_dir.exists():
        shutil.rmtree(cache_dir, ignore_errors=True)


def _collect_search_dirs(work_dir: Path) -> list[Path]:
    """Collect project root and subdirectories (e.g. images/) for asset/include lookup."""
    dirs = [work_dir]
    for p in sorted(work_dir.rglob("*")):
        if p.is_dir() and not p.name.startswith("."):
            dirs.append(p)
            if len(dirs) >= 24:
                break
    return dirs


def _run_subprocess(
    cmd: list[str],
    cwd: Path,
    timeout_seconds: int,
    extra_texinputs: list[Path] | None = None,
) -> tuple[int, str]:
    kwargs: dict = {}
    if os.name == "nt" and hasattr(subprocess, "CREATE_NO_WINDOW"):
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    if extra_texinputs:
        env = os.environ.copy()
        sep = ";" if os.name == "nt" else ":"
        joined = sep.join(str(d) for d in extra_texinputs)
        existing = env.get("TEXINPUTS", "")
        env["TEXINPUTS"] = f".{sep}{joined}{sep}{existing}"
        kwargs["env"] = env
    proc = subprocess.run(
        cmd,
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout_seconds,
        **kwargs,
    )
    parts = [p for p in (proc.stdout, proc.stderr) if p]
    return proc.returncode, "\n".join(parts)


def compile_project(
    project: Project,
    timeout_seconds: int = 600,
    fast_mode: bool = True,
) -> CompileResult:
    """Incrementally sync project files and compile to PDF as fast as possible."""
    _ensure_bundled_fonts_installed()
    start = time.perf_counter()
    compiler = project.compiler or "tectonic"
    exe = resolve_compiler_executable(compiler)
    if not exe:
        for alt in SUPPORTED_COMPILERS:
            alt_exe = resolve_compiler_executable(alt)
            if alt_exe:
                compiler = alt
                exe = alt_exe
                break

    if not exe:
        elapsed = int((time.perf_counter() - start) * 1000)
        msg = (
            "Không tìm thấy trình biên dịch LaTeX (tectonic, pdflatex, xelatex, lualatex). "
            "Vui lòng cài đặt Tectonic hoặc MiKTeX/TeX Live."
        )
        return CompileResult(
            status="error",
            compiler=compiler,
            duration_ms=elapsed,
            log=msg,
            issues=[CompileIssue(level="error", message=msg)],
            pdf_bytes=None,
        )

    main_rel = normalize_rel_path(project.main_file or "main.tex")
    work_dir = _sync_project_to_cache(project)
    main_path = work_dir / main_rel

    if not main_path.is_file():
        elapsed = int((time.perf_counter() - start) * 1000)
        msg = f"Không tìm thấy file chính '{main_rel}' trong dự án."
        return CompileResult(
            status="error",
            compiler=compiler,
            duration_ms=elapsed,
            log=msg,
            issues=[CompileIssue(level="error", file=main_rel, message=msg)],
            pdf_bytes=None,
        )

    main_dir = main_path.parent
    main_name = main_path.name
    expected_pdf = main_path.with_suffix(".pdf")
    search_dirs = _collect_search_dirs(work_dir)

    logs: list[str] = []
    returncode = 0

    try:
        if compiler == "tectonic":
            # Offline-first (-C) avoids network latency; fast_mode uses single-pass (-r 0) when aux/toc already exist
            aux_path = main_path.with_suffix(".aux")
            toc_path = main_path.with_suffix(".toc")
            toc_before = toc_path.read_bytes() if toc_path.is_file() else b""
            needs_full_passes = (not fast_mode) or (not aux_path.is_file())

            search_flags: list[str] = []
            for sdir in search_dirs:
                search_flags.extend(["-Z", f"search-path={sdir}"])

            base_flags = ["--color", "never", "--keep-intermediates", "--keep-logs", "-p", *search_flags]
            run_flags = [*base_flags] if needs_full_passes else ["-r", "0", *base_flags]
            used_continue_on_errors = False

            cmd_cached = [exe, "-C", *run_flags, main_name]
            returncode, out = _run_subprocess(cmd_cached, main_dir, timeout_seconds)
            logs.append(out)

            # If a brand-new package, .clo/.sty file, or format isn't in the local cache yet, fall back to online fetch once
            out_lower = out.lower()
            if returncode != 0 and (
                "not found" in out_lower
                or "only-cached" in out_lower
                or "could not open" in out_lower
                or "failed to open" in out_lower
            ):
                logs.append("\n[PyOverleaf] Gói mới chưa có trong cache, đang tải tự động...\n")
                cmd_online = [exe, *run_flags, main_name]
                returncode, out2 = _run_subprocess(cmd_online, main_dir, timeout_seconds)
                logs.append(out2)
                out_lower = out2.lower()

            # Overleaf compatibility: retry with -Z continue-on-errors on recoverable option clashes
            if returncode != 0 and "option clash" in out_lower:
                used_continue_on_errors = True
                logs.append("\n[PyOverleaf] Phát hiện Option clash tương thích Overleaf, đang biên dịch tiếp với chế độ nonstop...\n")
                cmd_cont = [exe, "-Z", "continue-on-errors", *run_flags, main_name]
                returncode, out3 = _run_subprocess(cmd_cont, main_dir, timeout_seconds)
                logs.append(out3)

            # If Fast Mode (-r 0) ran and .toc changed (e.g. sections added/updated), do one quick follow-up pass so TOC & links are up to date
            if returncode == 0 and not needs_full_passes:
                toc_after = toc_path.read_bytes() if toc_path.is_file() else b""
                if toc_after and toc_after != toc_before:
                    extra_flags = ["-Z", "continue-on-errors", *base_flags] if used_continue_on_errors else [*base_flags]
                    cmd_sync = [exe, "-C", "-r", "0", *extra_flags, main_name]
                    returncode, out4 = _run_subprocess(cmd_sync, main_dir, timeout_seconds)
                    if out4:
                        logs.append(out4)
        else:
            cmd = [exe, "-interaction=nonstopmode", "-halt-on-error", "-file-line-error", main_name]
            runs = 1 if fast_mode else 2
            for _ in range(runs):
                returncode, out = _run_subprocess(cmd, main_dir, timeout_seconds, extra_texinputs=search_dirs)
                if out:
                    logs.append(out)
                if returncode != 0:
                    break
    except subprocess.TimeoutExpired:
        elapsed = int((time.perf_counter() - start) * 1000)
        msg = f"Quá thời gian biên dịch ({timeout_seconds}s)."
        return CompileResult(
            status="error",
            compiler=compiler,
            duration_ms=elapsed,
            log="\n".join(logs) + f"\n{msg}",
            issues=[CompileIssue(level="error", message=msg)],
            pdf_bytes=None,
        )

    tex_log_path = main_path.with_suffix(".log")
    full_log = "\n".join(logs).strip()
    if not full_log and tex_log_path.is_file():
        full_log = tex_log_path.read_text(encoding="utf-8", errors="replace")

    elapsed = int((time.perf_counter() - start) * 1000)
    issues = parse_tex_issues(full_log)

    if returncode == 0 and expected_pdf.is_file():
        pdf_bytes = expected_pdf.read_bytes()
        return CompileResult(
            status="success",
            compiler=compiler,
            duration_ms=elapsed,
            log=full_log or "Compilation succeeded.",
            issues=issues,
            pdf_bytes=pdf_bytes,
        )

    if not issues:
        issues.append(
            CompileIssue(
                level="error",
                message=f"Biên dịch thất bại (exit code {returncode}). Xem log chi tiết.",
            )
        )
    return CompileResult(
        status="error",
        compiler=compiler,
        duration_ms=elapsed,
        log=full_log or f"Compilation failed with exit code {returncode}.",
        issues=issues,
        pdf_bytes=None,
    )
