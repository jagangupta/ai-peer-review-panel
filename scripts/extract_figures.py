"""Rasterize a paper PDF to per-page PNGs (and embedded figures) for the vision-review leg.

The peer-review panel otherwise works from extracted *text* only, so figures are invisible to
reviewers ("VERIFY-IN-PDF"). This helper renders the PDF into images the orchestrator or a
multimodal Agent subagent can actually look at (see prompts/figure_review.md).

Backends, tried in order (degrades gracefully):
  1. PyMuPDF (``import fitz``)     — best: page render + embedded-image extraction, no external deps.
  2. pdf2image (``import pdf2image``) — needs Poppler on PATH.
  3. ``pdftoppm`` CLI (Poppler)    — page render only.

On success, writes ``page_001.png`` … and optional ``fig_p<page>_<n>.png`` into ``<output-dir>`` and
prints a JSON manifest to stdout:  ``{"backend": "...", "pages": [...], "figures": [...], "dpi": N}``.
If no backend is available it prints an actionable message to stderr and exits non-zero so the caller
can continue text-only rather than crash.

Cross-platform and UTF-8 clean by construction.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path


def _render_with_fitz(pdf: Path, out_dir: Path, dpi: int, max_pages: int,
                      extract_embedded: bool) -> dict | None:
    try:
        import fitz  # PyMuPDF
    except ImportError:
        return None

    zoom = dpi / 72.0
    matrix = fitz.Matrix(zoom, zoom)
    pages: list[str] = []
    figures: list[str] = []
    doc = fitz.open(pdf)
    try:
        n = min(len(doc), max_pages) if max_pages > 0 else len(doc)
        for i in range(n):
            page = doc[i]
            pix = page.get_pixmap(matrix=matrix)
            page_path = out_dir / f"page_{i + 1:03d}.png"
            pix.save(page_path)
            pages.append(page_path.name)

            if extract_embedded:
                for j, img in enumerate(page.get_images(full=True)):
                    xref = img[0]
                    try:
                        base = doc.extract_image(xref)
                    except Exception:
                        continue
                    ext = base.get("ext", "png")
                    # Skip tiny decorations (logos, rules) that aren't real figures.
                    if base.get("width", 0) < 64 or base.get("height", 0) < 64:
                        continue
                    fig_path = out_dir / f"fig_p{i + 1:03d}_{j + 1}.{ext}"
                    fig_path.write_bytes(base["image"])
                    figures.append(fig_path.name)
    finally:
        doc.close()
    return {"backend": "pymupdf", "pages": pages, "figures": figures, "dpi": dpi}


def _render_with_pdf2image(pdf: Path, out_dir: Path, dpi: int, max_pages: int) -> dict | None:
    try:
        from pdf2image import convert_from_path
    except ImportError:
        return None
    try:
        kwargs = {"dpi": dpi}
        if max_pages > 0:
            kwargs["last_page"] = max_pages
        images = convert_from_path(str(pdf), **kwargs)
    except Exception as e:  # Poppler missing / broken PDF
        print(f"[extract_figures] pdf2image failed: {e}", file=sys.stderr, flush=True)
        return None
    pages: list[str] = []
    for i, im in enumerate(images):
        page_path = out_dir / f"page_{i + 1:03d}.png"
        im.save(page_path, "PNG")
        pages.append(page_path.name)
    return {"backend": "pdf2image", "pages": pages, "figures": [], "dpi": dpi}


def _render_with_pdftoppm(pdf: Path, out_dir: Path, dpi: int, max_pages: int) -> dict | None:
    exe = shutil.which("pdftoppm")
    if not exe:
        return None
    prefix = out_dir / "page"
    cmd = [exe, "-png", "-r", str(dpi)]
    if max_pages > 0:
        cmd += ["-l", str(max_pages)]
    cmd += [str(pdf), str(prefix)]
    try:
        subprocess.run(cmd, check=True, capture_output=True, text=True, encoding="utf-8")
    except (subprocess.CalledProcessError, OSError) as e:
        print(f"[extract_figures] pdftoppm failed: {e}", file=sys.stderr, flush=True)
        return None
    # pdftoppm emits page-1.png, page-01.png, or page-001.png depending on count; normalize.
    pages: list[str] = []
    for idx, p in enumerate(sorted(out_dir.glob("page-*.png")), start=1):
        norm = out_dir / f"page_{idx:03d}.png"
        if p != norm:
            p.replace(norm)
        pages.append(norm.name)
    return {"backend": "pdftoppm", "pages": pages, "figures": [], "dpi": dpi}


def extract(pdf: Path, out_dir: Path, dpi: int, max_pages: int, extract_embedded: bool) -> dict | None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for backend in (
        lambda: _render_with_fitz(pdf, out_dir, dpi, max_pages, extract_embedded),
        lambda: _render_with_pdf2image(pdf, out_dir, dpi, max_pages),
        lambda: _render_with_pdftoppm(pdf, out_dir, dpi, max_pages),
    ):
        result = backend()
        if result and result["pages"]:
            return result
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description="Rasterize a paper PDF to PNGs for vision review.")
    ap.add_argument("--pdf", required=True, help="Path to the source PDF.")
    ap.add_argument("--output-dir", required=True, help="Directory for the PNGs (created if absent).")
    ap.add_argument("--dpi", type=int, default=150, help="Render resolution (default 150).")
    ap.add_argument("--max-pages", type=int, default=30,
                    help="Cap pages rendered (default 30; 0 = all). Keeps token/time bounded.")
    ap.add_argument("--no-embedded", dest="embedded", action="store_false", default=True,
                    help="Skip embedded-image extraction (PyMuPDF backend only).")
    args = ap.parse_args()

    pdf = Path(args.pdf)
    if not pdf.exists():
        print(f"[extract_figures] PDF not found: {pdf}", file=sys.stderr, flush=True)
        return 2

    result = extract(pdf, Path(args.output_dir), args.dpi, args.max_pages, args.embedded)
    if result is None:
        print(
            "[extract_figures] No PDF rasterizer available. Install one of:\n"
            "  pip install pymupdf        # preferred, no external deps\n"
            "  pip install pdf2image      # needs Poppler on PATH\n"
            "  (or install Poppler so 'pdftoppm' is on PATH)\n"
            "Continuing text-only is fine — the figure-review leg simply skips.",
            file=sys.stderr, flush=True,
        )
        return 1

    print(json.dumps(result, ensure_ascii=False))
    print(
        f"[extract_figures] {result['backend']}: {len(result['pages'])} page(s), "
        f"{len(result['figures'])} embedded figure(s) at {result['dpi']} dpi -> {args.output_dir}",
        file=sys.stderr, flush=True,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
