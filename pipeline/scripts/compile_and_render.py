#!/usr/bin/env python3
"""
Deterministic LaTeX compiler, log parser, and optional PNG page renderer for QA.
Auto-discovers pdflatex in PATH or standard Windows MiKTeX locations.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pymupdf as fitz


def find_pdflatex() -> str | None:
    """Locate pdflatex executable in PATH or standard MiKTeX Windows directories."""
    found = shutil.which("pdflatex")
    if found:
        return found

    candidates = [
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "MiKTeX" / "miktex" / "bin" / "x64" / "pdflatex.exe",
        Path("C:/Program Files/MiKTeX/miktex/bin/x64/pdflatex.exe"),
        Path("C:/Program Files (x86)/MiKTeX/miktex/bin/pdflatex.exe"),
    ]
    for c in candidates:
        if c.exists():
            return str(c)
    return None


def parse_latex_log(log_text: str) -> dict[str, Any]:
    """Extract errors, severe overfull hboxes (>= 3pt), and undefined references from a LaTeX .log."""
    errors: list[dict[str, Any]] = []
    overfull_hboxes: list[dict[str, Any]] = []
    undefined_refs: list[str] = []

    lines = log_text.splitlines()
    file_line_err_re = re.compile(r"^(.+?):(\d+):\s*(.+)$")
    bang_err_re = re.compile(r"^!\s*(.+)$")
    overfull_re = re.compile(r"Overfull \\hbox \(([0-9.]+)pt too wide\) in paragraph at lines (\d+--\d+|\d+)")
    undef_re = re.compile(r"LaTeX Warning: (Reference|Citation) `([^']+)' on page \d+ undefined")

    for i, line in enumerate(lines):
        m_fl = file_line_err_re.match(line)
        if m_fl and not line.startswith("Overfull") and not line.startswith("Underfull"):
            msg = m_fl.group(3).strip()
            if any(k in msg for k in ("Error", "Undefined", "Missing", "Emergency", "Misplaced", "Extra", "Runaway", "File `")):
                errors.append({"file": m_fl.group(1), "line": int(m_fl.group(2)), "message": msg})
                continue

        m_bang = bang_err_re.match(line)
        if m_bang:
            context = lines[i + 1].strip() if i + 1 < len(lines) else ""
            errors.append({"file": None, "line": None, "message": m_bang.group(1).strip(), "context": context})
            continue

        if "LaTeX Error:" in line or "Fatal error occurred" in line:
            prev_line = lines[i - 1].strip() if i > 0 else ""
            errors.append({"file": prev_line or None, "line": None, "message": line.strip()})
            continue

        m_ov = overfull_re.search(line)
        if m_ov:
            pt = float(m_ov.group(1))
            if pt >= 3.0:
                overfull_hboxes.append({"pt": pt, "lines": m_ov.group(2), "text": line.strip()})
            continue

        m_un = undef_re.search(line)
        if m_un:
            undefined_refs.append(f"{m_un.group(1)}: {m_un.group(2)}")

    # Deduplicate undefined_refs while preserving order
    seen_refs: set[str] = set()
    dedup_refs: list[str] = []
    for r in undefined_refs:
        if r not in seen_refs:
            seen_refs.add(r)
            dedup_refs.append(r)

    return {
        "errors": errors[:25],
        "overfull_hboxes": overfull_hboxes[:30],
        "undefined_refs": dedup_refs[:30],
    }


def render_pdf_pages(pdf_path: Path, out_dir: Path, dpi: int = 150) -> list[str]:
    """Render each page of a PDF to PNG using PyMuPDF."""
    out_dir.mkdir(parents=True, exist_ok=True)
    rendered: list[str] = []
    doc = fitz.open(pdf_path)
    try:
        for idx, page in enumerate(doc, start=1):
            pix = page.get_pixmap(dpi=dpi, alpha=False)
            out_png = out_dir / f"{pdf_path.stem}_p{idx}.png"
            pix.save(out_png)
            rendered.append(str(out_png))
    finally:
        doc.close()
    return rendered


def compile_tex(
    tex_path: Path,
    render_pages: bool = False,
    only_flagged: bool = False,
    dpi: int = 150,
    out_png_dir: Path | None = None,
) -> dict[str, Any]:
    """Compile a .tex file twice with pdflatex, parse logs, and optionally render PNGs."""
    pdflatex = find_pdflatex()
    if not pdflatex:
        return {"success": False, "error": "pdflatex executable not found on system."}

    tex_path = tex_path.resolve()
    if not tex_path.exists():
        return {"success": False, "error": f"TeX file not found: {tex_path}"}

    work_dir = tex_path.parent
    cmd = [
        pdflatex,
        "-interaction=nonstopmode",
        "-halt-on-error",
        "-file-line-error",
        tex_path.name,
    ]

    env = os.environ.copy()
    env["MIKTEX_AUTOINSTALL"] = "1"

    last_proc: subprocess.CompletedProcess[str] | None = None
    for _pass in range(2):
        last_proc = subprocess.run(
            cmd,
            cwd=work_dir,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=180,
        )
        if last_proc.returncode != 0:
            break

    log_path = tex_path.with_suffix(".log")
    log_text = log_path.read_text(encoding="utf-8", errors="replace") if log_path.exists() else (last_proc.stdout if last_proc else "")
    parsed = parse_latex_log(log_text)

    pdf_path = tex_path.with_suffix(".pdf")
    success = bool(last_proc and last_proc.returncode == 0 and pdf_path.exists())
    page_count = 0
    if pdf_path.exists():
        try:
            doc = fitz.open(pdf_path)
            page_count = len(doc)
            doc.close()
        except Exception:
            page_count = 0

    rendered_pngs: list[str] = []
    flagged = bool(not success or parsed["overfull_hboxes"] or parsed["undefined_refs"])
    if success and render_pages and (not only_flagged or flagged):
        target_png_dir = out_png_dir.resolve() if out_png_dir else (work_dir / "preview")
        rendered_pngs = render_pdf_pages(pdf_path, target_png_dir, dpi=dpi)

    return {
        "success": success,
        "returncode": last_proc.returncode if last_proc else -1,
        "tex_path": str(tex_path),
        "pdf_path": str(pdf_path) if pdf_path.exists() else None,
        "page_count": page_count,
        "errors": parsed["errors"],
        "overfull_hboxes": parsed["overfull_hboxes"],
        "undefined_refs": parsed["undefined_refs"],
        "rendered_pngs": rendered_pngs,
    }


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Compile LaTeX file and optionally render pages to PNG.")
    parser.add_argument("tex_path", type=Path, help="Path to .tex file")
    parser.add_argument("--render-pages", action="store_true", help="Render PDF pages to PNG")
    parser.add_argument("--only-flagged", action="store_true", help="Only render PNGs if warnings/overfulls exist")
    parser.add_argument("--dpi", type=int, default=150, help="PNG render DPI")
    parser.add_argument("--out-png-dir", type=Path, default=None, help="Directory for rendered PNGs")
    args = parser.parse_args()

    report = compile_tex(
        tex_path=args.tex_path,
        render_pages=args.render_pages,
        only_flagged=args.only_flagged,
        dpi=args.dpi,
        out_png_dir=args.out_png_dir,
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if report.get("success") else 1


if __name__ == "__main__":
    raise SystemExit(main())
