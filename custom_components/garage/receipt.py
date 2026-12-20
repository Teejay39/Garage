"""Tankbeleg (PDF oder Foto) einlesen.

Reihenfolge: Text aus der PDF, dann (falls vorhanden) die lokale Texterkennung, dann (falls vom Nutzer
eingeschaltet) eine KI-Integration von Home Assistant ("AI Task"). Es wird nichts gespeichert,
die Karte füllt nur das Formular vor.
"""
from __future__ import annotations

import io
import logging
import tempfile
from pathlib import Path
from typing import Any

import voluptuous as vol

from .fuel import (
    RECEIPT_MAX_BYTES,
    RECEIPT_MAX_IMAGES,
    RECEIPT_MAX_PAGES,
    parse_receipt_text,
    receipt_date_from_name,
    sanitize_receipt,
)

_LOGGER = logging.getLogger(__name__)

_IMAGE_TYPES = ((b"\xff\xd8\xff", "image/jpeg", "jpg"), (b"\x89PNG\r\n\x1a\n", "image/png", "png"))


def _image_type(data: bytes) -> tuple[str, str] | None:
    for magic, mime, ext in _IMAGE_TYPES:
        if data.startswith(magic):
            return mime, ext
    return None


def _ocr(images: list[bytes]) -> str:
    """Optionale lokale Texterkennung (Paket rapidocr-onnxruntime), falls installiert."""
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
    """Gibt {"date", "liters", "price", "source", "image_only", "images"} zurück.

    "images" sind die Bilder des Belegs als (Bytes, MIME-Typ), für den KI-Weg. Die Karte bekommt sie nicht.
    """
    if len(data) > RECEIPT_MAX_BYTES:
        raise ValueError("too_large")
    images: list[tuple[bytes, str]] = []
    text = ""
    photo = _image_type(data)
    if photo:
        images = [(data, photo[0])]
    elif data.startswith(b"%PDF"):
        from pypdf import PdfReader  # noqa: PLC0415

        reader = PdfReader(io.BytesIO(data), strict=False)
        pages = reader.pages[:RECEIPT_MAX_PAGES]
        text = "\n".join((page.extract_text() or "") for page in pages).strip()
        if len(text) < 20:  # kein Textteil: der Beleg ist ein Bild
            text = ""
            for page in pages:
                for image in page.images[:RECEIPT_MAX_IMAGES]:
                    kind = _image_type(image.data)
                    if kind:
                        images.append((image.data, kind[0]))
            images = images[:RECEIPT_MAX_IMAGES]
    else:
        raise ValueError("not_a_receipt")

    source = "text"
    if not text and images:
        text = _ocr([image for image, _ in images])
        source = "ocr" if text else "none"
    result = sanitize_receipt(parse_receipt_text(text)) if text else {}
    if "date" not in result:
        by_name = receipt_date_from_name(filename)
        if by_name:
            result["date"] = by_name
            source = f"{source}+name"
    complete = "liters" in result and "price" in result
    result.update({"source": source, "image_only": not text, "images": [] if complete else images})
    return result


# ---------------------------- KI (AI Task) ----------------------------
AI_INSTRUCTIONS = (
    "The attached picture(s) show one receipt from a fuel station (the pictures are parts of the same receipt). "
    "Read it and return: the date of the purchase (YYYY-MM-DD), the amount of fuel in liters, and the total price "
    "that was paid. Leave a value out if it is not on the receipt. Do not guess."
)


def ai_structure() -> vol.Schema:
    from homeassistant.helpers import selector  # noqa: PLC0415

    return vol.Schema(
        {
            vol.Optional("date", description="Date of the purchase, YYYY-MM-DD"): selector.TextSelector(),
            vol.Optional("liters", description="Liters of fuel"): selector.NumberSelector(
                selector.NumberSelectorConfig(min=0, max=1000, step="any", mode=selector.NumberSelectorMode.BOX)
            ),
            vol.Optional("price", description="Total price paid"): selector.NumberSelector(
                selector.NumberSelectorConfig(min=0, max=100000, step="any", mode=selector.NumberSelectorMode.BOX)
            ),
        }
    )


def _write_temp(images: list[tuple[bytes, str]]) -> list[tuple[Path, str]]:
    files = []
    for image, mime in images:
        suffix = ".png" if mime == "image/png" else ".jpg"
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix, prefix="garage_receipt_") as handle:
            handle.write(image)
        files.append((Path(handle.name), mime))
    return files


def _get_ai_entity(hass: Any, entity_id: str) -> Any:
    from homeassistant.components.ai_task.const import DATA_COMPONENT  # noqa: PLC0415

    return hass.data[DATA_COMPONENT].get_entity(entity_id)


async def ai_extract(hass: Any, entity_id: str, images: list[tuple[bytes, str]]) -> dict[str, Any]:
    """Bild(er) vom Beleg an die gewählte AI-Task-Entität geben. Gibt geprüfte Werte zurück oder {}.

    Home Assistant kann Anhänge nur aus Medienquellen lesen. Ein hochgeladener Beleg liegt in keiner,
    deshalb gehen die Bilder als Temp-Dateien direkt an die Entität und werden danach gelöscht.
    """
    from homeassistant.components import conversation  # noqa: PLC0415
    from homeassistant.components.ai_task.const import AITaskEntityFeature  # noqa: PLC0415
    from homeassistant.components.ai_task.task import GenDataTask  # noqa: PLC0415
    from homeassistant.helpers.chat_session import async_get_chat_session  # noqa: PLC0415

    try:
        entity = _get_ai_entity(hass, entity_id)
        if entity is None:
            return {}
        needed = AITaskEntityFeature.GENERATE_DATA | AITaskEntityFeature.SUPPORT_ATTACHMENTS
        if needed & entity.supported_features != needed:
            return {}
        files = await hass.async_add_executor_job(_write_temp, images)
    except Exception:  # noqa: BLE001
        _LOGGER.debug("KI für Belege nicht nutzbar", exc_info=True)
        return {}
    try:
        with async_get_chat_session(hass) as session:
            attachments = [
                conversation.Attachment(media_content_id=f"garage-receipt-{i}", mime_type=mime, path=path)
                for i, (path, mime) in enumerate(files)
            ]
            result = await entity.internal_async_generate_data(
                session,
                GenDataTask(name="Garage receipt", instructions=AI_INSTRUCTIONS, structure=ai_structure(), attachments=attachments),
            )
        data = result.data if isinstance(result.data, dict) else {}
        return sanitize_receipt(data)
    except Exception:  # noqa: BLE001
        _LOGGER.warning("Die KI konnte den Beleg nicht lesen", exc_info=True)
        return {}
    finally:
        await hass.async_add_executor_job(lambda: [path.unlink(missing_ok=True) for path, _ in files])
