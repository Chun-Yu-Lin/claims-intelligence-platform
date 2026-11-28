import io
import json

import pytest
from PIL import Image

from synthdata.photos import PhotoLibrary, build_library, photo_prompt
from synthdata.testing import fake_image
from synthdata.vocab import DAMAGE_TYPES, PHOTO_VARIANTS, ROOMS


def test_build_library_writes_every_combination_once(tmp_path):
    prompts = []

    def generate(prompt):
        prompts.append(prompt)
        return fake_image(prompt)

    expected = len(ROOMS) * len(DAMAGE_TYPES) * PHOTO_VARIANTS
    assert build_library(tmp_path, generate) == expected == 48
    assert build_library(tmp_path, generate) == 0  # existing images are kept
    labels = [json.loads(line) for line in (tmp_path / "labels.jsonl").read_text().splitlines()]
    assert len(labels) == 48 and len(set(prompts)) == 48
    first = labels[0]
    assert set(first) == {"library_id", "room", "damage_type", "standing_water"}
    data = PhotoLibrary(tmp_path).get(first["library_id"])
    assert Image.open(io.BytesIO(data)).format == "JPEG"


def test_missing_photo_is_a_clear_error(tmp_path):
    with pytest.raises(FileNotFoundError, match="synth-photos"):
        PhotoLibrary(tmp_path).get("kitchen-mold-1")


def test_prompt_names_room_and_damage():
    prompt = photo_prompt("basement", "sewage", 2)
    assert "basement" in prompt and "sewage" in prompt and "no text" in prompt


def test_fake_images_differ_per_prompt():
    assert fake_image("a") != fake_image("b")
