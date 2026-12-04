#!/usr/bin/env python3
"""
Deterministic HD figure cropping from source PDFs using PyMuPDF.
Supports normalized [0.0, 1.0] bounding boxes (top-left origin) in single or batch mode.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import pymupdf as fitz


def clamp01(val: float) -> float:
    return max(0.0, min(1.0, float(val)))


def crop_one(
    pdf_path: Path,
    page_1based: int,
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    output_png: Path,
    dpi: int = 250,
    pad: float = 0.01,
) -> dict[str, Any]:
    """Crop a normalized region from a PDF page and save as PNG."""
    if not pdf_path.exists():
        return {"ok": False, "output": str(output_png), "error": f"PDF not found: {pdf_path}"}

    nx0 = clamp01(min(x0, x1) - pad)
    ny0 = clamp01(min(y0, y1) - pad)
    nx1 = clamp01(max(x0, x1) + pad)
    ny1 = clamp01(max(y0, y1) + pad)

    if nx1 <= nx0 or ny1 <= ny0:
        return {"ok": False, "output": str(output_png), "error": "Invalid empty bounding box"}

    doc = fitz.open(pdf_path)
    try:
        if page_1based < 1 or page_1based > len(doc):
            return {
                "ok": False,
                "output": str(output_png),
                "error": f"Page {page_1based} out of range (1..{len(doc)})",
            }
        page = doc[page_1based - 1]
        r = page.rect
        clip = fitz.Rect(
            r.x0 + nx0 * r.width,
            r.y0 + ny0 * r.height,
            r.x0 + nx1 * r.width,
            r.y0 + ny1 * r.height,
        )
        pix = page.get_pixmap(clip=clip, dpi=dpi, alpha=False)
        output_png.parent.mkdir(parents=True, exist_ok=True)
        pix.save(output_png)
        return {
            "ok": True,
            "pdf": str(pdf_path),
            "page_1based": page_1based,
            "output": str(output_png),
            "width_px": pix.width,
            "height_px": pix.height,
            "dpi": dpi,
        }
    finally:
        doc.close()


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Crop HD figures from source PDFs.")
    parser.add_argument("--batch", type=Path, help="JSON file with list of crop specs")
    parser.add_argument("pdf_path", nargs="?", type=Path, help="Source PDF path")
    parser.add_argument("page_1based", nargs="?", type=int, help="1-based page number")
    parser.add_argument("x0", nargs="?", type=float)
    parser.add_argument("y0", nargs="?", type=float)
    parser.add_argument("x1", nargs="?", type=float)
    parser.add_argument("y1", nargs="?", type=float)
    parser.add_argument("output_png", nargs="?", type=Path)
    parser.add_argument("--dpi", type=int, default=250)
    parser.add_argument("--pad", type=float, default=0.01)
    args = parser.parse_args()

    results: list[dict[str, Any]] = []
    if args.batch:
        specs = json.loads(args.batch.read_text(encoding="utf-8"))
        items = specs if isinstance(specs, list) else specs.get("figures", [])
        for item in items:
            bbox = item.get("bbox", [])
            if len(bbox) == 4:
                x0, y0, x1, y1 = bbox
            else:
                x0, y0, x1, y1 = item["x0"], item["y0"], item["x1"], item["y1"]
            res = crop_one(
                pdf_path=Path(item["pdf_path"]),
                page_1based=int(item["page_1based"]),
                x0=float(x0),
                y0=float(y0),
                x1=float(x1),
                y1=float(y1),
                output_png=Path(item["output_png"]),
                dpi=int(item.get("dpi", args.dpi)),
                pad=float(item.get("pad", args.pad)),
            )
            results.append(res)
    else:
        required = [args.pdf_path, args.page_1based, args.x0, args.y0, args.x1, args.y1, args.output_png]
        if any(v is None for v in required):
            parser.error("Either --batch or all 7 positional arguments must be provided.")
        results.append(
            crop_one(
                pdf_path=args.pdf_path,
                page_1based=args.page_1based,
                x0=args.x0,
                y0=args.y0,
                x1=args.x1,
                y1=args.y1,
                output_png=args.output_png,
                dpi=args.dpi,
                pad=args.pad,
            )
        )

    ok_count = sum(1 for r in results if r.get("ok"))
    print(json.dumps({"total": len(results), "succeeded": ok_count, "results": results}, indent=2, ensure_ascii=False))
    return 0 if ok_count == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
