"""Tankbeleg (PDF) einlesen: Text aus der PDF holen und mit fuel.parse_receipt_text auswerten."""
from __future__ import annotations

import io
import logging
from typing import Any

from .fuel import RECEIPT_MAX_BYTES, RECEIPT_MAX_PAGES, parse_receipt_text, receipt_date_from_name

_LOGGER = logging.getLogger(__name__)


def _ocr(images: list[bytes]) -> str:
    """Belege, die nur ein Bild sind (z. B. Tankstar), brauchen eine Texterkennung. Sie ist optional."""
    try:
        from rapidocr_onnxruntime import RapidOCR  # noqa: PLC0415
    except ImportError:
        return ""
    try:
        engine = RapidOCR()
        lines: list[str] = []
        for image in images:
            found, _ = engine(image)
            lines += [item[1] for item in (found or [])]
        return "\n".join(lines)
    except Exception:  # noqa: BLE001
        _LOGGER.debug("Texterkennung für den Beleg fehlgeschlagen", exc_info=True)
        return ""


def read_receipt(data: bytes, filename: str = "") -> dict[str, Any]:
    """Gibt {"date", "liters", "price", "source"} zurück (nur was gefunden wurde) und "image_only", wenn kein Text da war."""
    from pypdf import PdfReader  # noqa: PLC0415

    if len(data) > RECEIPT_MAX_BYTES or not data.startswith(b"%PDF"):
        raise ValueError("not_a_pdf")
    reader = PdfReader(io.BytesIO(data), strict=False)
    pages = reader.pages[:RECEIPT_MAX_PAGES]
    text = "\n".join((page.extract_text() or "") for page in pages).strip()
    source = "text"
    image_only = False
    if len(text) < 20:  # kein Textteil: der Beleg ist ein Bild
        image_only = True
        images: list[bytes] = []
        for page in pages:
            images += [img.data for img in page.images][:4]
        text = _ocr(images)
        source = "ocr" if text else "none"
    result = parse_receipt_text(text) if text else {}
    if "date" not in result:
        by_name = receipt_date_from_name(filename)
        if by_name:
            result["date"] = by_name
            source = f"{source}+name"
    result["source"] = source
    result["image_only"] = image_only and not text
    return result
