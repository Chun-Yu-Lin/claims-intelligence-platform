"""Shared vocabulary for sampling, photos and narratives."""

from claims_core.trust.schemas import ROOM_NAMES

ROOMS: tuple[str, ...] = ROOM_NAMES
BACKUP_ROOMS: tuple[str, ...] = ("basement", "laundry room", "main bathroom")
FLOOD_ROOMS: tuple[str, ...] = ("basement", "hallway", "laundry room")
DAMAGE_TYPES: tuple[str, ...] = ("water_stain", "standing_water", "mold", "sewage")
STANDING_WATER: dict[str, bool] = {
    "water_stain": False,
    "standing_water": True,
    "mold": False,
    "sewage": True,
}
PHOTO_VARIANTS = 2


def library_id(room: str, damage: str, variant: int) -> str:
    return f"{room.replace(' ', '_')}-{damage}-{variant}"
