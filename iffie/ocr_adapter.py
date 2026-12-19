"""Real OCR adapter for IMAGE_SCAN and SCANNED_IMAGE_PDF inputs.

Computes actual per-page mean word confidence from Tesseract image_to_data
without fabricating fallback scores when OCR libraries are absent.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

@dataclass(frozen=True)
class OcrPageResult:
    page_no: int
    text: str
    mean_confidence: float | None
    word_count: int

def _ocr_pil_image(image: object, page_no: int) -> OcrPageResult:
    try:
        import pytesseract
        from pytesseract import Output
    except ImportError as exc:
        raise RuntimeError(
            "OCR requires 'pytesseract' and the Tesseract OCR binary; no values were guessed."
        ) from exc

    data = pytesseract.image_to_data(image, output_type=Output.DICT)
    words: list[str] = []
    confs: list[float] = []
    for txt, raw_c in zip(data.get("text", []), data.get("conf", [])):
        token = str(txt).strip()
        if not token:
            continue
        words.append(token)
        try:
            c_val = float(raw_c)
            if c_val >= 0.0:
                confs.append(c_val)
        except (TypeError, ValueError):
            continue

    plain_text = pytesseract.image_to_string(image) or ""
    mean_c = round(sum(confs) / len(confs), 2) if confs else None
    return OcrPageResult(
        page_no=page_no,
        text=plain_text,
        mean_confidence=mean_c,
        word_count=len(words),
    )

def extract_ocr_pages(path: str | Path) -> list[OcrPageResult]:
    p = Path(path)
    ext = p.suffix.lower()

    if ext in (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp", ".bmp"):
        try:
            from PIL import Image
        except ImportError as exc:
            raise RuntimeError("Image OCR requires Pillow ('PIL'); no values were guessed.") from exc
        with Image.open(p) as img:
            return [_ocr_pil_image(img, page_no=1)]

    if ext == ".pdf":
        try:
            import fitz  # PyMuPDF
            from PIL import Image
            import io
        except ImportError as exc:
            raise RuntimeError(
                "Scanned PDF OCR requires PyMuPDF ('fitz') and Pillow ('PIL'); no values were guessed."
            ) from exc
        results: list[OcrPageResult] = []
        with fitz.open(str(p)) as doc:
            for idx, page in enumerate(doc, start=1):
                pix = page.get_pixmap(dpi=200)
                with Image.open(io.BytesIO(pix.tobytes("png"))) as img:
                    results.append(_ocr_pil_image(img, page_no=idx))
        return results

    raise ValueError(f"Unsupported OCR input extension: {ext}")