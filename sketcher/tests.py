import json
import re
import uuid
from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from estimates.models import Project
from . import mock


def room(**extra):
    data = {"id": str(uuid.uuid4()), "name": "Kitchen", "x": 0, "y": 0, "width": 180, "length": 144, "height": 96,
            "openings": [{"id": str(uuid.uuid4()), "type": "door", "wall": "north", "offset": 12, "width": 36, "height": 80}]}
    data.update(extra)
    return data


@override_settings(SECURE_SSL_REDIRECT=False, DEBUG=True, SKETCHER_API_MODE="mock")
class SketcherBase(TestCase):
    def setUp(self):
        User = get_user_model()
        self.owner = User.objects.create_user(username="owner", password="Test-only-123456")
        self.other = User.objects.create_user(username="other", password="Test-only-123456")
        self.project = Project.objects.create(owner=self.owner, title="Fictional Elm Street house")
        self.editor_url = reverse("sketcher:editor", args=[self.project.pk])
        self.api_url = reverse("sketcher:mock_api", args=[self.project.pk])
        self.client.force_login(self.owner)

    def put(self, body, client=None, **extra):
        return (client or self.client).put(self.api_url, json.dumps(body), content_type="application/json", **extra)

    def config(self, response):
        match = re.search(r'<script id="sketcher-config" type="application/json">(.*?)</script>', response.content.decode(), re.S)
        return json.loads(match.group(1))


class EditorAccessTests(SketcherBase):
    def test_login_required(self):
        self.client.logout()
        response = self.client.get(self.editor_url)
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response["Location"])

    def test_non_owner_gets_404(self):
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(self.editor_url).status_code, 404)
        self.assertEqual(self.client.get(self.api_url).status_code, 404)
        self.assertEqual(self.put({"rooms": [room()]}).status_code, 404)

    def test_owner_sees_editor_with_mock_api_and_csrf_token(self):
        response = self.client.get(self.editor_url)
        self.assertEqual(response.status_code, 200)
        config = self.config(response)
        self.assertEqual(config["apiUrl"], self.api_url)
        self.assertEqual(config["mode"], "mock")
        self.assertTrue(config["csrfToken"])
        self.assertContains(response, "Development mock")
        self.assertContains(response, 'id="sk-canvas"')

    def test_project_page_links_to_editor(self):
        self.assertContains(self.client.get(reverse("project_detail", args=[self.project.pk])), self.editor_url)

    def test_title_is_escaped_in_config(self):
        self.project.title = "</script><script>alert(1)</script>"
        self.project.save()
        body = self.client.get(self.editor_url).content.decode()
        self.assertNotIn("<script>alert(1)", body)
        self.assertEqual(self.config(self.client.get(self.editor_url))["projectTitle"], self.project.title)

    def test_no_third_party_resources(self):
        body = self.client.get(self.editor_url).content.decode()
        self.assertNotRegex(body, r'(src|href)="(https?:)?//')
        self.assertNotIn("fetch(\"http", body)
        self.assertIn("/static/sketcher/editor.js", body)

    @override_settings(SKETCHER_API_MODE="measurements")
    def test_measurements_mode_points_at_shared_contract_url(self):
        config = self.config(self.client.get(self.editor_url))
        self.assertEqual(config["apiUrl"], f"/projects/{self.project.pk}/measurements/api/")
        self.assertEqual(config["mode"], "measurements")
        self.assertEqual(self.client.get(self.api_url).status_code, 404)  # mock disabled once the real API is chosen

    @override_settings(DEBUG=False)
    def test_mock_disabled_outside_debug(self):
        self.assertEqual(self.client.get(self.api_url).status_code, 404)
        response = self.client.get(self.editor_url)
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(self.config(response)["apiUrl"])

    @override_settings(DEBUG=False, SKETCHER_ALLOW_MOCK_API=True)
    def test_mock_can_be_explicitly_allowed(self):
        self.assertEqual(self.client.get(self.api_url).status_code, 200)


