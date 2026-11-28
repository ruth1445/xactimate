from datetime import timedelta
from decimal import Decimal as D
from unittest import mock
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from estimates.models import EstimateLine, PriceItem, Project
from revisions.services import create_revision
from .models import ImportedPrice, PriceImport
from .parsing import CSVFileError, MAX_ROWS, parse_text, sample_csv
from .services import ImportBlocked, apply_import

HEADER = "category,description,unit,material,labor,equipment,source,region\n"
GOOD = HEADER + ("Drywall,Fictional hang drywall,sq ft,0.50,1.40,0,Own quote,North\n"
                 "Painting,Fictional wall paint,SQ FT,$0.30,0.85,,Own quote,\n")

def csv_file(text, name="prices.csv", encoding="utf-8"):
    return SimpleUploadedFile(name, text.encode(encoding), content_type="text/csv")

@override_settings(SECURE_SSL_REDIRECT=False)
class ImportBase(TestCase):
    def setUp(self):
        User = get_user_model()
        self.owner = User.objects.create_user(username="owner", password="Test-only-123456")
        self.other = User.objects.create_user(username="other", password="Test-only-123456")
        self.client.force_login(self.owner)

    def upload(self, text, ack=True, **kw):
        data = {"file": csv_file(text, **kw)}
        if ack:
            data["acknowledge"] = "on"
        return self.client.post(reverse("price_imports:upload"), data)

    def pending(self, text=GOOD):
        resp = self.upload(text)
        self.assertEqual(resp.status_code, 302, getattr(resp, "content", b"")[:2000])
        return PriceImport.objects.latest("pk")

    def confirm(self, imp, mode=None):
        return self.client.post(reverse("price_imports:confirm", args=[imp.pk]), {"duplicate_mode": mode} if mode else {})

class ParsingTests(TestCase):
    def test_valid_rows_normalised(self):
        rows, errors = parse_text(GOOD)
        self.assertEqual(errors, [])
        self.assertEqual(rows[1]["unit"], "sq ft")
        self.assertEqual((rows[1]["material"], rows[1]["equipment"], rows[1]["region"]), ("0.30", "0.00", ""))

    def test_header_problems(self):
        cases = {
            "description,unit,source,material\nx,each,y,1\n": "Missing required column\\(s\\): category",
            "category,description,unit,source,material,secret\na,b,each,c,1,z\n": "Unknown column",
            "category,description,unit,source,material,Material\na,b,each,c,1,2\n": "more than once",
            "category,description,unit,source\na,b,each,c\n": "at least one cost column",
            HEADER: "no prices",
            "   \n\n": "empty",
            "category,description,unit,source,material\n\x00\n": "binary",
        }
        for text, msg in cases.items():
            with self.subTest(msg=msg), self.assertRaisesRegex(CSVFileError, msg):
                parse_text(text)

    def test_header_aliases_tolerated(self):
        rows, errors = parse_text("Category, Description ,UNIT,Source,Material\nA,B,each,C,1\n")
        self.assertEqual((len(rows), errors), (1, []))

    def test_row_errors(self):
        text = HEADER + "\n".join([
            ",Missing category,each,1,0,0,Quote,",          # 2 required
            "Cat,Bad unit,bucket,1,0,0,Quote,",             # 3 unit
            "Cat,Negative,each,-1,0,0,Quote,",              # 4 negative
            "Cat,Too precise,each,1.005,0,0,Quote,",        # 5 decimals
            "Cat,Words,each,ten,0,0,Quote,",                # 6 not a number
            "Cat,Comma thousands,each,\"1,000\",0,0,Quote,",  # 7 ambiguous separator
            "Cat,Short row,each,1",                         # 8 column count
            "Cat," + "x" * 201 + ",each,1,0,0,Quote,",       # 9 length
            "Cat,\"Line\nbreak\",each,1,0,0,Quote,",          # 10 control chars
            "Cat,Huge,each,12345678901,0,0,Quote,",          # 12 too many digits
        ]) + "\n"
        rows, errors = parse_text(text)
        self.assertEqual(rows, [])
        msgs = " | ".join(m for _, m in errors)
        for fragment in ("category is required", "not one of", "non-negative amount", "Expected 8 values",
                         "longer than 200", "control characters"):
            self.assertIn(fragment, msgs)
        self.assertEqual(len({r for r, _ in errors}), 10)

    def test_duplicate_rows_within_file(self):
        rows, errors = parse_text(HEADER + "Cat,Item,each,1,0,0,Quote,R\ncat, item ,EACH,2,0,0,Other,r\n")
        self.assertEqual(len(rows), 1)
        self.assertIn("Duplicate of line 2", errors[0][1])

    def test_sample_file_is_valid(self):
        rows, errors = parse_text(sample_csv())
        self.assertEqual(errors, [])
        self.assertTrue(all(r["description"].startswith("Example only") for r in rows))

