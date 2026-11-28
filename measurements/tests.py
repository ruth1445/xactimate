import json
import uuid
from decimal import Decimal as D
from django.contrib.auth import get_user_model
from django.test import Client, SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from estimates.models import Project, PriceItem, EstimateLine
from . import geometry, payload
from .geometry import OpeningSpec as O, RoomSpec as R, room_quantities, with_waste, opening_errors, round_quantity
from .models import Room, Opening, MeasuredLine, MeasurementSettings


def door(wall="north", offset=0, width=36, height=80):
    return O("door", wall, D(offset), D(width), D(height))


def window(wall="north", offset=0, width=48, height=36):
    return O("window", wall, D(offset), D(width), D(height))


def room(width=180, length=144, height=96, *openings):
    return R(D(width), D(length), D(height), tuple(openings))


class QuantityTests(SimpleTestCase):
    def test_plain_rectangle(self):
        q = room_quantities(room())  # 15 ft x 12 ft x 8 ft
        self.assertEqual(q, {
            "floor_area_sq_ft": D("180.000"), "ceiling_area_sq_ft": D("180.000"),
            "wall_area_gross_sq_ft": D("432.000"), "wall_area_net_sq_ft": D("432.000"),
            "perimeter_lin_ft": D("54.000"), "baseboard_net_lin_ft": D("54.000")})

    def test_door_reduces_wall_area_and_baseboard(self):
        q = room_quantities(room(180, 144, 96, door()))  # 36 x 80 in = 20 sq ft
        self.assertEqual(q["wall_area_net_sq_ft"], D("412.000"))
        self.assertEqual(q["wall_area_gross_sq_ft"], D("432.000"))
        self.assertEqual(q["baseboard_net_lin_ft"], D("51.000"))

    def test_window_reduces_wall_area_but_not_baseboard(self):
        q = room_quantities(room(180, 144, 96, window()))  # 48 x 36 in = 12 sq ft
        self.assertEqual(q["wall_area_net_sq_ft"], D("420.000"))
        self.assertEqual(q["baseboard_net_lin_ft"], D("54.000"))

    def test_mixed_openings_on_all_walls(self):
        q = room_quantities(room(180, 144, 96, door("north", 12), door("east", 0, 30, 80),
                                 window("south", 60), window("west", 50, 24, 24)))
        openings = 36 * 80 + 30 * 80 + 48 * 36 + 24 * 24  # 7584 sq in
        self.assertEqual(q["wall_area_net_sq_ft"], round_quantity(D(62208 - openings) / 144))
        self.assertEqual(q["wall_area_net_sq_ft"], D("379.333"))
        self.assertEqual(q["baseboard_net_lin_ft"], D("48.500"))  # (648 - 66) / 12

    def test_fractional_inches_are_exact(self):
        q = room_quantities(room("121.5", "97.25", "96.5"))
        self.assertEqual(q["floor_area_sq_ft"], D("82.055"))       # 11815.875 / 144 = 82.0546875
        self.assertEqual(q["perimeter_lin_ft"], D("36.458"))       # 437.5 / 12 = 36.4583...
        self.assertEqual(q["wall_area_gross_sq_ft"], D("293.186"))  # 437.5 * 96.5 / 144 = 293.1857...

    def test_tenths_do_not_accumulate_binary_error(self):
        q = room_quantities(room("0.1", "0.2", "0.3"))
        self.assertEqual(q["perimeter_lin_ft"], D("0.050"))  # 0.6 in exactly
        self.assertEqual(q["floor_area_sq_ft"], D("0.000"))

    def test_rounding_is_half_up(self):
        self.assertEqual(round_quantity(D("0.0025")), D("0.003"))  # half-even would give 0.002
        self.assertEqual(round_quantity(D("2.0004999")), D("2.000"))
        q = room_quantities(room(1, "0.36", 1))  # 0.36 / 144 = 0.0025 sq ft
        self.assertEqual(q["floor_area_sq_ft"], D("0.003"))

    def test_quantities_are_decimal_with_three_places(self):
        for value in room_quantities(room("100.3333", 77, "95.1", door())).values():
            self.assertIsInstance(value, D)
            self.assertEqual(value.as_tuple().exponent, -3)

    def test_ceiling_equals_floor(self):
        for w, l in ((1, 1), (180, 144), ("33.3333", "1.0001"), (12000, 12000)):
            q = room_quantities(room(w, l, 96))
            self.assertEqual(q["ceiling_area_sq_ft"], q["floor_area_sq_ft"])

    def test_square_room_orientation_does_not_matter(self):
        a = room_quantities(room(144, 180, 96, door("east")))
        b = room_quantities(room(180, 144, 96, door("north")))
        self.assertEqual(a, b)

    def test_maximum_room_size(self):
        q = room_quantities(room(12000, 12000, 1200))
        self.assertEqual(q["floor_area_sq_ft"], D("1000000.000"))
        self.assertEqual(q["wall_area_gross_sq_ft"], D("400000.000"))
        self.assertEqual(q["perimeter_lin_ft"], D("4000.000"))

    def test_fully_covered_walls_give_zero_net(self):
        q = room_quantities(room(36, 36, 80, *(door(w) for w in geometry.WALLS)))
        self.assertEqual(q["wall_area_net_sq_ft"], D("0.000"))
        self.assertEqual(q["baseboard_net_lin_ft"], D("0.000"))

    def test_identities_hold_for_many_rooms(self):
        for w in (1, 37, "60.5", 144, 240):
            for l in (1, 48, "99.75", 180):
                for h in (80, 96, "107.5"):
                    spec = room(w, l, h, *([door("north", 0, min(D(w), 30), 80)] if D(w) >= 1 and D(h) >= 80 else []))
                    q = room_quantities(spec)
                    self.assertLessEqual(q["wall_area_net_sq_ft"], q["wall_area_gross_sq_ft"])
                    self.assertLessEqual(q["baseboard_net_lin_ft"], q["perimeter_lin_ft"])
                    self.assertGreaterEqual(q["wall_area_net_sq_ft"], 0)
                    self.assertEqual(q["perimeter_lin_ft"], round_quantity(2 * (D(w) + D(l)) / 12))


