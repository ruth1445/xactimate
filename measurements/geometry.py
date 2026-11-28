"""Pure Decimal geometry for rectangular rooms. No Django imports, no floats.

Conventions (all inputs in inches):
- A room is an axis-aligned rectangle. ``width`` runs along x (west -> east),
  ``length`` runs along y (north -> south), ``height`` is the flat ceiling height.
- North and south walls are ``width`` long; east and west walls are ``length`` long.
- An opening's ``offset`` is measured along its wall from the wall's start
  (the west end of north/south walls, the north end of east/west walls).
- Ceiling area equals floor area (flat ceilings only).
- Openings are deducted from net wall area. Only doors are deducted from
  baseboard; windows sit above the baseboard.

Outputs are square feet and linear feet, rounded half-up to 0.001 to match
the precision of estimate line quantities.
"""
from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP

SQ_IN_PER_SQ_FT = Decimal("144")
IN_PER_FT = Decimal("12")
HUNDRED = Decimal("100")
QUANTITY_STEP = Decimal("0.001")
DIMENSION_STEP = Decimal("0.0001")

WALLS = ("north", "east", "south", "west")
OPENING_TYPES = ("door", "window")
MAX_DIMENSION = Decimal("12000")   # 1,000 ft wall
MAX_HEIGHT = Decimal("1200")       # 100 ft ceiling
MAX_COORDINATE = Decimal("120000")
MAX_ROOMS = 100
MAX_OPENINGS_PER_ROOM = 40

# key -> (label, unit). Keys are the API's quantity names.
QUANTITIES = {
    "floor_area_sq_ft": ("Floor area", "sq ft"),
    "ceiling_area_sq_ft": ("Ceiling area", "sq ft"),
    "wall_area_gross_sq_ft": ("Wall area (gross)", "sq ft"),
    "wall_area_net_sq_ft": ("Wall area (net of openings)", "sq ft"),
    "perimeter_lin_ft": ("Perimeter", "lin ft"),
    "baseboard_net_lin_ft": ("Baseboard (net of doors)", "lin ft"),
}


@dataclass(frozen=True)
class OpeningSpec:
    type: str
    wall: str
    offset: Decimal
    width: Decimal
    height: Decimal


@dataclass(frozen=True)
class RoomSpec:
    width: Decimal
    length: Decimal
    height: Decimal
    openings: tuple = field(default_factory=tuple)


def round_quantity(value):
    return Decimal(value).quantize(QUANTITY_STEP, rounding=ROUND_HALF_UP)


def plain(value):
    """Decimal as plain text without trailing zeros or exponent: 180.0000 -> '180', 0.5000 -> '0.5'."""
    text = format(Decimal(value), "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def wall_length(room, wall):
    if wall in ("north", "south"):
        return room.width
    if wall in ("east", "west"):
        return room.length
    raise ValueError(f"Unknown wall: {wall!r}")


def room_quantities(room):
    """Calculated quantities for one valid room, keyed as in QUANTITIES."""
    perimeter = 2 * (room.width + room.length)
    floor = room.width * room.length
    gross_wall = perimeter * room.height
    opening_area = sum((o.width * o.height for o in room.openings), Decimal("0"))
    door_width = sum((o.width for o in room.openings if o.type == "door"), Decimal("0"))
    return {
        "floor_area_sq_ft": round_quantity(floor / SQ_IN_PER_SQ_FT),
        "ceiling_area_sq_ft": round_quantity(floor / SQ_IN_PER_SQ_FT),
        "wall_area_gross_sq_ft": round_quantity(gross_wall / SQ_IN_PER_SQ_FT),
        "wall_area_net_sq_ft": round_quantity((gross_wall - opening_area) / SQ_IN_PER_SQ_FT),
        "perimeter_lin_ft": round_quantity(perimeter / IN_PER_FT),
        "baseboard_net_lin_ft": round_quantity((perimeter - door_width) / IN_PER_FT),
    }


def with_waste(quantity, waste_pct):
    """Apply a material waste percentage to an already-rounded quantity."""
    return round_quantity(Decimal(quantity) * (HUNDRED + Decimal(waste_pct)) / HUNDRED)


def opening_errors(room):
    """Return [(opening_index_or_None, message)] for boundary and overlap problems.

    Assumes each dimension is already known to be positive. Openings that merely
    touch (one ends exactly where the next starts) do not overlap.
    """
    errors = []
    by_wall = {}
    for index, opening in enumerate(room.openings):
        if opening.wall not in WALLS:
            errors.append((index, f"Wall must be one of {', '.join(WALLS)}."))
            continue
        if opening.type not in OPENING_TYPES:
            errors.append((index, f"Type must be one of {', '.join(OPENING_TYPES)}."))
        length = wall_length(room, opening.wall)
        if opening.offset < 0:
            errors.append((index, "Offset cannot be negative."))
        elif opening.offset + opening.width > length:
            errors.append((index, f"Opening extends past the end of the {opening.wall} wall ({length} in)."))
        if opening.height > room.height:
            errors.append((index, f"Opening is taller than the ceiling height ({room.height} in)."))
        by_wall.setdefault(opening.wall, []).append(index)
    for wall, indexes in by_wall.items():
        ordered = sorted(indexes, key=lambda i: (room.openings[i].offset, i))
        for previous, current in zip(ordered, ordered[1:]):
            a, b = room.openings[previous], room.openings[current]
            if b.offset < a.offset + a.width:
                errors.append((current, f"Overlaps another opening on the {wall} wall."))
    return errors
