"""Photo library: generated once with an image model, committed, then sampled by truth labels."""

import argparse
import io
import json
from collections.abc import Callable
from importlib.resources import files
from pathlib import Path

from PIL import Image

from synthdata.vocab import DAMAGE_TYPES, PHOTO_VARIANTS, ROOMS, STANDING_WATER, library_id

ImageGenerator = Callable[[str], bytes]
DEFAULT_LIBRARY = Path(str(files("synthdata").joinpath("assets/photos")))
DEFAULT_IMAGE_MODEL = "gemini-3.1-flash-image"
MAX_SIDE = 768

DAMAGE_PROMPTS = {
    "water_stain": "brown water stains spreading up the lower wall and a damp, darkened floor; "
    "no water pooled on the floor",
    "standing_water": "about two centimetres of clear standing water covering the floor, "
    "with reflections",
    "mold": "black and green mold patches on the lower wall and warped baseboards; "
    "the floor is dry",
    "sewage": "murky brown sewage water pooled on the floor around a floor drain",
}


def photo_prompt(room: str, damage: str, variant: int) -> str:
    angle = "Wide shot from the doorway." if variant == 1 else "Close-up at knee height."
    return (
        "A realistic smartphone photo taken by a homeowner for an insurance claim: "
        f"the {room} of a typical Texas house, showing {DAMAGE_PROMPTS[damage]}. {angle} "
        "Daylight, slightly cluttered, no people, no text or watermarks."
    )


def normalise_jpeg(data: bytes) -> bytes:
    image = Image.open(io.BytesIO(data)).convert("RGB")
    image.thumbnail((MAX_SIDE, MAX_SIDE))
    out = io.BytesIO()
    image.save(out, "JPEG", quality=80, optimize=True)
    return out.getvalue()


def build_library(out: Path, generate: ImageGenerator) -> int:
    out.mkdir(parents=True, exist_ok=True)
    created, labels = 0, []
    for room in ROOMS:
        for damage in DAMAGE_TYPES:
            for variant in range(1, PHOTO_VARIANTS + 1):
                lid = library_id(room, damage, variant)
                path = out / f"{lid}.jpg"
                if not path.exists():
                    path.write_bytes(normalise_jpeg(generate(photo_prompt(room, damage, variant))))
                    created += 1
                labels.append(
                    {
                        "library_id": lid,
                        "room": room,
                        "damage_type": damage,
                        "standing_water": STANDING_WATER[damage],
                    }
                )
    (out / "labels.jsonl").write_text("".join(json.dumps(label) + "\n" for label in labels))
    return created


class PhotoLibrary:
    def __init__(self, root: Path = DEFAULT_LIBRARY):
        self._root = root

    def get(self, lid: str) -> bytes:
        path = self._root / f"{lid}.jpg"
        if not path.exists():
            raise FileNotFoundError(f"photo {lid} not in {self._root} - run synth-photos")
        return path.read_bytes()


def gemini_image_generator(api_key: str, model: str) -> ImageGenerator:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)

    def generate(prompt: str) -> bytes:
        response = client.models.generate_content(
            model=model,
            contents=[prompt],
            config=types.GenerateContentConfig(response_modalities=["IMAGE"]),
        )
        for part in response.candidates[0].content.parts:
            if part.inline_data is not None and part.inline_data.data:
                return part.inline_data.data
        raise RuntimeError(f"{model} returned no image for: {prompt[:80]}")

    return generate


def main() -> None:
    from claims_core.settings import CoreSettings

    parser = argparse.ArgumentParser(description="Generate the photo library (needs a key)")
    parser.add_argument("--out", type=Path, default=DEFAULT_LIBRARY)
    parser.add_argument("--model", default=DEFAULT_IMAGE_MODEL)
    args = parser.parse_args()
    key = CoreSettings().google_api_key
    if not key:
        raise SystemExit("GOOGLE_API_KEY is not set")
    created = build_library(args.out, gemini_image_generator(key, args.model))
    print(f"created {created} image(s) in {args.out}")