class WasteTests(SimpleTestCase):
    def test_waste_percentages(self):
        self.assertEqual(with_waste(D("180.000"), D("0")), D("180.000"))
        self.assertEqual(with_waste(D("180.000"), D("10")), D("198.000"))
        self.assertEqual(with_waste(D("54.000"), D("12.5")), D("60.750"))
        self.assertEqual(with_waste(D("412.000"), D("100")), D("824.000"))
        self.assertEqual(with_waste(D("82.055"), D("7.25")), D("88.004"))  # 88.0039875

    def test_waste_rounds_half_up(self):
        self.assertEqual(with_waste(D("0.005"), D("10")), D("0.006"))  # 0.0055
        self.assertEqual(with_waste(D("0.025"), D("10")), D("0.028"))  # 0.0275

    def test_waste_applies_to_rounded_quantity(self):
        base = room_quantities(room("121.5", "97.25", 96))["floor_area_sq_ft"]
        self.assertEqual(with_waste(base, D("10")), D("90.261"))  # 82.055 * 1.1 = 90.2605


class OpeningValidationTests(SimpleTestCase):
    def messages(self, spec):
        return [(i, m) for i, m in opening_errors(spec)]

    def test_valid_openings(self):
        self.assertEqual(self.messages(room(180, 144, 96, door("north", 144), window("east", 96))), [])

    def test_opening_may_end_exactly_at_wall_end(self):
        self.assertEqual(self.messages(room(180, 144, 96, door("north", 144, 36))), [])
        self.assertEqual(self.messages(room(180, 144, 96, door("west", 108, 36))), [])

    def test_opening_past_wall_end(self):
        errors = self.messages(room(180, 144, 96, door("north", "144.0001", 36)))
        self.assertEqual(len(errors), 1)
        self.assertIn("past the end of the north wall", errors[0][1])

    def test_wall_lengths_follow_orientation(self):
        # 150 in fits on the north wall (180) but not the east wall (144).
        self.assertEqual(self.messages(room(180, 144, 96, window("north", 0, 150))), [])
        self.assertEqual(len(self.messages(room(180, 144, 96, window("east", 0, 150)))), 1)
        self.assertEqual(len(self.messages(room(180, 144, 96, window("south", 31, 150)))), 1)

    def test_negative_offset(self):
        self.assertIn("negative", self.messages(room(180, 144, 96, door("north", -1)))[0][1])

    def test_height(self):
        self.assertEqual(self.messages(room(180, 144, 80, door(height=80))), [])
        self.assertIn("taller", self.messages(room(180, 144, "79.9", door(height=80)))[0][1])

    def test_overlap_detected_regardless_of_order_and_type(self):
        errors = self.messages(room(180, 144, 96, window("north", 100), door("north", 10), door("north", 40)))
        self.assertEqual(errors, [(2, "Overlaps another opening on the north wall.")])
        self.assertEqual(len(self.messages(room(180, 144, 96, door("north", 10), window("north", "45.9999")))), 1)

    def test_identical_openings_overlap(self):
        self.assertEqual(len(self.messages(room(180, 144, 96, door("south", 20), door("south", 20)))), 1)

    def test_touching_openings_do_not_overlap(self):
        self.assertEqual(self.messages(room(180, 144, 96, door("north", 0), door("north", 36), window("north", 72))), [])

    def test_same_offset_on_different_walls_is_fine(self):
        self.assertEqual(self.messages(room(180, 144, 96, *(door(w, 10) for w in geometry.WALLS))), [])

    def test_unknown_wall_and_type(self):
        errors = self.messages(room(180, 144, 96, O("door", "up", D(0), D(1), D(1)), O("skylight", "north", D(0), D(1), D(1))))
        self.assertEqual([i for i, _ in errors], [0, 1])


