import csv
import os
import re
import shutil
import tempfile
from decimal import Decimal as D
from io import BytesIO, StringIO
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image
from estimates.models import EstimateLine, PriceItem, Project
from estimates.pdf import make_pdf
from photos.models import ProjectPhoto
from revisions.services import create_revision
from .csv_export import export_csv, safe_cell
from .data import NO_CATEGORY, NO_ROOM, from_project, from_revision, group_lines
from .models import CompanyProfile
from .pdf import build_report_pdf

def png(size=(120, 40), mode="RGBA", color=(20, 90, 80, 255)):
    out = BytesIO()
    Image.new(mode, size, color).save(out, "PNG")
    return out.getvalue()

def page_count(pdf):
    return len(re.findall(rb"/Type /Page\b", pdf))

class ReportBase(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.tmp = tempfile.mkdtemp()
        cls.override = override_settings(PRIVATE_FILES_ROOT=cls.tmp, SECURE_SSL_REDIRECT=False)
        cls.override.enable()

    @classmethod
    def tearDownClass(cls):
        cls.override.disable()
        shutil.rmtree(cls.tmp, ignore_errors=True)
        super().tearDownClass()

    def setUp(self):
        User = get_user_model()
        self.owner = User.objects.create_user(username="owner", password="Test-only-123456")
        self.other = User.objects.create_user(username="other", password="Test-only-123456")
        self.project = Project.objects.create(owner=self.owner, title="Fictional Birch Lane", customer="Test Customer",
            overhead_pct=D("10"), profit_pct=D("10"), tax_pct=D("5"))
        PriceItem.objects.create(owner=self.owner, category="Drywall", description="Hang drywall", unit="sq ft",
            material=D("0.50"), labor=D("1.40"), source="Own quote", region="North")
        self.add("Kitchen", "Hang drywall", "10", "1.90", source="Own quote", region="North")
        self.add("Kitchen", "Custom cabinet repair", "1", "250.00")
        self.add("Bedroom", "Hang drywall", "3.333", "1.90", source="Own quote", region="North")
        self.add("", "Dumpster", "1", "400.00")
        self.client.force_login(self.owner)

    def add(self, area, description, quantity, price, **extra):
        return EstimateLine.objects.create(project=self.project, area=area, description=description, unit="sq ft",
            quantity=D(quantity), unit_price=D(price), **extra)

class GroupingTests(ReportBase):
    def test_room_then_category_groups_and_subtotals_reconcile(self):
        report = from_project(self.project)
        mode, groups = group_lines(report, "room_category")
        self.assertEqual(mode, "room_category")
        self.assertEqual([g.name for g in groups], ["Kitchen", "Bedroom", NO_ROOM])
        self.assertEqual([s.name for s in groups[0].subgroups], ["Drywall", NO_CATEGORY])
        self.assertEqual(groups[0].subtotal, D("269.00"))
        self.assertEqual(groups[1].subtotal, D("6.33"))  # 3.333 * 1.90 = 6.3327 -> 6.33 (existing rounding rule)
        # Group subtotals add up to the existing engine's direct-cost subtotal exactly.
        self.assertEqual(sum(g.subtotal for g in groups), self.project.totals()["subtotal"])
        self.assertEqual(report.totals, self.project.totals())

    def test_category_grouping_falls_back_without_category_data(self):
        PriceItem.objects.all().delete()
        mode, groups = group_lines(from_project(self.project), "room_category")
        self.assertEqual(mode, "room")
        self.assertTrue(all(not g.subgroups for g in groups))
        self.assertEqual(group_lines(from_project(self.project), "category")[0], "none")

    def test_room_names_group_case_insensitively(self):
        self.add("kitchen ", "Paint", "1", "10.00")
        _, groups = group_lines(from_project(self.project), "room")
        self.assertEqual(len(groups[0].lines), 3)

    def test_ambiguous_catalogue_match_is_uncategorised(self):
        PriceItem.objects.create(owner=self.owner, category="Walls", description="Hang drywall", unit="sq ft",
            labor=D("1"), source="Own quote", region="North")
        self.assertFalse(from_project(self.project).has_categories)

    def test_other_users_catalogue_not_used_for_categories(self):
        PriceItem.objects.filter(owner=self.owner).update(owner=self.other)
        self.assertFalse(from_project(self.project).has_categories)

class RevisionReportTests(ReportBase):
    def test_revision_report_uses_stored_historical_prices(self):
        rev = create_revision(self.project, self.owner)
        stored_total = rev.total
        EstimateLine.objects.filter(project=self.project).update(unit_price=D("999.00"))
        report = from_revision(rev)
        self.assertEqual(report.totals["total"], stored_total)
        self.assertEqual([l.unit_price for l in report.lines], [D("1.90"), D("250.00"), D("1.90"), D("400.00")])
        self.assertNotEqual(from_project(self.project).totals["total"], stored_total)
        csv_text = self.client.get(reverse("reporting:csv", args=[self.project.pk]), {"version": rev.number, "grouping": "room"}).content.decode()
        self.assertIn(str(stored_total), csv_text)
        self.assertNotIn("999.00", csv_text)

class PDFTests(ReportBase):
    def test_pdf_has_cover_summary_items_and_page_numbers(self):
        CompanyProfile.objects.create(owner=self.owner, company_name="Example Restoration", phone="555-0100",
            report_footer="Fictional terms.")
        pdf = build_report_pdf(from_project(self.project), self.owner.company_profile, compress=False).getvalue()
        self.assertTrue(pdf.startswith(b"%PDF"))
        pages = page_count(pdf)
        self.assertGreaterEqual(pages, 3)  # cover, summary, itemized
        for n in range(1, pages + 1):
            self.assertIn(f"Page {n} of {pages}".encode(), pdf)
        for text in (b"REPAIR ESTIMATE", b"Estimate summary", b"Itemized costs", b"Cost by room",
                     b"Cost by repair category", b"Example Restoration", b"Fictional terms.", b"$844.16"):
            self.assertIn(text, pdf)

    def test_many_lines_span_multiple_numbered_pages(self):
        for i in range(120):
            self.add(f"Room {i % 5}", f"Fictional item {i}", "1", "1.00")
        pdf = build_report_pdf(from_project(self.project), compress=False).getvalue()
        pages = page_count(pdf)
        self.assertGreater(pages, 5)
        self.assertIn(f"Page {pages} of {pages}".encode(), pdf)

    def test_user_text_is_escaped(self):
        self.project.title = "<b>Bold & </para> attempt"
        self.project.save()
        self.add("<font>", "<img src='x'/> line", "1", "1.00")
        pdf = build_report_pdf(from_project(self.project), compress=False).getvalue()
        self.assertTrue(pdf.startswith(b"%PDF"))

    def test_empty_estimate(self):
        self.project.lines.all().delete()
        pdf = build_report_pdf(from_project(self.project), compress=False).getvalue()
        self.assertIn(b"No line items", pdf)

    def test_pdf_view_with_logo_and_photo_appendix(self):
        self.client.post(reverse("reporting:branding"), {"company_name": "Example Co",
            "logo_upload": SimpleUploadedFile("logo.png", png(), "image/png")})
        self.client.post(reverse("photo_list", args=[self.project.pk]), {"image": SimpleUploadedFile("p.png", png((80, 60), "RGB", (1, 2, 3)), "image/png"),
            "caption": "Fictional", "room": "Kitchen", "include_in_report": "on"})
        self.assertEqual(ProjectPhoto.objects.count(), 1)
        resp = self.client.get(reverse("reporting:pdf", args=[self.project.pk]), {"version": "current",
            "grouping": "room", "include_photos": "on", "show_sources": "on"})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp["Content-Type"], "application/pdf")
        self.assertIn("attachment;", resp["Content-Disposition"])
        pdf = b"".join(resp.streaming_content)
        self.assertGreaterEqual(len(re.findall(rb"/Subtype /Image", pdf)), 2)  # logo + photo
        without = b"".join(self.client.get(reverse("reporting:pdf", args=[self.project.pk]),
            {"version": "current", "grouping": "room"}).streaming_content)
        self.assertLess(page_count(without), page_count(pdf))

    def test_photo_appendix_rejected_for_revision(self):
        rev = create_revision(self.project, self.owner)
        resp = self.client.get(reverse("reporting:pdf", args=[self.project.pk]), {"version": rev.number,
            "grouping": "room", "include_photos": "on"})
        self.assertEqual(resp.status_code, 400)

    def test_revision_pdf_view(self):
        rev = create_revision(self.project, self.owner)
        resp = self.client.get(reverse("reporting:pdf", args=[self.project.pk]), {"version": rev.number, "grouping": "room_category"})
        self.assertEqual(resp.status_code, 200)
        self.assertIn(f"rev{rev.number}", resp["Content-Disposition"])

    def test_options_page_and_project_link(self):
        rev = create_revision(self.project, self.owner)
        resp = self.client.get(reverse("reporting:options", args=[self.project.pk]))
        self.assertContains(resp, f"Revision {rev.number}")
        self.assertContains(resp, "No company profile yet")
        self.assertContains(self.client.get(reverse("project_detail", args=[self.project.pk])),
                            reverse("reporting:options", args=[self.project.pk]))

    def test_invalid_options(self):
        url = reverse("reporting:pdf", args=[self.project.pk])
        self.assertEqual(self.client.get(url, {"version": "99", "grouping": "room"}).status_code, 400)
        self.assertEqual(self.client.get(url, {"version": "current", "grouping": "bogus"}).status_code, 400)

    def test_existing_standard_and_revision_pdfs_still_work(self):
        self.assertTrue(make_pdf(self.project).getvalue().startswith(b"%PDF"))
        resp = self.client.get(reverse("project_pdf", args=[self.project.pk]))
        self.assertEqual(resp.status_code, 200)
        rev = create_revision(self.project, self.owner)
        resp = self.client.get(reverse("revision_pdf", args=[self.project.pk, rev.number]))
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(b"".join(resp.streaming_content).startswith(b"%PDF"))