class UploadViewTests(ImportBase):
    def test_sample_download(self):
        resp = self.client.get(reverse("price_imports:sample"))
        self.assertEqual(resp.status_code, 200)
        self.assertIn("attachment", resp["Content-Disposition"])
        self.assertIn("category,description,unit", resp.content.decode())

    def test_preview_then_confirm_creates_prices(self):
        imp = self.pending()
        self.assertEqual(PriceItem.objects.count(), 0)  # nothing saved before confirmation
        resp = self.client.get(reverse("price_imports:preview", args=[imp.pk]))
        self.assertContains(resp, "Fictional hang drywall")
        self.assertContains(resp, "Confirm import")
        resp = self.confirm(imp)
        self.assertEqual(resp.status_code, 302)
        imp.refresh_from_db()
        self.assertEqual((imp.status, imp.created_count, imp.rows), (PriceImport.COMPLETED, 2, []))
        item = PriceItem.objects.get(description="Fictional hang drywall")
        self.assertEqual((item.owner, item.unit_price, item.region), (self.owner, D("1.90"), "North"))
        self.assertEqual(ImportedPrice.objects.filter(price_import=imp, action="created").count(), 2)

    def test_acknowledgement_required(self):
        resp = self.upload(GOOD, ack=False)
        self.assertEqual(resp.status_code, 400)
        self.assertFalse(PriceImport.objects.exists())

    def test_invalid_files_rejected_without_saving(self):
        cases = [
            (GOOD, {"encoding": "utf-16"}, "UTF-8"),
            (GOOD, {"name": "prices.xlsx"}, "Upload a .csv file"),
            ("name,price\nx,1\n", {}, "Missing required"),
            (HEADER + "Cat,Item,bucket,1,0,0,Quote,\n", {}, "not one of"),
            (HEADER + "".join(f"C,Item {i},each,1,0,0,Q,\n" for i in range(MAX_ROWS + 1)), {}, "Too many rows"),
        ]
        for text, kw, msg in cases:
            with self.subTest(msg=msg):
                resp = self.upload(text, **kw)
                self.assertEqual(resp.status_code, 400)
                self.assertContains(resp, msg, status_code=400)
        self.assertFalse(PriceImport.objects.exists())
        self.assertFalse(PriceItem.objects.exists())

    def test_oversized_file(self):
        resp = self.upload(HEADER + "C,Item,each,1,0,0," + "Q" * (1024 * 1024) + ",\n")
        self.assertContains(resp, "too large", status_code=400)

    def test_cancel(self):
        imp = self.pending()
        self.client.post(reverse("price_imports:cancel", args=[imp.pk]))
        imp.refresh_from_db()
        self.assertEqual((imp.status, imp.rows), (PriceImport.CANCELLED, []))
        self.confirm(imp)
        self.assertFalse(PriceItem.objects.exists())

    def test_double_confirm_imports_once(self):
        imp = self.pending()
        self.confirm(imp)
        self.confirm(imp)
        self.assertEqual(PriceItem.objects.count(), 2)
        with self.assertRaises(ImportBlocked):
            apply_import(imp, "")

    def test_expired_preview_cannot_be_confirmed(self):
        imp = self.pending()
        PriceImport.objects.filter(pk=imp.pk).update(created_at=timezone.now() - timedelta(hours=25))
        self.confirm(imp)
        self.assertFalse(PriceItem.objects.exists())
        self.assertEqual(PriceImport.objects.get(pk=imp.pk).status, PriceImport.PENDING)