def room_json(**overrides):
    data = {"id": str(uuid.uuid4()), "name": "Kitchen", "x": 0, "y": 0, "width": 180, "length": 144, "height": 96,
            "openings": [{"id": str(uuid.uuid4()), "type": "door", "wall": "north", "offset": 12, "width": 36, "height": 80}]}
    data.update(overrides)
    return data


@override_settings(SECURE_SSL_REDIRECT=False)
class ApiTests(TestCase):
    def setUp(self):
        users = get_user_model().objects
        self.owner = users.create_user(username="owner")
        self.other = users.create_user(username="other")
        self.project = Project.objects.create(owner=self.owner, title="Fictional house")
        self.foreign = Project.objects.create(owner=self.other, title="Other house")
        self.url = reverse("measurements:api", args=[self.project.pk])
        self.client.force_login(self.owner)

    def put(self, data, url=None, client=None, **extra):
        body = data if isinstance(data, (str, bytes)) else json.dumps(data)
        return (client or self.client).put(url or self.url, body, content_type="application/json", **extra)

    def errors(self, response):
        self.assertEqual(response.status_code, 400, response.content)
        return response.json()["errors"]

    def test_get_empty(self):
        self.assertEqual(self.client.get(self.url).json(), {"rooms": [], "quantities": {}, "waste_pct": 10})

    def test_put_round_trip_and_quantities(self):
        kitchen = room_json()
        hall = room_json(name="Hall")
        hall.update(x=192, y=-12.5, width=40.25, length=120, height=96, openings=[])
        response = self.put({"rooms": [kitchen, hall]})
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["rooms"], [kitchen, hall])
        self.assertEqual(list(body["quantities"]), [kitchen["id"], hall["id"]])
        self.assertEqual(body["quantities"][kitchen["id"]], {
            "floor_area_sq_ft": 180, "ceiling_area_sq_ft": 180, "wall_area_gross_sq_ft": 432,
            "wall_area_net_sq_ft": 412, "perimeter_lin_ft": 54, "baseboard_net_lin_ft": 51})
        self.assertEqual(body["quantities"][hall["id"]]["floor_area_sq_ft"], 33.542)  # 4830 / 144
        self.assertEqual(self.client.get(self.url).json(), body)

    def test_put_accepts_round_tripped_response_and_replaces_rooms(self):
        first = self.put({"rooms": [room_json(), room_json(name="Bath")]}).json()
        first["rooms"] = first["rooms"][1:]
        second = self.put(first)
        self.assertEqual(second.status_code, 200)
        self.assertEqual([r["name"] for r in second.json()["rooms"]], ["Bath"])
        self.assertEqual(Room.objects.filter(project=self.project).count(), 1)
        self.assertEqual(Opening.objects.count(), 1)
        self.assertEqual(self.put({"rooms": []}).json()["rooms"], [])
        self.assertFalse(Opening.objects.exists())

    def test_dimensions_are_decimal_exact(self):
        body = self.put({"rooms": [room_json(width=0.1, length=0.2, height=0.3, openings=[])]}).json()
        r = body["rooms"][0]
        self.assertEqual((r["width"], r["length"], r["height"]), (0.1, 0.2, 0.3))
        self.assertEqual(Room.objects.get().width, D("0.1"))
        self.assertEqual(body["quantities"][r["id"]]["perimeter_lin_ft"], 0.05)

    def test_more_than_four_decimals_are_rounded(self):
        r = self.put({"rooms": [room_json(width=180.00004, length=144.00005, openings=[])]}).json()["rooms"][0]
        self.assertEqual((r["width"], r["length"]), (180, 144.0001))

    def test_same_uuid_allowed_in_different_projects(self):
        shared = room_json()
        self.assertEqual(self.put({"rooms": [shared]}).status_code, 200)
        self.client.force_login(self.other)
        self.assertEqual(self.put({"rooms": [shared]}, reverse("measurements:api", args=[self.foreign.pk])).status_code, 200)

    def test_dimension_validation(self):
        cases = [
            ({"width": 0}, "rooms[0].width", "greater than zero"),
            ({"length": -5}, "rooms[0].length", "greater than zero"),
            ({"height": 0.00001}, "rooms[0].height", "greater than zero"),
            ({"width": "180"}, "rooms[0].width", "number"),
            ({"height": True}, "rooms[0].height", "number"),
            ({"width": 12000.0001}, "rooms[0].width", "at most"),
            ({"height": 1201}, "rooms[0].height", "at most"),
            ({"x": 1e9}, "rooms[0].x", "at most"),
            ({"y": None}, "rooms[0].y", "number"),
            ({"name": "  "}, "rooms[0].name", "Required"),
            ({"name": "x" * 81}, "rooms[0].name", "80"),
            ({"id": "not-a-uuid"}, "rooms[0].id", "UUID"),
            ({"id": 5}, "rooms[0].id", "UUID"),
            ({"rotation": 90}, "rooms[0]", "Unknown field"),
            ({"openings": {}}, "rooms[0].openings", "array"),
        ]
        for overrides, path, text in cases:
            with self.subTest(overrides=overrides):
                errors = self.errors(self.put({"rooms": [room_json(**overrides)]}))
                self.assertIn(path, [e["path"] for e in errors])
                self.assertIn(text, " ".join(e["message"] for e in errors if e["path"] == path))
        missing = room_json()
        del missing["height"]
        self.assertEqual(self.errors(self.put({"rooms": [missing]})), [{"path": "rooms[0].height", "message": "Required."}])

    def test_opening_validation(self):
        def with_opening(**overrides):
            opening = {"id": str(uuid.uuid4()), "type": "door", "wall": "north", "offset": 12, "width": 36, "height": 80}
            opening.update(overrides)
            return {"rooms": [room_json(openings=[opening])]}
        cases = [
            ({"type": "skylight"}, "type"), ({"wall": "up"}, "wall"), ({"width": 0}, "width"),
            ({"height": -1}, "height"), ({"offset": -1}, "offset"), ({"offset": "12"}, "offset"),
            ({"colour": "red"}, None),
        ]
        for overrides, field in cases:
            with self.subTest(overrides=overrides):
                paths = [e["path"] for e in self.errors(self.put(with_opening(**overrides)))]
                self.assertIn("rooms[0].openings[0]" + (f".{field}" if field else ""), paths)
        for overrides, text in (({"offset": 145}, "past the end"), ({"wall": "east", "offset": 109}, "past the end"),
                                ({"height": 97}, "taller")):
            with self.subTest(overrides=overrides):
                self.assertIn(text, self.errors(self.put(with_opening(**overrides)))[0]["message"])
        self.assertEqual(self.put(with_opening(offset=144)).status_code, 200)

    def test_overlapping_openings_rejected(self):
        data = {"rooms": [room_json()]}
        data["rooms"][0]["openings"].append({"id": str(uuid.uuid4()), "type": "window", "wall": "north", "offset": 47, "width": 30, "height": 40})
        self.assertEqual(self.errors(self.put(data)), [{"path": "rooms[0].openings[1]", "message": "Overlaps another opening on the north wall."}])
        data["rooms"][0]["openings"][1]["offset"] = 48
        self.assertEqual(self.put(data).status_code, 200)

    def test_duplicate_ids_rejected(self):
        a = room_json()
        b = room_json(id=a["id"])
        self.assertEqual(self.errors(self.put({"rooms": [a, b]})), [{"path": "rooms[1].id", "message": "Duplicate id."}])
        c = room_json(id=str(uuid.uuid4()))
        c["openings"][0]["id"] = a["openings"][0]["id"]
        self.assertIn("rooms[1].openings[0].id", [e["path"] for e in self.errors(self.put({"rooms": [a, c]}))])

    def test_shape_errors(self):
        for body in ("not json", "[]", '{"rooms": {}}', '{"rooms": [1]}', '{"rooms": [{"width": NaN}]}',
                     '{"rooms": [{"width": Infinity}]}', "[" * 5000):
            with self.subTest(body=body[:30]):
                self.assertEqual(self.put(body).status_code, 400)

    def test_limits(self):
        many = {"rooms": [room_json(openings=[]) for _ in range(geometry.MAX_ROOMS + 1)]}
        self.assertIn("At most", self.errors(self.put(many))[0]["message"])
        openings = [{"id": str(uuid.uuid4()), "type": "window", "wall": "north", "offset": i, "width": 1, "height": 1}
                    for i in range(geometry.MAX_OPENINGS_PER_ROOM + 1)]
        self.assertEqual(self.errors(self.put({"rooms": [room_json(width=180, openings=openings)]}))[0]["path"], "rooms[0].openings")
        big = json.dumps({"rooms": [room_json(name="x")], "padding": "x" * payload.MAX_PAYLOAD_BYTES})
        self.assertEqual(self.put(big).status_code, 413)
        self.assertEqual(self.put(json.dumps({"rooms": []}), CONTENT_LENGTH=str(payload.MAX_PAYLOAD_BYTES + 1)).status_code, 413)

    def test_invalid_put_leaves_existing_rooms(self):
        self.put({"rooms": [room_json(name="Keep me")]})
        self.assertEqual(self.put({"rooms": [room_json(), room_json(width=-1)]}).status_code, 400)
        self.assertEqual(list(Room.objects.values_list("name", flat=True)), ["Keep me"])

    def test_content_type_and_methods(self):
        self.assertEqual(self.client.put(self.url, json.dumps({"rooms": []}), content_type="text/plain").status_code, 415)
        self.assertEqual(self.client.post(self.url, {"rooms": "[]"}).status_code, 405)
        self.assertEqual(self.client.delete(self.url).status_code, 405)

    def test_authentication_and_ownership(self):
        self.put({"rooms": [room_json(name="Mine")]})
        anonymous = Client()
        self.assertEqual(anonymous.get(self.url).status_code, 401)
        self.assertEqual(self.put({"rooms": []}, client=anonymous).status_code, 401)
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.assertEqual(self.put({"rooms": []}).status_code, 404)
        self.assertEqual(self.client.get(reverse("measurements:api", args=[999999])).status_code, 404)
        self.assertEqual(Room.objects.get().name, "Mine")

    def test_csrf_required_for_writes(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.owner)
        self.assertEqual(client.get(self.url).status_code, 200)
        self.assertEqual(self.put({"rooms": [room_json()]}, client=client).status_code, 403)
        self.assertFalse(Room.objects.exists())
        client.get(reverse("measurements:index", args=[self.project.pk]))  # page sets the CSRF cookie
        token = client.cookies["csrftoken"].value
        self.assertEqual(self.put({"rooms": [room_json()]}, client=client, HTTP_X_CSRFTOKEN=token).status_code, 200)

    def test_response_is_private(self):
        self.assertIn("no-cache", self.client.get(self.url)["Cache-Control"])


