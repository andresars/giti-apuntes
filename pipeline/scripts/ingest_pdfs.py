#!/usr/bin/env python3
"""
Deterministic PDF ingestion, incremental hashing, Wuolah ad-page filtering,
and chunking for the GITI ETSII-UPM LaTeX notes pipeline.

Never performs OCR or text extraction as a substitute for Gemini visual reading.
Only inspects text minimally to detect obvious empty/promo Wuolah ad pages.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pymupdf as fitz

SOURCE_SPECS: dict[str, dict[str, Any]] = {
    "04_examenes_oficiales": {
        "category": "exam_official",
        "kind": "exam",
        "authority_tier": 1,
        "requires_math_audit": False,
    },
    "03_apuntes_clase": {
        "category": "class_notes",
        "kind": "theory",
        "authority_tier": 2,
        "requires_math_audit": False,
    },
    "02_apuntes_oficiales": {
        "category": "official_notes",
        "kind": "theory",
        "authority_tier": 3,
        "requires_math_audit": False,
    },
    "01_diapos": {
        "category": "slides",
        "kind": "theory",
        "authority_tier": 3,
        "requires_math_audit": False,
    },
    "05_wuolah": {
        "category": "wuolah",
        "kind": "exam_or_notes",
        "authority_tier": 4,
        "requires_math_audit": True,
    },
}

WUOLAH_BOILERPLATE_PATTERNS = [
    r"wuolah",
    r"descargado\s+por",
    r"reservados\s+todos\s+los\s+derechos",
    r"no\s+se\s+permite\s+la\s+explotaci[oó]n",
    r"wuolah\.com",
    r"apuntes\s+descargados",
    r"consigue\s+wuolah",
    r"publicidad",
]
_WUOLAH_RE = re.compile("|".join(WUOLAH_BOILERPLATE_PATTERNS), re.IGNORECASE)


def sha256_file(path: Path) -> str:
    """Compute SHA-256 hex digest of a file."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def slugify_doc_id(rel_path: Path) -> str:
    """Create a deterministic filesystem-safe document ID from relative path."""
    raw = rel_path.with_suffix("").as_posix()
    slug = re.sub(r"[^A-Za-z0-9_-]+", "_", raw).strip("_")
    return slug[:80] if slug else "doc"


def is_obvious_wuolah_ad_page(page: fitz.Page) -> bool:
    """
    Detect obvious standalone Wuolah promo/ad pages without touching real content.
    Criteria: page text contains Wuolah boilerplate AND removing boilerplate
    leaves < 40 non-whitespace characters AND page has <= 2 small/banner images
    or pure promo layout (conservative: if unsure, keep the page).
    """
    text = page.get_text("text") or ""
    if not _WUOLAH_RE.search(text):
        return False

    cleaned = _WUOLAH_RE.sub("", text)
    cleaned_non_ws = re.sub(r"\s+", "", cleaned)
    if len(cleaned_non_ws) >= 40:
        return False

    # Check if there are vector drawings/math glyphs that might be handwritten or scanned content
    # If there is a single huge full-page image, it could be a scanned exam with a Wuolah footer,
    # unless there is almost no content. Actually, promo pages often have 1 banner image or vector logo.
    # Conservative guard: if an image covers > 55% of page area, keep it (might be scanned notes/exam).
    page_area = abs(page.rect.width * page.rect.height) or 1.0
    for img_info in page.get_image_info(xrefs=False):
        bbox = img_info.get("bbox")
        if bbox:
            w = max(0.0, bbox[2] - bbox[0])
            h = max(0.0, bbox[3] - bbox[1])
            if (w * h) / page_area > 0.55:
                return False

    return True


