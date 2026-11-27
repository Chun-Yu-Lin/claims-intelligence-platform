"""Scan simulation: rasterise, skew, blur, add noise, JPEG-compress, rewrap as image-only PDF."""

import io
import random
import time

import pypdfium2 as pdfium
from PIL import Image, ImageFilter

DPI = 150
_FIXED_DATE = time.strptime("2026-01-01", "%Y-%m-%d")  # Pillow stamps "now" otherwise


def _degrade(page: Image.Image, rng: random.Random) -> Image.Image:
    image = page.convert("L")
    image = image.rotate(rng.uniform(-2.5, 2.5), resample=Image.Resampling.BICUBIC, fillcolor=255)
    image = image.filter(ImageFilter.GaussianBlur(rng.uniform(0.4, 1.1)))
    noise = Image.frombytes("L", image.size, rng.randbytes(image.size[0] * image.size[1]))
    image = Image.blend(image, noise, rng.uniform(0.04, 0.09))
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=rng.randint(45, 70))
    buffer.seek(0)
    degraded = Image.open(buffer)
    degraded.load()
    return degraded.convert("L")


def scan_pdf(pdf: bytes, seed: str) -> bytes:
    rng = random.Random(seed)
    document = pdfium.PdfDocument(pdf)
    try:
        pages = [
            _degrade(document[i].render(scale=DPI / 72).to_pil(), rng) for i in range(len(document))
        ]
    finally:
        document.close()
    out = io.BytesIO()
    pages[0].save(
        out,
        "PDF",
        resolution=DPI,
        save_all=True,
        append_images=pages[1:],
        creationDate=_FIXED_DATE,
        modDate=_FIXED_DATE,
    )
    return out.getvalue()