class CSVExportTests(ReportBase):
    def rows(self, **params):
        params.setdefault("version", "current")
        params.setdefault("grouping", "room")
        resp = self.client.get(reverse("reporting:csv", args=[self.project.pk]), params)
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp["Content-Type"].startswith("text/csv"))
        text = resp.content.decode("utf-8")
        self.assertTrue(text.startswith("﻿"))
        return list(csv.reader(StringIO(text.lstrip("﻿"))))

    def test_items_and_totals(self):
        rows = self.rows()
        items = [r for r in rows if r[0] == "item"]
        self.assertEqual(len(items), 4)
        self.assertEqual(items[0][2:9], ["Kitchen", "Drywall", "Hang drywall", "sq ft", "10.000", "1.90", "19.00"])
        totals = {r[4]: r[8] for r in rows if r[0] == "total"}
        t = self.project.totals()
        self.assertEqual(totals["Direct costs"], str(t["subtotal"]))
        self.assertEqual(totals["Estimated total"], str(t["total"]))

    def test_formula_injection_neutralised(self):
        payloads = ["=HYPERLINK(\"http://example.invalid\",\"x\")", "+1+1", "-2+3", "@SUM(A1)", "\t=1", " =1", "＝1"]
        for i, p in enumerate(payloads):
            self.add(p[:80], p, "1", "1.00", source=p, region=p[:80])
        self.project.title = "=cmd|' /C calc'!A0"
        self.project.save()
        rows = self.rows()
        cells = [c for r in rows for c in r]
        for c in cells:
            if c:
                self.assertFalse(c[0] in "=+-@\t\r＝", f"Unsafe cell: {c!r}")
        self.assertIn("'=HYPERLINK(\"http://example.invalid\",\"x\")", cells)
        self.assertIn("' =1", cells)

    def test_safe_cell_unit(self):
        self.assertEqual(safe_cell("=1+1"), "'=1+1")
        self.assertEqual(safe_cell("Drywall"), "Drywall")
        self.assertEqual(safe_cell(D("12.50")), "12.50")
        self.assertEqual(safe_cell(None), "")
        self.assertEqual(safe_cell("-"), "'-")

    def test_export_function_matches_view(self):
        self.assertIn("Hang drywall", export_csv(from_project(self.project)))