def build_chunks(
    doc: fitz.Document,
    doc_id: str,
    src_path: Path,
    chunks_dir: Path,
    usable_pages: list[int],
    chunk_pages: int,
    had_stripped_ads: bool,
) -> list[dict[str, Any]]:
    """
    Split usable_pages (0-based indices) into PDF chunks when needed.
    If the PDF fits in one chunk and no ad pages were stripped, reference original PDF directly.
    """
    if not usable_pages:
        return []

    if len(usable_pages) <= chunk_pages and not had_stripped_ads:
        return [
            {
                "chunk_id": f"{doc_id}_full",
                "path": str(src_path),
                "page_start_1based": usable_pages[0] + 1,
                "page_end_1based": usable_pages[-1] + 1,
                "num_pages": len(usable_pages),
                "is_original_file": True,
                "source_pages_1based": [p + 1 for p in usable_pages],
            }
        ]

    chunks_dir.mkdir(parents=True, exist_ok=True)
    chunks: list[dict[str, Any]] = []
    for start_idx in range(0, len(usable_pages), chunk_pages):
        batch = usable_pages[start_idx : start_idx + chunk_pages]
        p_first = batch[0] + 1
        p_last = batch[-1] + 1
        chunk_name = f"{doc_id}_p{p_first:03d}-{p_last:03d}.pdf"
        out_pdf = chunks_dir / chunk_name

        out_doc = fitz.open()
        for pno in batch:
            out_doc.insert_pdf(doc, from_page=pno, to_page=pno)
        out_doc.save(out_pdf, garbage=3, deflate=True)
        out_doc.close()

        chunks.append(
            {
                "chunk_id": f"{doc_id}_p{p_first:03d}-{p_last:03d}",
                "path": str(out_pdf),
                "page_start_1based": p_first,
                "page_end_1based": p_last,
                "num_pages": len(batch),
                "is_original_file": False,
                "source_pages_1based": [p + 1 for p in batch],
            }
        )
    return chunks


