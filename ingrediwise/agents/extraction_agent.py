"""Vision extraction: one vision-LLM call -> ExtractedLabel. Falls back to Tesseract in graph.py."""
from __future__ import annotations

import base64
import io

from PIL import Image, ImageOps

from ingrediwise import llm
from ingrediwise.agents import prompts
from ingrediwise.schemas import ExtractedLabel, LogEntry

MAX_SIDE = 1600


def _data_uri(image: bytes) -> str:
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(image))).convert("RGB")
    if max(img.size) > MAX_SIDE:
        img.thumbnail((MAX_SIDE, MAX_SIDE))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=90)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def extract_label(image: bytes, log: list[LogEntry], prov: str | None = None,
                  timeout: float | None = None) -> ExtractedLabel:
    from langchain_core.messages import HumanMessage, SystemMessage
    msg = HumanMessage(content=[
        {"type": "text", "text": "Extract the ingredient list from this product label."},
        {"type": "image_url", "image_url": {"url": _data_uri(image)}},
    ])
    label = llm.structured(llm.get_vision_llm(prov, timeout), ExtractedLabel, [SystemMessage(prompts.EXTRACTION), msg], log,
                           "extraction", kind="vision", prov=prov)
    label.ingredients = [i.strip() for i in label.ingredients if i and i.strip()]
    label.traces = [t.strip() for t in label.traces if t and t.strip()]
    if any("[unreadable]" in i for i in label.ingredients):
        label.confidence = min(label.confidence, 0.6)
    return label
