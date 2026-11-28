from decimal import Decimal as D
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from estimates.models import Project, PriceItem, EstimateLine
from .models import WorkTemplate, TemplateLine

def url(name, *args):
    return reverse("work_templates:" + name, args=args)

@override_settings(SECURE_SSL_REDIRECT=False)
class TemplateTests(TestCase):
    def setUp(self):
        self.owner = get_user_model().objects.create_user(username="owner")
        self.other = get_user_model().objects.create_user(username="other")
        self.project = Project.objects.create(owner=self.owner, title="Fictional kitchen", customer="Example customer", overhead_pct=D("10"))
        self.foreign = Project.objects.create(owner=self.other, title="Other project")
        self.template = WorkTemplate.objects.create(owner=self.owner, name="Flooring")
        self.item = PriceItem.objects.create(owner=self.owner, category="Floor", description="Install flooring", unit="sq ft", material=D("2"), labor=D("3"), source="Fictional test quote")

    def test_access(self):
        self.assertEqual(self.client.get(url("index")).status_code, 302)
        self.client.force_login(self.other)
        for name in ("detail", "edit", "apply", "catalogue", "line_new"):
            self.assertEqual(self.client.get(url(name, self.template.pk)).status_code, 404)
        self.assertEqual(self.client.post(url("delete", self.template.pk)).status_code, 404)

    def test_new_template_and_catalogue_snapshot(self):
        self.client.force_login(self.owner)
        self.assertEqual(self.client.post(url("new"), {"name": "Drywall"}).status_code, 302)
        self.assertTrue(WorkTemplate.objects.filter(owner=self.owner, name="Drywall").exists())
        response = self.client.post(url("catalogue", self.template.pk), {"item": self.item.pk, "quantity": "10", "area": "Room"})
        self.assertEqual(response.status_code, 302)
        self.item.material = D("9")
        self.item.save()
        line = self.template.lines.get()
        self.assertEqual(line.unit_price, D("5.00"))
        self.assertContains(self.client.get(url("detail", self.template.pk)), "Install flooring")
        self.assertEqual(self.client.post(url("apply", self.template.pk), {"project": self.project.pk, "confirm": "on"}).status_code, 302)
        self.assertEqual(self.project.totals()["total"], D("55.00"))
        line.unit_price = D("7")
        line.save()
        self.assertEqual(self.project.lines.get().unit_price, D("5.00"))
        self.client.post(url("delete", self.template.pk))
        self.assertEqual(self.project.lines.count(), 1)

    def test_save_from_project(self):
        EstimateLine.objects.create(project=self.project, area="Room", description="Paint", unit="sq ft", quantity=D("25"), unit_price=D("2"))
        self.client.force_login(self.owner)
        self.assertEqual(self.client.post(url("from_project"), {"name": "Paint room", "project": self.project.pk}).status_code, 302)
        template = WorkTemplate.objects.get(name="Paint room")
        self.assertEqual(template.lines.get().amount, D("50.00"))
        self.assertNotContains(self.client.get(url("detail", template.pk)), "Example customer")
        self.assertEqual(self.client.post(url("from_project"), {"name": "Forbidden", "project": self.foreign.pk}).status_code, 200)
        self.assertFalse(WorkTemplate.objects.filter(name="Forbidden").exists())

    def test_apply_restrictions(self):
        self.client.force_login(self.owner)
        TemplateLine.objects.create(template=self.template, description="Paint", unit="sq ft", quantity=D("1"), unit_price=D("2"))
        for payload in ({"project": self.foreign.pk, "confirm": "on"}, {"project": self.project.pk}):
            self.assertEqual(self.client.post(url("apply", self.template.pk), payload).status_code, 200)
        self.project.status = "complete"
        self.project.save()
        self.assertEqual(self.client.post(url("apply", self.template.pk), {"project": self.project.pk, "confirm": "on"}).status_code, 200)
        self.assertFalse(self.project.lines.exists())
        self.assertFalse(self.foreign.lines.exists())

    def test_edit_delete_and_validation(self):
        self.client.force_login(self.owner)
        payload = {"description": "Paint", "unit": "sq ft", "quantity": "-1", "unit_price": "2"}
        self.assertEqual(self.client.post(url("line_new", self.template.pk), payload).status_code, 200)
        self.assertFalse(self.template.lines.exists())
        payload["quantity"] = "10"
        self.assertEqual(self.client.post(url("line_new", self.template.pk), payload).status_code, 302)
        line = self.template.lines.get()
        payload["quantity"] = "20"
        self.assertEqual(self.client.post(url("line_edit", self.template.pk, line.pk), payload).status_code, 302)
        line.refresh_from_db()
        self.assertEqual(line.amount, D("40.00"))
        self.assertEqual(self.client.get(url("line_delete", self.template.pk, line.pk)).status_code, 405)
        self.assertEqual(self.client.post(url("line_delete", self.template.pk, line.pk)).status_code, 302)
        self.assertFalse(self.template.lines.exists())