def ingest_subject(subject_dir: Path, chunk_pages: int = 20) -> dict[str, Any]:
    """Scan subject input directories, hash PDFs, filter Wuolah ads, and write work/manifest.json."""
    input_dir = subject_dir / "input"
    work_dir = subject_dir / "work"
    chunks_dir = work_dir / "chunks"
    manifest_path = work_dir / "manifest.json"
    work_dir.mkdir(parents=True, exist_ok=True)

    previous_hashes: dict[str, str] = {}
    previous_docs: dict[str, dict[str, Any]] = {}
    if manifest_path.exists():
        try:
            prev_data = json.loads(manifest_path.read_text(encoding="utf-8"))
            for d in prev_data.get("documents", []):
                rel = d.get("relative_path")
                if rel:
                    previous_hashes[rel] = d.get("sha256", "")
                    previous_docs[rel] = d
        except (json.JSONDecodeError, OSError):
            pass

    documents: list[dict[str, Any]] = []
    seen_rel_paths: set[str] = set()
    theory_pages = 0
    exam_pages = 0
    total_pages = 0
    total_usable_pages = 0

    for folder_name, spec in SOURCE_SPECS.items():
        folder_path = input_dir / folder_name
        if not folder_path.exists():
            continue

        pdf_files = sorted(
            [p for p in folder_path.rglob("*") if p.is_file() and p.suffix.lower() == ".pdf"],
            key=lambda p: p.as_posix().lower(),
        )

        for pdf_path in pdf_files:
            rel_path = pdf_path.relative_to(subject_dir)
            rel_str = rel_path.as_posix()
            seen_rel_paths.add(rel_str)

            file_hash = sha256_file(pdf_path)
            if rel_str not in previous_hashes:
                sync_status = "new"
            elif previous_hashes[rel_str] != file_hash:
                sync_status = "modified"
            else:
                sync_status = "unchanged"

            doc_id = slugify_doc_id(pdf_path.relative_to(input_dir))
            doc = fitz.open(pdf_path)
            try:
                num_pages = len(doc)
                suspected_ad_pages: list[int] = []
                usable_pages: list[int] = []

                check_wuolah = spec["category"] == "wuolah"
                for idx in range(num_pages):
                    if check_wuolah and is_obvious_wuolah_ad_page(doc[idx]):
                        suspected_ad_pages.append(idx + 1)
                    else:
                        usable_pages.append(idx)

                # Reuse existing chunks when unchanged and all chunk files still exist
                reused_chunks = None
                if sync_status == "unchanged" and rel_str in previous_docs:
                    prev_chunks = previous_docs[rel_str].get("chunks", [])
                    if prev_chunks and all(Path(c["path"]).exists() for c in prev_chunks):
                        reused_chunks = prev_chunks

                if reused_chunks is not None:
                    chunks = reused_chunks
                else:
                    chunks = build_chunks(
                        doc=doc,
                        doc_id=doc_id,
                        src_path=pdf_path,
                        chunks_dir=chunks_dir,
                        usable_pages=usable_pages,
                        chunk_pages=chunk_pages,
                        had_stripped_ads=bool(suspected_ad_pages),
                    )
            finally:
                doc.close()

            total_pages += num_pages
            total_usable_pages += len(usable_pages)
            if spec["kind"] == "exam":
                exam_pages += len(usable_pages)
            elif spec["kind"] == "theory":
                theory_pages += len(usable_pages)
            else:
                # Wuolah could be exams or notes; inspect filename hint for summary counts
                lname = pdf_path.name.lower()
                if any(k in lname for k in ("exam", "parcial", "final", "convocatoria", "ejerc", "prob", "prueba", "prueb", "test", "cuestion", "moodle")):
                    exam_pages += len(usable_pages)
                else:
                    theory_pages += len(usable_pages)

            documents.append(
                {
                    "doc_id": doc_id,
                    "filename": pdf_path.name,
                    "relative_path": rel_str,
                    "absolute_path": str(pdf_path),
                    "source_folder": folder_name,
                    "category": spec["category"],
                    "kind_default": spec["kind"],
                    "authority_tier": spec["authority_tier"],
                    "requires_math_audit": spec["requires_math_audit"],
                    "sha256": file_hash,
                    "sync_status": sync_status,
                    "raw_pages": num_pages,
                    "usable_pages": len(usable_pages),
                    "suspected_ad_pages_1based": suspected_ad_pages,
                    "chunks": chunks,
                }
            )

    removed_files = sorted(set(previous_hashes.keys()) - seen_rel_paths)

    manifest = {
        "schema_version": "1.0",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "subject_dir": str(subject_dir),
        "chunk_pages": chunk_pages,
        "summary": {
            "total_documents": len(documents),
            "new_documents": sum(1 for d in documents if d["sync_status"] == "new"),
            "modified_documents": sum(1 for d in documents if d["sync_status"] == "modified"),
            "unchanged_documents": sum(1 for d in documents if d["sync_status"] == "unchanged"),
            "removed_documents": removed_files,
            "raw_pages": total_pages,
            "usable_pages": total_usable_pages,
            "estimated_theory_pages": theory_pages,
            "estimated_exam_pages": exam_pages,
            "total_chunks": sum(len(d["chunks"]) for d in documents),
        },
        "documents": documents,
    }

    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    return manifest


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Ingest and chunk subject PDFs deterministically.")
    parser.add_argument("subject_dir", type=Path, help="Path to asignaturas/<subject>")
    parser.add_argument("--chunk-pages", type=int, default=20, help="Max usable pages per PDF chunk")
    args = parser.parse_args()

    subject_dir = args.subject_dir.resolve()
    if not subject_dir.exists():
        print(json.dumps({"error": f"Subject directory does not exist: {subject_dir}"}), file=sys.stderr)
        return 1

    manifest = ingest_subject(subject_dir, chunk_pages=max(1, args.chunk_pages))
    print(json.dumps({"manifest_path": str(subject_dir / "work" / "manifest.json"), "summary": manifest["summary"]}, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