@override_settings(SECURE_SSL_REDIRECT=False)
class EstimateIntegrationTests(TestCase):
    def setUp(self):
        users = get_user_model().objects
        self.owner = users.create_user(username="owner")
        self.other = users.create_user(username="other")
        self.project = Project.objects.create(owner=self.owner, title="Fictional house", tax_pct=D("10"))
        self.client.force_login(self.owner)
        self.kitchen = room_json()
        self.client.put(reverse("measurements:api", args=[self.project.pk]), json.dumps({"rooms": [self.kitchen]}), content_type="application/json")
        self.room = Room.objects.get()
        self.paint = PriceItem.objects.create(owner=self.owner, category="Paint", description="Paint walls", unit="sq ft",
                                              material=D("0.50"), labor=D("1.25"), source="Fictional quote")
        self.base = PriceItem.objects.create(owner=self.owner, category="Trim", description="Baseboard", unit="lin ft",
                                             material=D("2"), labor=D("1.5"), source="Fictional quote")
        self.foreign_item = PriceItem.objects.create(owner=self.other, category="X", description="Not mine", unit="sq ft", source="x")
        self.convert = reverse("measurements:line_new", args=[self.project.pk])
        self.sync = reverse("measurements:lines", args=[self.project.pk])

    def form(self, **overrides):
        data = {"room": self.room.pk, "quantity_kind": "wall_area_net_sq_ft", "item": self.paint.pk, "waste_pct": "10", "area": ""}
        data.update(overrides)
        return data

    def resize(self, width):
        self.kitchen["width"] = width
        self.client.put(reverse("measurements:api", args=[self.project.pk]), json.dumps({"rooms": [self.kitchen]}), content_type="application/json")

    def test_preview_does_not_create_lines(self):
        response = self.client.post(self.convert, self.form())
        self.assertContains(response, "453.200")  # 412 * 1.10
        self.assertContains(response, "$793.10")  # 453.2 * 1.75
        self.assertFalse(EstimateLine.objects.exists())
        # Even with the right expected quantity, nothing is created without explicit confirmation.
        for confirm in ({}, {"confirm": "no"}, {"confirm": "on"}):
            self.client.post(self.convert, self.form(expected_quantity="453.200", **confirm))
        self.assertFalse(EstimateLine.objects.exists())

    def test_confirm_creates_line_with_price_snapshot(self):
        response = self.client.post(self.convert, self.form(confirm="yes", expected_quantity="453.200"))
        self.assertRedirects(response, reverse("project_detail", args=[self.project.pk]))
        line = EstimateLine.objects.get()
        self.assertEqual((line.area, line.description, line.unit, line.quantity, line.unit_price, line.source),
                         ("Kitchen", "Paint walls", "sq ft", D("453.200"), D("1.75"), "Fictional quote"))
        link = MeasuredLine.objects.get()
        self.assertEqual((link.line, link.room_uid, link.quantity_kind, link.waste_pct), (line, self.room.uid, "wall_area_net_sq_ft", D("10")))
        self.assertEqual(self.project.totals(), {"subtotal": D("793.10"), "overhead": D("0.00"), "profit": D("0.00"),
                                                 "tax": D("79.31"), "total": D("872.41")})
        self.paint.labor = D("9")
        self.paint.save()
        self.assertEqual(EstimateLine.objects.get().unit_price, D("1.75"))

    def test_confirm_with_stale_preview_is_rejected(self):
        response = self.client.post(self.convert, self.form(confirm="yes", expected_quantity="400.000"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "changed since the preview")
        self.assertFalse(EstimateLine.objects.exists())

    def test_back_button_returns_to_form(self):
        response = self.client.post(self.convert, self.form(confirm="no"))
        self.assertTemplateUsed(response, "measurements/convert.html")
        self.assertFalse(EstimateLine.objects.exists())

    def test_conversion_validation(self):
        for overrides in ({"item": self.base.pk}, {"item": self.foreign_item.pk}, {"waste_pct": "100.01"},
                          {"waste_pct": "-1"}, {"quantity_kind": "volume"}):
            with self.subTest(overrides=overrides):
                response = self.client.post(self.convert, self.form(confirm="yes", **overrides))
                self.assertTemplateUsed(response, "measurements/convert.html")
        self.assertFalse(EstimateLine.objects.exists())
        self.client.post(self.convert, self.form(quantity_kind="baseboard_net_lin_ft", item=self.base.pk, waste_pct="0",
                                                 area="Kitchen trim", confirm="yes", expected_quantity="51.000"))
        self.assertEqual(EstimateLine.objects.get().amount, D("178.50"))  # 51 * 3.50

    def test_zero_quantity_cannot_be_added(self):
        self.kitchen.update(width=36, length=36, height=80, openings=[
            {"id": str(uuid.uuid4()), "type": "door", "wall": w, "offset": 0, "width": 36, "height": 80} for w in geometry.WALLS])
        self.resize(36)
        self.room = Room.objects.get()
        self.assertContains(self.client.post(self.convert, self.form(confirm="yes", expected_quantity="0.000")), "zero")
        self.assertFalse(EstimateLine.objects.exists())

    def test_other_users_cannot_convert(self):
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(self.convert, self.form(confirm="yes")).status_code, 404)
        foreign = Project.objects.create(owner=self.other, title="Theirs")
        response = self.client.post(reverse("measurements:line_new", args=[foreign.pk]), self.form(item=self.foreign_item.pk, confirm="yes"))
        self.assertEqual(response.status_code, 200)  # my room is not selectable in their project
        self.assertFalse(EstimateLine.objects.exists())

    def test_measurement_change_never_silently_updates_line(self):
        self.client.post(self.convert, self.form(confirm="yes", expected_quantity="453.200"))
        before = EstimateLine.objects.values().get()
        self.resize(240)  # 20 ft wide: net walls = (2*(240+144)*96 - 2880)/144 = 492; *1.1 = 541.2
        self.assertEqual(EstimateLine.objects.values().get(), before)
        page = self.client.get(self.sync)
        self.assertContains(page, "changed")
        self.assertContains(page, "541.200")
        self.assertContains(self.client.get(reverse("measurements:index", args=[self.project.pk])), "no longer match")
        # Posting without selecting anything changes nothing.
        self.client.post(self.sync, {})
        self.assertEqual(EstimateLine.objects.values().get(), before)
        # A stale expected value (measurements changed again after review) is skipped.
        link = MeasuredLine.objects.get()
        self.client.post(self.sync, {"update": link.pk, f"expected_{link.pk}": "500.000"})
        self.assertEqual(EstimateLine.objects.get().quantity, D("453.200"))
        # Explicit confirmation of the reviewed value updates only the quantity.
        self.client.post(self.sync, {"update": link.pk, f"expected_{link.pk}": "541.200"})
        line = EstimateLine.objects.get()
        self.assertEqual((line.quantity, line.unit_price, line.description), (D("541.200"), D("1.75"), "Paint walls"))
        self.assertContains(self.client.get(self.sync), "up to date")

    def test_waste_default_change_does_not_touch_lines(self):
        self.client.post(self.convert, self.form(confirm="yes", expected_quantity="453.200"))
        index = reverse("measurements:index", args=[self.project.pk])
        self.client.post(index, {"waste_pct": "15"})
        self.assertEqual(MeasurementSettings.objects.get().waste_pct, D("15"))
        self.assertEqual(EstimateLine.objects.get().quantity, D("453.200"))
        self.assertContains(self.client.get(self.sync), "up to date")  # link keeps its own waste %
        self.assertEqual(self.client.post(index, {"waste_pct": "101"}).status_code, 200)
        self.assertEqual(MeasurementSettings.objects.get().waste_pct, D("15"))

    def test_removed_room_keeps_line_and_cannot_update(self):
        self.client.post(self.convert, self.form(confirm="yes", expected_quantity="453.200"))
        self.client.put(reverse("measurements:api", args=[self.project.pk]), '{"rooms": []}', content_type="application/json")
        self.assertEqual(EstimateLine.objects.get().quantity, D("453.200"))
        self.assertContains(self.client.get(self.sync), "room removed")
        link = MeasuredLine.objects.get()
        self.client.post(self.sync, {"update": link.pk, f"expected_{link.pk}": "None"})
        self.assertEqual(EstimateLine.objects.get().quantity, D("453.200"))

    def test_unlink_and_line_delete(self):
        self.client.post(self.convert, self.form(confirm="yes", expected_quantity="453.200"))
        link = MeasuredLine.objects.get()
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(reverse("measurements:line_unlink", args=[self.project.pk, link.pk])).status_code, 404)
        self.client.force_login(self.owner)
        self.client.post(reverse("measurements:line_unlink", args=[self.project.pk, link.pk]))
        self.assertFalse(MeasuredLine.objects.exists())
        self.assertTrue(EstimateLine.objects.exists())
        self.client.post(self.convert, self.form(confirm="yes", expected_quantity="453.200"))
        line = MeasuredLine.objects.get().line
        self.client.post(reverse("line_delete", args=[self.project.pk, line.pk]))
        self.assertFalse(MeasuredLine.objects.exists())


