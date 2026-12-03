"""Development stand-in for the measurements API contract.

Validates payloads the way the editor expects the real service to, and returns *illustrative*
quantities so the UI can be exercised. These numbers are not authoritative: the measurements
app owns geometry calculations. Nothing here is written to the database except the user's
session, and nothing is sent anywhere else.
"""
import math
import uuid

WALLS = ("north", "east", "south", "west")
OPENING_TYPES = ("door", "window")
MAX_ROOMS = 200
MAX_OPENINGS = 40
MAX_NAME = 80
MAX_SPAN = 12000  # inches (1,000 ft)
MAX_HEIGHT = 600  # inches (50 ft)
MAX_COORD = 100000


def _number(value, label, errors, minimum=None, maximum=None, positive=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        errors.append(f"{label} must be a number of inches.")
        return None
    if positive and value <= 0:
        errors.append(f"{label} must be greater than zero.")
        return None
    if minimum is not None and value < minimum:
        errors.append(f"{label} must be at least {minimum} inches.")
        return None
    if maximum is not None and value > maximum:
        errors.append(f"{label} must be at most {maximum} inches.")
        return None
    return int(value) if float(value).is_integer() else round(float(value), 3)


def _uuid(value, label, errors, seen):
    try:
        text = str(uuid.UUID(str(value)))
    except (ValueError, TypeError, AttributeError):
        errors.append(f"{label} id must be a UUID.")
        return None
    if text in seen:
        errors.append(f"{label} id {text} is duplicated.")
        return None
    seen.add(text)
    return text


def wall_length(room, wall):
    return room["width"] if wall in ("north", "south") else room["length"]


def validate(data):
    """Return ``(rooms, errors)``; rooms are normalized copies of the valid input."""
    if not isinstance(data, dict) or not isinstance(data.get("rooms"), list):
        return [], ['Body must be a JSON object with a "rooms" list.']
    if len(data["rooms"]) > MAX_ROOMS:
        return [], [f"A plan can hold at most {MAX_ROOMS} rooms."]
    errors, rooms, seen = [], [], set()
    for index, raw in enumerate(data["rooms"], start=1):
        if not isinstance(raw, dict):
            errors.append(f"Room {index} must be an object.")
            continue
        name = raw.get("name")
        label = f'Room {index} ("{name}")' if isinstance(name, str) and name.strip() else f"Room {index}"
        if not isinstance(name, str) or not name.strip():
            errors.append(f"{label} needs a name.")
        elif len(name.strip()) > MAX_NAME:
            errors.append(f"{label} name is longer than {MAX_NAME} characters.")
        room = {
            "id": _uuid(raw.get("id"), label, errors, seen),
            "name": name.strip() if isinstance(name, str) else "",
            "x": _number(raw.get("x"), f"{label} x", errors, -MAX_COORD, MAX_COORD),
            "y": _number(raw.get("y"), f"{label} y", errors, -MAX_COORD, MAX_COORD),
            "width": _number(raw.get("width"), f"{label} width", errors, maximum=MAX_SPAN, positive=True),
            "length": _number(raw.get("length"), f"{label} length", errors, maximum=MAX_SPAN, positive=True),
            "height": _number(raw.get("height"), f"{label} ceiling height", errors, maximum=MAX_HEIGHT, positive=True),
            "openings": [],
        }
        openings = raw.get("openings", [])
        if not isinstance(openings, list):
            errors.append(f"{label} openings must be a list.")
            openings = []
        if len(openings) > MAX_OPENINGS:
            errors.append(f"{label} has more than {MAX_OPENINGS} openings.")
            openings = []
        for o_index, item in enumerate(openings, start=1):
            o_label = f"{label} opening {o_index}"
            if not isinstance(item, dict):
                errors.append(f"{o_label} must be an object.")
                continue
            kind, wall = item.get("type"), item.get("wall")
            if kind not in OPENING_TYPES:
                errors.append(f"{o_label} type must be door or window.")
            if wall not in WALLS:
                errors.append(f"{o_label} wall must be north, east, south or west.")
            opening = {
                "id": _uuid(item.get("id"), o_label, errors, seen),
                "type": kind,
                "wall": wall,
                "offset": _number(item.get("offset"), f"{o_label} offset", errors, minimum=0, maximum=MAX_SPAN),
                "width": _number(item.get("width"), f"{o_label} width", errors, maximum=MAX_SPAN, positive=True),
                "height": _number(item.get("height"), f"{o_label} height", errors, maximum=MAX_HEIGHT, positive=True),
            }
            if None not in opening.values() and None not in (room["width"], room["length"], room["height"]):
                if opening["offset"] + opening["width"] > wall_length(room, wall):
                    errors.append(f"{o_label} does not fit on the {wall} wall.")
                if opening["height"] > room["height"]:
                    errors.append(f"{o_label} is taller than the ceiling.")
            room["openings"].append(opening)
        rooms.append(room)
    return (rooms, []) if not errors else ([], errors)


def quantities(room):
    """Illustrative per-room quantities (mock only; the measurements app is authoritative)."""
    w, l, h = room["width"], room["length"], room["height"]
    perimeter = 2 * (w + l)
    openings = sum(o["width"] * o["height"] for o in room["openings"])
    return {
        "floor_area_sqft": round(w * l / 144, 2),
        "ceiling_area_sqft": round(w * l / 144, 2),
        "perimeter_lf": round(perimeter / 12, 2),
        "wall_area_sqft": round(perimeter * h / 144, 2),
        "opening_area_sqft": round(openings / 144, 2),
        "net_wall_area_sqft": round((perimeter * h - openings) / 144, 2),
        "volume_cuft": round(w * l * h / 1728, 2),
    }


def payload(rooms):
    return {"rooms": rooms, "quantities": {r["id"]: quantities(r) for r in rooms}, "source": "sketcher-mock"}
