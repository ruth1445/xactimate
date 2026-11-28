from decimal import Decimal as D
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.urls import reverse
from estimates.models import EstimateLine, PriceItem, Project
from .models import ImmutableError, ProjectRevision, RevisionLine
from .services import compare, create_revision, snapshot_of_project, snapshot_of_revision

@override_settings(SECURE_SSL_REDIRECT=False)
class RevisionTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.owner = User.objects.create_user(username="owner", password="Test-only-123456")
        self.other = User.objects.create_user(username="other", password="Test-only-123456")
        self.project = Project.objects.create(owner=self.owner, title="Fictional Elm Road", customer="Test Customer",
            overhead_pct=D("10"), profit_pct=D("10"), tax_pct=D("5"))
        self.item = PriceItem.objects.create(owner=self.owner, category="Floor", description="Flooring", unit="sq ft",
            material=D("2"), labor=D("3"), source="Fictional quote")
        self.line = EstimateLine.objects.create(project=self.project, area="Kitchen", description="Flooring", unit="sq ft",
            quantity=D("10"), unit_price=D("5"), source="Fictional quote")
        self.client.force_login(self.owner)

    def save_rev(self, notes=""):
        return self.client.post(reverse("revision_create", args=[self.project.pk]), {"notes": notes})

    def test_create_numbers_and_snapshot(self):
        self.assertEqual(self.save_rev("first").status_code, 302)
        self.save_rev("second")
        r1, r2 = ProjectRevision.objects.order_by("number")
        self.assertEqual((r1.number, r2.number, r1.notes), (1, 2, "first"))
        self.assertEqual((r1.subtotal, r1.overhead, r1.profit, r1.tax, r1.total), (D("50.00"), D("5.00"), D("5.00"), D("2.50"), D("62.50")))
        self.assertEqual(r1.total, self.project.totals()["total"])
        line = r1.lines.get()
        self.assertEqual((line.area, line.quantity, line.unit_price, line.amount), ("Kitchen", D("10"), D("5.00"), D("50.00")))
        self.assertIsNotNone(r1.created_at)

    def test_numbers_independent_per_project(self):
        p2 = Project.objects.create(owner=self.owner, title="Another")
        create_revision(self.project, self.owner); create_revision(p2, self.owner)
        self.assertEqual(p2.revisions.get().number, 1)

    def test_duplicate_number_blocked_by_db(self):
        create_revision(self.project, self.owner)
        with self.assertRaises(IntegrityError), transaction.atomic():
            ProjectRevision.objects.create(project=self.project, number=1, title="x", status="draft",
                overhead_pct=0, profit_pct=0, tax_pct=0, subtotal=0, overhead=0, profit=0, tax=0, total=0)

    def test_history_unaffected_by_later_changes(self):
        rev = create_revision(self.project, self.owner, "baseline")
        # catalogue price change
        self.item.material = D("99"); self.item.save()
        # live estimate edits
        self.line.quantity = D("20"); self.line.unit_price = D("7"); self.line.description = "Changed"; self.line.save()
        self.project.title = "Renamed"; self.project.overhead_pct = D("0"); self.project.save()
        EstimateLine.objects.create(project=self.project, description="Extra", unit="job", quantity=1, unit_price=D("100"))
        rev = ProjectRevision.objects.get(pk=rev.pk)
        self.assertEqual((rev.title, rev.overhead_pct, rev.total), ("Fictional Elm Road", D("10.00"), D("62.50")))
        line = rev.lines.get()
        self.assertEqual((line.description, line.quantity, line.unit_price), ("Flooring", D("10.000"), D("5.00")))
        self.assertContains(self.client.get(reverse("revision_detail", args=[self.project.pk, 1])), "Fictional Elm Road")

    def test_deleting_live_line_keeps_revision_lines(self):
        rev = create_revision(self.project, self.owner)
        self.line.delete()
        self.assertEqual(rev.lines.count(), 1)

    def test_models_are_immutable(self):
        rev = create_revision(self.project, self.owner)
        line = rev.lines.get()
        rev.notes = "tamper"
        with self.assertRaises(ImmutableError): rev.save()
        with self.assertRaises(ImmutableError): rev.delete()
        line.quantity = D("1")
        with self.assertRaises(ImmutableError): line.save()
        with self.assertRaises(ImmutableError): line.delete()
        with self.assertRaises(ImmutableError): ProjectRevision.objects.update(total=0)
        with self.assertRaises(ImmutableError): RevisionLine.objects.filter(pk=line.pk).update(quantity=1)
        with self.assertRaises(ImmutableError): ProjectRevision.objects.all().delete()
        self.assertEqual(ProjectRevision.objects.get().notes, "")

    def test_revisions_deleted_with_project(self):
        create_revision(self.project, self.owner)
        self.project.delete()
        self.assertFalse(ProjectRevision.objects.exists() or RevisionLine.objects.exists())

    def test_views_and_no_edit_routes(self):
        self.save_rev("x")
        for name, args in [("revision_list", [self.project.pk]), ("revision_detail", [self.project.pk, 1])]:
            self.assertEqual(self.client.get(reverse(name, args=args)).status_code, 200)
        self.assertEqual(self.client.get(reverse("revision_create", args=[self.project.pk])).status_code, 405)
        self.assertEqual(self.client.post(reverse("revision_detail", args=[self.project.pk, 1]), {"notes": "t"}).status_code, 200)
        self.assertEqual(ProjectRevision.objects.get().notes, "x")

    def test_notes_validation(self):
        self.assertEqual(self.save_rev("n" * 501).status_code, 400)
        self.assertFalse(ProjectRevision.objects.exists())

    def test_revision_pdf_uses_snapshot(self):
        create_revision(self.project, self.owner)
        self.project.title = "Renamed afterwards"; self.project.save()
        r = self.client.get(reverse("revision_pdf", args=[self.project.pk, 1]))
        self.assertEqual(r.status_code, 200)
        self.assertIn("attachment", r["Content-Disposition"])
        self.assertTrue(b"".join(r.streaming_content).startswith(b"%PDF"))
        from .services import RevisionReport
        from estimates.pdf import make_pdf
        make_pdf(RevisionReport(ProjectRevision.objects.get()))  # smoke: no exception

    def test_compare(self):
        r1 = create_revision(self.project, self.owner)
        self.line.quantity = D("12"); self.line.save()
        EstimateLine.objects.create(project=self.project, area="Hall", description="Paint", unit="sq ft", quantity=D("4"), unit_price=D("2"))
        self.project.tax_pct = D("6"); self.project.save()
        r2 = create_revision(self.project, self.owner)
        diff = compare(snapshot_of_revision(r1), snapshot_of_revision(r2))
        self.assertEqual([x["status"] for x in diff["lines"]], ["changed", "added"])
        self.assertTrue(diff["any_change"])
        self.assertEqual([x["field"] for x in diff["rates"] if x["changed"]], ["tax_pct"])
        same = compare(snapshot_of_revision(r2), snapshot_of_project(self.project))
        self.assertFalse(same["any_change"])
        removed = compare(snapshot_of_revision(r2), snapshot_of_revision(r1))
        self.assertEqual({x["status"] for x in removed["lines"]}, {"changed", "removed"})
        url = reverse("revision_compare", args=[self.project.pk])
        self.assertContains(self.client.get(url, {"a": 1, "b": 2}), "Added")
        self.assertContains(self.client.get(url, {"a": 1}), "Current estimate")
        self.assertEqual(self.client.get(url, {"a": 99}).status_code, 404)
        self.assertEqual(self.client.get(url, {"a": "abc"}).status_code, 404)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(ProjectRevision.objects.count(), 2)

    def test_authorization(self):
        create_revision(self.project, self.owner)
        mine = Project.objects.create(owner=self.other, title="Theirs")
        create_revision(mine, self.other)
        self.client.force_login(self.other)
        pk = self.project.pk
        for name, args in [("revision_list", [pk]), ("revision_detail", [pk, 1]), ("revision_pdf", [pk, 1])]:
            self.assertEqual(self.client.get(reverse(name, args=args)).status_code, 404, name)
        self.assertEqual(self.client.get(reverse("revision_compare", args=[pk]), {"a": 1}).status_code, 404)
        self.assertEqual(self.client.post(reverse("revision_create", args=[pk]), {"notes": "x"}).status_code, 404)
        # cannot reach own revision through someone else's project id, nor mix projects in compare
        self.assertEqual(self.client.get(reverse("revision_compare", args=[mine.pk]), {"a": 1, "b": 1}).status_code, 200)
        self.assertEqual(self.project.revisions.count(), 1)
        self.client.logout()
        for name, args in [("revision_list", [pk]), ("revision_detail", [pk, 1]), ("revision_pdf", [pk, 1]), ("revision_compare", [pk])]:
            self.assertEqual(self.client.get(reverse(name, args=args)).status_code, 302, name)
        self.assertEqual(self.client.post(reverse("revision_create", args=[pk])).status_code, 302)