@override_settings(SECURE_SSL_REDIRECT=False)
class ManualFormTests(TestCase):
    def setUp(self):
        users = get_user_model().objects
        self.owner = users.create_user(username="owner")
        self.other = users.create_user(username="other")
        self.project = Project.objects.create(owner=self.owner, title="Fictional house")
        self.new = reverse("measurements:room_new", args=[self.project.pk])
        self.client.force_login(self.owner)

    def data(self, openings=(), **room):
        data = {"name": "Bedroom", "width": "144", "length": "120", "height": "96",
                "openings-TOTAL_FORMS": str(len(openings)), "openings-INITIAL_FORMS": "0",
                "openings-MIN_NUM_FORMS": "0", "openings-MAX_NUM_FORMS": "40"}
        data.update(room)
        for i, opening in enumerate(openings):
            data.update({f"openings-{i}-{k}": v for k, v in opening.items()})
        return data

    def test_create_room_with_openings(self):
        response = self.client.post(self.new, self.data([
            {"kind": "door", "wall": "south", "offset": "10", "width": "32", "height": "80"},
            {"kind": "window", "wall": "east", "offset": "30", "width": "60", "height": "48"}]))
        self.assertRedirects(response, reverse("measurements:index", args=[self.project.pk]))
        room = Room.objects.get()
        self.assertEqual(room.openings.count(), 2)
        self.assertEqual(room.quantities()["wall_area_net_sq_ft"], D("314.222"))  # (50688 - 2560 - 2880) / 144
        page = self.client.get(reverse("measurements:index", args=[self.project.pk]))
        self.assertContains(page, "144 × 120 × 96")
        api = self.client.get(reverse("measurements:api", args=[self.project.pk])).json()
        self.assertEqual(api["rooms"][0]["openings"][0]["type"], "door")

    def test_manual_rooms_are_placed_side_by_side(self):
        self.client.post(self.new, self.data())
        self.client.post(self.new, self.data(name="Hall"))
        self.assertEqual([r.x for r in Room.objects.all()], [D("0"), D("168")])
        self.assertEqual([r.position for r in Room.objects.all()], [0, 1])

    def test_shared_validation_rejects_bad_openings(self):
        for openings, text in (
            ([{"kind": "door", "wall": "east", "offset": "100", "width": "36", "height": "80"}], "past the end"),
            ([{"kind": "door", "wall": "north", "offset": "0", "width": "36", "height": "80"},
              {"kind": "window", "wall": "north", "offset": "20", "width": "36", "height": "40"}], "Overlaps"),
            ([{"kind": "door", "wall": "north", "offset": "0", "width": "36", "height": "100"}], "taller"),
        ):
            with self.subTest(text=text):
                self.assertContains(self.client.post(self.new, self.data(openings)), text)
        for bad in ({"width": "0"}, {"height": "-96"}, {"length": "12001"}, {"name": ""}):
            with self.subTest(bad=bad):
                self.assertEqual(self.client.post(self.new, self.data(**bad)).status_code, 200)
        self.assertFalse(Room.objects.exists())

    def test_edit_and_delete_opening(self):
        self.client.post(self.new, self.data([{"kind": "door", "wall": "south", "offset": "10", "width": "32", "height": "80"}]))
        room = Room.objects.get()
        opening = room.openings.get()
        edit = reverse("measurements:room_edit", args=[self.project.pk, room.pk])
        self.assertContains(self.client.get(edit), "Bedroom")
        data = self.data([{"id": opening.pk, "room": room.pk, "kind": "door", "wall": "south", "offset": "10",
                           "width": "32", "height": "80", "DELETE": "on"}], width="150")
        data["openings-INITIAL_FORMS"] = "1"
        self.client.post(edit, data)
        room.refresh_from_db()
        self.assertEqual((room.width, room.openings.count()), (D("150"), 0))

    def test_delete_room_keeps_estimate_lines(self):
        self.client.post(self.new, self.data())
        room = Room.objects.get()
        line = EstimateLine.objects.create(project=self.project, description="Carpet", unit="sq ft", quantity=D("120"), unit_price=D("3"))
        MeasuredLine.objects.create(project=self.project, line=line, room_uid=room.uid, room_name=room.name,
                                    quantity_kind="floor_area_sq_ft", waste_pct=D("0"))
        self.client.post(reverse("measurements:room_delete", args=[self.project.pk, room.pk]))
        self.assertFalse(Room.objects.exists())
        self.assertEqual(EstimateLine.objects.get().quantity, D("120"))

    def test_ownership(self):
        self.client.post(self.new, self.data())
        room = Room.objects.get()
        self.client.force_login(self.other)
        for name, args in (("index", []), ("room_new", []), ("room_edit", [room.pk]), ("lines", []), ("line_new", [])):
            with self.subTest(name=name):
                self.assertEqual(self.client.get(reverse(f"measurements:{name}", args=[self.project.pk, *args])).status_code, 404)
        self.assertEqual(self.client.post(reverse("measurements:room_delete", args=[self.project.pk, room.pk])).status_code, 404)
        self.assertTrue(Room.objects.exists())
        self.client.logout()
        self.assertEqual(self.client.get(reverse("measurements:index", args=[self.project.pk])).status_code, 302)

    def test_project_page_links_to_measurements(self):
        self.assertContains(self.client.get(reverse("project_detail", args=[self.project.pk])),
                            reverse("measurements:index", args=[self.project.pk]))
