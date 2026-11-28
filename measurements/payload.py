"""Validation and serialization for the measurements JSON API (see docs/PHASE3_MEASUREMENTS.md)."""
import json
import uuid
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from . import geometry

MAX_PAYLOAD_BYTES = 256 * 1024
MAX_NAME_LENGTH = 80
ROOM_KEYS = {"id", "name", "x", "y", "width", "length", "height", "openings"}
OPENING_KEYS = {"id", "type", "wall", "offset", "width", "height"}


class PayloadError(Exception):
    def __init__(self, errors):
        super().__init__(errors)
        self.errors = errors


def _reject_constant(name):
    raise ValueError(f"{name} is not allowed")


def loads(body):
    """Parse JSON keeping every number exact (Decimal) and rejecting NaN/Infinity."""
    try:
        return json.loads(body, parse_float=Decimal, parse_int=Decimal, parse_constant=_reject_constant)
    except (ValueError, UnicodeDecodeError, RecursionError):
        raise PayloadError([{"path": "", "message": "Body must be valid JSON."}])


def to_json_number(value):
    """Decimal -> int when whole, else float. Values are at most 4 decimal places so this is exact on output."""
    value = Decimal(value)
    return int(value) if value == value.to_integral_value() else float(value)


class _Validator:
    def __init__(self):
        self.errors = []

    def error(self, path, message):
        self.errors.append({"path": path, "message": message})

    def number(self, obj, key, path, *, minimum, maximum, positive=False):
        value = obj.get(key)
        where = f"{path}.{key}"
        if not isinstance(value, Decimal):
            self.error(where, "Must be a number." if key in obj else "Required.")
            return None
        try:
            value = value.quantize(geometry.DIMENSION_STEP, rounding=ROUND_HALF_UP)
        except InvalidOperation:
            self.error(where, "Number is out of range.")
            return None
        if positive and value <= 0:
            self.error(where, "Must be greater than zero.")
        elif value < minimum:
            self.error(where, f"Must be at least {minimum}.")
        elif value > maximum:
            self.error(where, f"Must be at most {maximum}.")
        else:
            return value
        return None

    def uid(self, obj, path, seen):
        raw = obj.get("id")
        try:
            value = uuid.UUID(raw) if isinstance(raw, str) else None
        except ValueError:
            value = None
        if value is None:
            self.error(f"{path}.id", "Must be a UUID string.")
        elif value in seen:
            self.error(f"{path}.id", "Duplicate id.")
        else:
            seen.add(value)
        return value

    def choice(self, obj, key, path, options):
        value = obj.get(key)
        if value not in options:
            self.error(f"{path}.{key}", f"Must be one of: {', '.join(options)}.")
            return None
        return value

    def keys(self, obj, allowed, path):
        unknown = sorted(set(obj) - allowed)
        if unknown:
            self.error(path, f"Unknown field(s): {', '.join(unknown)}.")


def parse_rooms(data):
    """Validate a decoded payload. Returns a list of clean room dicts or raises PayloadError."""
    v = _Validator()
    if not isinstance(data, dict) or not isinstance(data.get("rooms"), list):
        raise PayloadError([{"path": "rooms", "message": "Body must be an object with a 'rooms' array."}])
    rooms_in = data["rooms"]
    if len(rooms_in) > geometry.MAX_ROOMS:
        raise PayloadError([{"path": "rooms", "message": f"At most {geometry.MAX_ROOMS} rooms are allowed."}])
    room_ids, opening_ids, rooms = set(), set(), []
    for r_index, raw in enumerate(rooms_in):
        path = f"rooms[{r_index}]"
        if not isinstance(raw, dict):
            v.error(path, "Room must be an object.")
            continue
        v.keys(raw, ROOM_KEYS, path)
        name = raw.get("name")
        if not isinstance(name, str) or not name.strip():
            v.error(f"{path}.name", "Required text.")
        elif len(name.strip()) > MAX_NAME_LENGTH:
            v.error(f"{path}.name", f"At most {MAX_NAME_LENGTH} characters.")
        room = {
            "uid": v.uid(raw, path, room_ids),
            "name": name.strip() if isinstance(name, str) else None,
            "x": v.number(raw, "x", path, minimum=-geometry.MAX_COORDINATE, maximum=geometry.MAX_COORDINATE),
            "y": v.number(raw, "y", path, minimum=-geometry.MAX_COORDINATE, maximum=geometry.MAX_COORDINATE),
            "width": v.number(raw, "width", path, minimum=0, maximum=geometry.MAX_DIMENSION, positive=True),
            "length": v.number(raw, "length", path, minimum=0, maximum=geometry.MAX_DIMENSION, positive=True),
            "height": v.number(raw, "height", path, minimum=0, maximum=geometry.MAX_HEIGHT, positive=True),
            "openings": [],
        }
        openings_in = raw.get("openings", [])
        if not isinstance(openings_in, list):
            v.error(f"{path}.openings", "Must be an array.")
            openings_in = []
        elif len(openings_in) > geometry.MAX_OPENINGS_PER_ROOM:
            v.error(f"{path}.openings", f"At most {geometry.MAX_OPENINGS_PER_ROOM} openings per room.")
            openings_in = []
        complete = True
        for o_index, raw_o in enumerate(openings_in):
            o_path = f"{path}.openings[{o_index}]"
            if not isinstance(raw_o, dict):
                v.error(o_path, "Opening must be an object.")
                complete = False
                continue
            v.keys(raw_o, OPENING_KEYS, o_path)
            opening = {
                "uid": v.uid(raw_o, o_path, opening_ids),
                "type": v.choice(raw_o, "type", o_path, geometry.OPENING_TYPES),
                "wall": v.choice(raw_o, "wall", o_path, geometry.WALLS),
                "offset": v.number(raw_o, "offset", o_path, minimum=0, maximum=geometry.MAX_DIMENSION),
                "width": v.number(raw_o, "width", o_path, minimum=0, maximum=geometry.MAX_DIMENSION, positive=True),
                "height": v.number(raw_o, "height", o_path, minimum=0, maximum=geometry.MAX_HEIGHT, positive=True),
            }
            complete = complete and None not in opening.values()
            room["openings"].append(opening)
        # Boundary and overlap checks need every dimension of the room and its openings.
        if complete and None not in (room["width"], room["length"], room["height"]):
            spec = to_spec(room)
            for o_index, message in geometry.opening_errors(spec):
                v.error(f"{path}.openings[{o_index}]", message)
        rooms.append(room)
    if v.errors:
        raise PayloadError(v.errors)
    return rooms


def to_spec(room):
    return geometry.RoomSpec(room["width"], room["length"], room["height"], tuple(
        geometry.OpeningSpec(o["type"], o["wall"], o["offset"], o["width"], o["height"]) for o in room["openings"]))


def serialize(rooms, waste_pct):
    """rooms: Room model instances with openings prefetched."""
    out_rooms, quantities = [], {}
    for room in rooms:
        openings = list(room.openings.all())
        room_id = str(room.uid)
        out_rooms.append({
            "id": room_id, "name": room.name,
            **{k: to_json_number(getattr(room, k)) for k in ("x", "y", "width", "length", "height")},
            "openings": [{
                "id": str(o.uid), "type": o.kind, "wall": o.wall,
                **{k: to_json_number(getattr(o, k)) for k in ("offset", "width", "height")},
            } for o in openings],
        })
        quantities[room_id] = {k: to_json_number(v) for k, v in geometry.room_quantities(room.spec(openings)).items()}
    return {"rooms": out_rooms, "quantities": quantities, "waste_pct": to_json_number(waste_pct)}
