"""Test helpers: a fake image generator and photo library, so tests never call a model."""

import hashlib
import io
from pathlib import Path

from PIL import Image

from synthdata.photos import build_library


def fake_image(prompt: str) -> bytes:
    pixels = hashlib.sha256(prompt.encode()).digest() * 6  # 192 bytes = 8 x 8 RGB
    image = Image.frombytes("RGB", (8, 8), pixels).resize((64, 48))
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


def build_fake_library(root: Path) -> Path:
    build_library(root, fake_image)
    return root