class DuplicateTests(ImportBase):
    def setUp(self):
        super().setUp()
        self.existing = PriceItem.objects.create(owner=self.owner, category="drywall", description="Fictional  hang drywall",
            unit="sq ft", material=D("9.00"), labor=D("9.00"), source="Old quote", region="north")
        self.project = Project.objects.create(owner=self.owner, title="Fictional project")
        self.line = EstimateLine.objects.create(project=self.project, description=self.existing.description, unit="sq ft",
            quantity=D("10"), unit_price=self.existing.unit_price, source="Old quote")
        self.revision = create_revision(self.project, self.owner)

    def test_duplicates_require_explicit_choice(self):
        imp = self.pending()
        resp = self.client.get(reverse("price_imports:preview", args=[imp.pk]))
        self.assertContains(resp, f"#{self.existing.pk}: $18.00")
        resp = self.confirm(imp)
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(PriceItem.objects.count(), 1)
        self.assertEqual(PriceImport.objects.get(pk=imp.pk).status, PriceImport.PENDING)

    def test_skip_keeps_existing_price(self):
        imp = self.pending()
        self.confirm(imp, "skip")
        self.existing.refresh_from_db()
        self.assertEqual(self.existing.unit_price, D("18.00"))
        self.assertEqual(PriceItem.objects.count(), 2)
        self.assertEqual(PriceImport.objects.get(pk=imp.pk).skipped_count, 1)

    def test_create_keeps_both(self):
        self.confirm(self.pending(), "create")
        self.assertEqual(PriceItem.objects.filter(description__icontains="hang drywall").count(), 2)
        self.existing.refresh_from_db()
        self.assertEqual(self.existing.unit_price, D("18.00"))

    def test_update_records_previous_and_preserves_estimates_and_revisions(self):
        imp = self.pending()
        self.confirm(imp, "update")
        self.existing.refresh_from_db()
        self.assertEqual((self.existing.unit_price, self.existing.source), (D("1.90"), "Own quote"))
        self.assertEqual(self.existing.description, "Fictional  hang drywall")  # identity fields untouched
        record = ImportedPrice.objects.get(action="updated")
        self.assertEqual(record.previous["material"], "9.00")
        self.assertEqual(record.previous["source"], "Old quote")
        self.line.refresh_from_db()
        self.assertEqual(self.line.unit_price, D("18.00"))
        rev_line = self.revision.lines.get()
        self.assertEqual((rev_line.unit_price, self.revision.total), (D("18.00"), D("180.00")))

    def test_update_refused_when_ambiguous(self):
        PriceItem.objects.create(owner=self.owner, category="Drywall", description="Fictional hang drywall",
            unit="sq ft", labor=D("5"), source="Another", region="North")
        imp = self.pending()
        self.confirm(imp, "update")
        self.assertEqual(PriceImport.objects.get(pk=imp.pk).status, PriceImport.PENDING)
        self.assertEqual(PriceItem.objects.count(), 2)
        self.existing.refresh_from_db()
        self.assertEqual(self.existing.unit_price, D("18.00"))

    def test_duplicate_appearing_after_preview_still_requires_choice(self):
        PriceItem.objects.all().delete()
        imp = self.pending()
        PriceItem.objects.create(owner=self.owner, category="Painting", description="Fictional wall paint",
            unit="sq ft", labor=D("3"), source="Manual", region="")
        resp = self.confirm(imp)
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(PriceItem.objects.count(), 1)

    def test_other_users_prices_are_not_duplicates(self):
        PriceItem.objects.update(owner=self.other)
        imp = self.pending()
        self.confirm(imp)
        self.assertEqual(PriceItem.objects.filter(owner=self.owner).count(), 2)
        self.assertEqual(PriceItem.objects.get(owner=self.other).unit_price, D("18.00"))