class AuthorizationTests(ReportBase):
    def test_anonymous_redirected(self):
        self.client.logout()
        for name in ("reporting:options", "reporting:pdf", "reporting:csv"):
            resp = self.client.get(reverse(name, args=[self.project.pk]))
            self.assertEqual(resp.status_code, 302)
            self.assertIn(reverse("login"), resp["Location"])
        for name in ("reporting:branding", "reporting:logo"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 302)

    def test_other_user_cannot_access_project_reports(self):
        self.client.force_login(self.other)
        for name in ("reporting:options", "reporting:pdf", "reporting:csv"):
            self.assertEqual(self.client.get(reverse(name, args=[self.project.pk]), {"version": "current", "grouping": "room"}).status_code, 404)

    def test_revision_from_other_project_not_reachable(self):
        mine = Project.objects.create(owner=self.other, title="Other's project")
        rev = create_revision(self.project, self.owner)
        self.client.force_login(self.other)
        resp = self.client.get(reverse("reporting:pdf", args=[mine.pk]), {"version": rev.number, "grouping": "room"})
        self.assertEqual(resp.status_code, 400)  # not offered as a choice for this project

    def test_logo_private_to_owner(self):
        self.client.post(reverse("reporting:branding"), {"company_name": "Example Co",
            "logo_upload": SimpleUploadedFile("logo.png", png(), "image/png")})
        self.assertEqual(self.client.get(reverse("reporting:logo")).status_code, 200)
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(reverse("reporting:logo")).status_code, 404)
        # Other user's report never includes the owner's branding.
        other_project = Project.objects.create(owner=self.other, title="Other")
        pdf = b"".join(self.client.get(reverse("reporting:pdf", args=[other_project.pk]),
            {"version": "current", "grouping": "room"}).streaming_content)
        self.assertNotIn(b"Example Co", pdf)

