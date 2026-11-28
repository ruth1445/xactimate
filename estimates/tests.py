from decimal import Decimal as D
from django.contrib.auth import get_user_model
from django.test import TestCase, SimpleTestCase, override_settings
from django.urls import reverse
from .calculations import line_total, totals
from .models import Project, PriceItem, EstimateLine

class CalculationTests(SimpleTestCase):
    def test_round_half_up(self):
        self.assertEqual(line_total(D("0.5"), D("1.01")), D("0.51"))

    def test_totals(self):
        t = totals([(D("200"), D("1.25")), (D("10"), D("5"))], D("10"), D("10"), D("6"))
        self.assertEqual(t, {"subtotal": D("300.00"), "overhead": D("30.00"), "profit": D("30.00"), "tax": D("18.00"), "total": D("378.00")})

@override_settings(SECURE_SSL_REDIRECT=False)
class WorkflowTests(TestCase):
    def setUp(self):
        self.owner = get_user_model().objects.create_user(username="owner", password="Test-only-123456")
        self.other = get_user_model().objects.create_user(username="other", password="Test-only-123456")
        self.project = Project.objects.create(owner=self.owner, title="Test property")
        self.item = PriceItem.objects.create(owner=self.owner, category="Floor", description="Install flooring", unit="sq ft", material=D("2"), labor=D("3"), source="Fictional test quote")

    def test_login_required(self):
        for url in [reverse("dashboard"), reverse("prices"), reverse("project_detail", args=[self.project.pk]), reverse("project_pdf", args=[self.project.pk])]:
            self.assertEqual(self.client.get(url).status_code, 302)

    def test_other_owner_cannot_access(self):
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(reverse("project_detail", args=[self.project.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("project_pdf", args=[self.project.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("price_edit", args=[self.item.pk])).status_code, 404)
        other_project = Project.objects.create(owner=self.other, title="Other")
        response = self.client.post(reverse("line_catalogue", args=[other_project.pk]), {"item": self.item.pk, "quantity": "2", "area": ""})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(other_project.lines.exists())

    def test_catalogue_snapshot_and_pdf(self):
        self.client.force_login(self.owner)
        response = self.client.post(reverse("line_catalogue", args=[self.project.pk]), {"item": self.item.pk, "quantity": "10", "area": "Kitchen"})
        self.assertEqual(response.status_code, 302)
        self.item.material = D("9")
        self.item.save()
        self.assertEqual(self.project.lines.get().unit_price, D("5.00"))
        self.assertEqual(self.project.totals()["total"], D("50.00"))
        response = self.client.get(reverse("project_detail", args=[self.project.pk]))
        self.assertContains(response, "Install flooring")
        response = self.client.get(reverse("project_pdf", args=[self.project.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(b"".join(response.streaming_content).startswith(b"%PDF"))

    def test_create_project_and_custom_line(self):
        self.client.force_login(self.owner)
        response = self.client.post(reverse("project_new"), {"title": "New job", "status": "draft", "overhead_pct": "10", "profit_pct": "10", "tax_pct": "0"})
        self.assertEqual(response.status_code, 302)
        project = Project.objects.get(title="New job", owner=self.owner)
        payload = {"description": "Paint", "unit": "sq ft", "quantity": "-1", "unit_price": "2"}
        self.assertEqual(self.client.post(reverse("line_new", args=[project.pk]), payload).status_code, 200)
        self.assertFalse(project.lines.exists())
        payload["quantity"] = "100"
        self.assertEqual(self.client.post(reverse("line_new", args=[project.pk]), payload).status_code, 302)
        self.assertEqual(project.totals()["total"], D("240.00"))
        line = project.lines.get()
        self.assertEqual(self.client.get(reverse("line_delete", args=[project.pk, line.pk])).status_code, 405)
        self.assertEqual(self.client.post(reverse("line_delete", args=[project.pk, line.pk])).status_code, 302)
        self.assertFalse(project.lines.exists())

    def test_dashboard_and_prices(self):
        self.client.force_login(self.owner)
        self.assertContains(self.client.get(reverse("dashboard")), "Test property")
        self.assertContains(self.client.get(reverse("prices")), "Install flooring")