class RollbackTests(ImportBase):
    def test_failure_mid_import_rolls_back_everything(self):
        existing = PriceItem.objects.create(owner=self.owner, category="Drywall", description="Fictional hang drywall",
            unit="sq ft", material=D("9.00"), source="Old quote", region="North")
        imp = self.pending(GOOD + "Flooring,Fictional carpet,sq ft,1,1,0,Own quote,\n")
        real_save = PriceItem.save
        calls = {"n": 0}
        def flaky(item, *a, **k):
            calls["n"] += 1
            if calls["n"] == 3:
                raise RuntimeError("simulated database failure")
            return real_save(item, *a, **k)
        with mock.patch.object(PriceItem, "save", flaky):
            with self.assertRaises(RuntimeError):
                apply_import(imp, "update")
        self.assertEqual(calls["n"], 3)  # update + one create happened before the failure
        existing.refresh_from_db()
        self.assertEqual(existing.unit_price, D("9.00"))
        self.assertEqual(PriceItem.objects.count(), 1)
        self.assertFalse(ImportedPrice.objects.exists())
        imp.refresh_from_db()
        self.assertEqual((imp.status, len(imp.rows)), (PriceImport.PENDING, 3))
        apply_import(imp, "update")  # still importable once the problem is fixed
        self.assertEqual(PriceItem.objects.count(), 3)

    def test_model_validation_failure_rolls_back(self):
        imp = self.pending()
        rows = imp.rows
        rows[1]["unit"] = "bucket"  # tampered pending data fails model validation
        PriceImport.objects.filter(pk=imp.pk).update(rows=rows)
        imp.refresh_from_db()
        resp = self.confirm(imp)
        self.assertEqual(resp.status_code, 302)
        self.assertFalse(PriceItem.objects.exists())
        self.assertEqual(PriceImport.objects.get(pk=imp.pk).status, PriceImport.PENDING)

class AuthorizationTests(ImportBase):
    def test_anonymous_redirected(self):
        imp = self.pending()
        self.client.logout()
        for url in (reverse("price_imports:upload"), reverse("price_imports:sample"), reverse("price_imports:search"),
                    reverse("price_imports:preview", args=[imp.pk])):
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 302)
            self.assertIn(reverse("login"), resp["Location"])
        self.assertEqual(self.confirm(imp).status_code, 302)
        self.assertFalse(PriceItem.objects.exists())

    def test_other_user_cannot_view_confirm_or_cancel(self):
        imp = self.pending()
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(reverse("price_imports:preview", args=[imp.pk])).status_code, 404)
        self.assertEqual(self.confirm(imp).status_code, 404)
        self.assertEqual(self.client.post(reverse("price_imports:cancel", args=[imp.pk])).status_code, 404)
        self.assertFalse(PriceItem.objects.exists())
        self.assertEqual(PriceImport.objects.get(pk=imp.pk).status, PriceImport.PENDING)
        self.assertNotContains(self.client.get(reverse("price_imports:upload")), "prices.csv")

    def test_confirm_requires_post(self):
        imp = self.pending()
        self.assertEqual(self.client.get(reverse("price_imports:confirm", args=[imp.pk])).status_code, 405)

    def test_search_only_shows_own_prices_and_batches(self):
        imp = self.pending()
        self.confirm(imp)
        PriceItem.objects.create(owner=self.other, category="Secret", description="Other user item", unit="each",
            labor=D("1"), source="x", region="Elsewhere")
        resp = self.client.get(reverse("price_imports:search"))
        self.assertNotContains(resp, "Other user item")
        self.assertNotContains(resp, "Elsewhere")
        self.client.force_login(self.other)
        resp = self.client.get(reverse("price_imports:search"), {"batch": imp.pk})
        self.assertNotContains(resp, "Fictional hang drywall")

class SearchTests(ImportBase):
    def setUp(self):
        super().setUp()
        self.confirm(self.pending())
        PriceItem.objects.create(owner=self.owner, category="Drywall", description="Manual patch", unit="each",
            labor=D("40"), source="Manual", region="South")

    def results(self, **params):
        resp = self.client.get(reverse("price_imports:search"), params)
        self.assertEqual(resp.status_code, 200)
        return [i.description for i in resp.context["page"]]

    def test_filters(self):
        self.assertEqual(len(self.results()), 3)
        self.assertEqual(sorted(self.results(category="Drywall")), ["Fictional hang drywall", "Manual patch"])
        self.assertEqual(self.results(region="South"), ["Manual patch"])
        self.assertEqual(self.results(region="__none__"), ["Fictional wall paint"])
        self.assertEqual(self.results(category="Drywall", region="North"), ["Fictional hang drywall"])
        self.assertEqual(sorted(self.results(batch="imported")), ["Fictional hang drywall", "Fictional wall paint"])
        imp = PriceImport.objects.get()
        self.assertEqual(len(self.results(batch=str(imp.pk))), 2)
        self.assertEqual(self.results(q="patch"), ["Manual patch"])

    def test_existing_price_library_page_still_works(self):
        resp = self.client.get(reverse("prices"))
        self.assertContains(resp, "Import CSV")
        self.assertContains(resp, "Manual patch")