class BrandingTests(ReportBase):
    def test_save_profile_and_replace_logo(self):
        url = reverse("reporting:branding")
        self.assertEqual(self.client.get(url).status_code, 200)
        resp = self.client.post(url, {"company_name": "Example Co", "email": "office@example.com",
            "logo_upload": SimpleUploadedFile("logo.png", png((2000, 500)), "image/png")})
        self.assertEqual(resp.status_code, 302)
        profile = CompanyProfile.objects.get(owner=self.owner)
        self.assertLessEqual(max(profile.logo_width, profile.logo_height), 800)
        first = os.path.join(self.tmp, profile.logo)
        self.assertTrue(os.path.exists(first))
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(url, {"company_name": "Example Co", "logo_upload": SimpleUploadedFile("l.jpg", self._jpeg(), "image/jpeg")})
        profile.refresh_from_db()
        self.assertEqual(profile.logo_content_type, "image/jpeg")
        self.assertFalse(os.path.exists(first))
        second = os.path.join(self.tmp, profile.logo)
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(url, {"company_name": "Example Co", "remove_logo": "on"})
        profile.refresh_from_db()
        self.assertEqual(profile.logo, "")
        self.assertFalse(os.path.exists(second))

    def _jpeg(self):
        out = BytesIO()
        Image.new("RGB", (50, 50), (9, 9, 9)).save(out, "JPEG")
        return out.getvalue()

    def test_invalid_logo_rejected(self):
        resp = self.client.post(reverse("reporting:branding"), {"company_name": "Example Co",
            "logo_upload": SimpleUploadedFile("logo.png", b"<svg onload=alert(1)>", "image/png")})
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(CompanyProfile.objects.exists())
        resp = self.client.post(reverse("reporting:branding"), {"company_name": "Example Co",
            "logo_upload": SimpleUploadedFile("logo.png", b"x" * (2 * 1024 * 1024 + 1), "image/png")})
        self.assertContains(resp, "too large")

    def test_company_name_required(self):
        self.assertEqual(self.client.post(reverse("reporting:branding"), {"company_name": ""}).status_code, 200)
        self.assertFalse(CompanyProfile.objects.exists())

    def test_user_deletion_removes_logo_file(self):
        self.client.post(reverse("reporting:branding"), {"company_name": "Example Co",
            "logo_upload": SimpleUploadedFile("logo.png", png(), "image/png")})
        path = os.path.join(self.tmp, CompanyProfile.objects.get().logo)
        with self.captureOnCommitCallbacks(execute=True):
            self.owner.delete()
        self.assertFalse(os.path.exists(path))