class MockApiTests(SketcherBase):
    def test_get_empty_plan(self):
        response = self.client.get(self.api_url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["rooms"], [])
        self.assertEqual(response.json()["quantities"], {})

    def test_put_round_trip_with_quantities(self):
        data = room()
        response = self.put({"rooms": [data]})
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertEqual(body["rooms"], [data])
        q = body["quantities"][data["id"]]
        self.assertEqual(q["floor_area_sqft"], 180.0)          # 180 x 144 in = 15 x 12 ft
        self.assertEqual(q["perimeter_lf"], 54.0)
        self.assertEqual(q["wall_area_sqft"], 432.0)            # 54 ft x 8 ft
        self.assertEqual(q["net_wall_area_sqft"], 412.0)        # minus a 3 x 6'8" door
        self.assertEqual(self.client.get(self.api_url).json()["rooms"], [data])

    def test_plans_are_per_project(self):
        self.put({"rooms": [room()]})
        other = Project.objects.create(owner=self.owner, title="Second fictional house")
        self.assertEqual(self.client.get(reverse("sketcher:mock_api", args=[other.pk])).json()["rooms"], [])

    def test_validation_errors(self):
        rid = str(uuid.uuid4())
        cases = {
            "not json": "{bad",
            "no rooms": {},
            "bad uuid": {"rooms": [room(id="kitchen")]},
            "blank name": {"rooms": [room(name="  ")]},
            "zero width": {"rooms": [room(width=0)]},
            "bool": {"rooms": [room(height=True)]},
            "string number": {"rooms": [room(x="12")]},
            "duplicate ids": {"rooms": [room(id=rid), room(id=rid)]},
            "opening off wall": {"rooms": [room(openings=[{"id": str(uuid.uuid4()), "type": "door", "wall": "north", "offset": 160, "width": 36, "height": 80}])]},
            "opening too tall": {"rooms": [room(openings=[{"id": str(uuid.uuid4()), "type": "window", "wall": "east", "offset": 0, "width": 36, "height": 100}])]},
            "bad wall": {"rooms": [room(openings=[{"id": str(uuid.uuid4()), "type": "door", "wall": "up", "offset": 0, "width": 36, "height": 80}])]},
            "bad type": {"rooms": [room(openings=[{"id": str(uuid.uuid4()), "type": "arch", "wall": "east", "offset": 0, "width": 36, "height": 80}])]},
        }
        for label, body in cases.items():
            with self.subTest(label):
                response = self.client.put(self.api_url, body if isinstance(body, str) else json.dumps(body), content_type="application/json")
                self.assertEqual(response.status_code, 400)
                self.assertTrue(response.json()["errors"])
        self.assertEqual(self.client.get(self.api_url).json()["rooms"], [])  # nothing stored

    def test_east_west_offsets_use_length(self):
        r = room(width=60, length=200, openings=[{"id": str(uuid.uuid4()), "type": "window", "wall": "west", "offset": 150, "width": 48, "height": 40}])
        self.assertEqual(self.put({"rooms": [r]}).status_code, 200)

    def test_post_not_allowed(self):
        self.assertEqual(self.client.post(self.api_url, "{}", content_type="application/json").status_code, 405)

    def test_csrf_enforced_on_put(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.owner)
        self.assertEqual(self.put({"rooms": []}, client=client).status_code, 403)
        page = client.get(self.editor_url)
        token = self.config(page)["csrfToken"]
        self.assertEqual(self.put({"rooms": [room()]}, client=client, HTTP_X_CSRFTOKEN=token).status_code, 200)

    def test_room_limit(self):
        errors = mock.validate({"rooms": [room() for _ in range(mock.MAX_ROOMS + 1)]})[1]
        self.assertTrue(errors)

    @override_settings(SKETCHER_API_MODE="measurements")
    def test_real_measurements_api_round_trip(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.owner)
        config = self.config(client.get(self.editor_url))
        data = room()
        result = client.put(config["apiUrl"], json.dumps({"rooms": [data]}), content_type="application/json", HTTP_X_CSRFTOKEN=config["csrfToken"])
        self.assertEqual(result.status_code, 200, result.content)
        self.assertEqual(result.json()["quantities"][data["id"]]["floor_area_sq_ft"], 180)
        self.assertEqual(client.get(config["apiUrl"]).json()["rooms"][0]["id"], data["id"])
