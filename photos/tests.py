import os
import shutil
import tempfile
from decimal import Decimal as D
from io import BytesIO
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image
from estimates.models import Project
from .models import ProjectPhoto
from .storage import private_storage

def image_bytes(fmt="JPEG", size=(80, 60), color=(200, 30, 30), mode="RGB"):
    out = BytesIO()
    Image.new(mode, size, color).save(out, fmt)
    return out.getvalue()

def upload(name="kitchen.jpg", data=None, content_type="image/jpeg"):
    return SimpleUploadedFile(name, data if data is not None else image_bytes(), content_type=content_type)

class PhotoBase(TestCase):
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
        self.project = Project.objects.create(owner=self.owner, title="Fictional Oak Street house")
        self.url = reverse("photo_list", args=[self.project.pk])
        self.client.force_login(self.owner)

    def add(self, **extra):
        data = {"image": upload(), "caption": "Water stain", "room": "Kitchen", "notes": "Fictional note", "include_in_report": "on"}
        data.update(extra)
        return self.client.post(self.url, data)

class UploadValidationTests(PhotoBase):
    def test_jpeg_upload_stored_privately(self):
        self.assertEqual(self.add().status_code, 302)
        photo = self.project.photos.get()
        self.assertEqual((photo.caption, photo.room, photo.width, photo.height), ("Water stain", "Kitchen", 80, 60))
        self.assertTrue(os.path.exists(os.path.join(self.tmp, photo.image)))
        self.assertTrue(os.path.exists(os.path.join(self.tmp, photo.thumbnail)))
        self.assertNotIn("kitchen", photo.image)  # original filename never used on disk
        from django.conf import settings
        self.assertFalse(str(settings.PRIVATE_FILES_ROOT).startswith(str(settings.BASE_DIR / "static")))
        with self.assertRaises(ValueError):
            private_storage.url(photo.image)

    def test_png_upload(self):
        self.add(image=upload("a.PNG", image_bytes("PNG", mode="RGBA", color=(1, 2, 3, 128)), "image/png"))
        self.assertEqual(self.project.photos.get().content_type, "image/png")

    def test_rejections(self):
        cases = {
            "text renamed to jpg": upload("evil.jpg", b"<html>not an image</html>"),
            "gif": upload("a.gif", image_bytes("GIF")),
            "gif renamed png": upload("a.png", image_bytes("GIF")),
            "png with jpg extension": upload("a.jpg", image_bytes("PNG")),
            "svg": upload("a.svg", b"<svg xmlns='http://www.w3.org/2000/svg'/>", "image/svg+xml"),
            "empty": upload("a.jpg", b""),
            "truncated": upload("a.jpg", image_bytes()[:40]),
            "no extension": upload("photo", image_bytes()),
        }
        for label, f in cases.items():
            with self.subTest(label):
                self.assertEqual(self.add(image=f).status_code, 200)
        self.assertFalse(self.project.photos.exists())

    def test_oversize_rejected(self):
        with override_settings():
            from . import images
            old = images.MAX_BYTES
            images.MAX_BYTES = 1000
            try:
                self.assertEqual(self.add(image=upload(data=image_bytes(size=(400, 400), color=(5, 5, 5)) + os.urandom(2000))).status_code, 200)
            finally:
                images.MAX_BYTES = old
        self.assertFalse(self.project.photos.exists())

    def test_pixel_limit(self):
        from . import images
        old = images.MAX_PIXELS
        images.MAX_PIXELS = 100
        try:
            self.assertEqual(self.add().status_code, 200)
        finally:
            images.MAX_PIXELS = old
        self.assertFalse(self.project.photos.exists())

    def test_exif_gps_stripped(self):
        img = Image.new("RGB", (30, 30), "blue")
        exif = Image.Exif()
        exif[0x010F] = "FictionalCam"
        out = BytesIO()
        img.save(out, "JPEG", exif=exif)
        self.assertIn(b"FictionalCam", out.getvalue())
        self.add(image=upload(data=out.getvalue()))
        with self.project.photos.get().open_image() as fh:
            self.assertNotIn(b"FictionalCam", fh.read())

    def test_png_text_and_exif_stripped(self):
        from PIL.PngImagePlugin import PngInfo
        info = PngInfo()
        info.add_text("Description", "Fictional private location")
        exif = Image.Exif()
        exif[0x010F] = "FictionalCam"
        out = BytesIO()
        Image.new("RGBA", (30, 30), (1, 2, 3, 128)).save(out, "PNG", pnginfo=info, exif=exif)
        self.assertEqual(self.add(image=upload("a.png", out.getvalue(), "image/png")).status_code, 302)
        with self.project.photos.get().open_image() as fh:
            with Image.open(fh) as img:
                self.assertNotIn("Description", img.info)
                self.assertFalse(img.getexif())
                self.assertEqual(img.getpixel((0, 0)), (1, 2, 3, 128))

    def test_requires_post_login(self):
        self.client.logout()
        self.assertEqual(self.client.get(self.url).status_code, 302)
        self.assertEqual(self.client.post(self.url, {"image": upload()}).status_code, 302)
        self.assertFalse(ProjectPhoto.objects.exists())

class AccessControlTests(PhotoBase):
    def setUp(self):
        super().setUp()
        self.add()
        self.photo = self.project.photos.get()
        self.args = [self.project.pk, self.photo.pk]

    def test_owner_can_view_and_download(self):
        for name in ("photo_image", "photo_thumb", "photo_download"):
            r = self.client.get(reverse(name, args=self.args))
            self.assertEqual(r.status_code, 200, name)
            self.assertEqual(r["X-Content-Type-Options"], "nosniff")
            b"".join(r.streaming_content)
        r = self.client.get(reverse("photo_download", args=self.args))
        self.assertIn("attachment", r["Content-Disposition"])
        self.assertEqual(r["Content-Type"], "image/jpeg")
        self.assertIn("no-cache", self.client.get(reverse("photo_thumb", args=self.args))["Cache-Control"])
        self.assertContains(self.client.get(self.url), "Water stain")

    def test_other_user_gets_404_everywhere(self):
        self.client.force_login(self.other)
        for name in ("photo_list", "project_pdf_photos"):
            self.assertEqual(self.client.get(reverse(name, args=[self.project.pk])).status_code, 404, name)
        for name in ("photo_image", "photo_thumb", "photo_download", "photo_edit"):
            self.assertEqual(self.client.get(reverse(name, args=self.args)).status_code, 404, name)
        self.assertEqual(self.client.post(reverse("photo_delete", args=self.args)).status_code, 404)
        self.assertEqual(self.client.post(reverse("photo_edit", args=self.args), {"caption": "hack"}).status_code, 404)
        self.assertEqual(self.client.post(self.url, {"image": upload()}).status_code, 404)
        self.assertEqual(self.project.photos.count(), 1)
        self.photo.refresh_from_db()
        self.assertEqual(self.photo.caption, "Water stain")

    def test_anonymous_redirected(self):
        self.client.logout()
        for name in ("photo_image", "photo_thumb", "photo_download", "photo_edit", "photo_delete"):
            self.assertEqual(self.client.get(reverse(name, args=self.args)).status_code, 302, name)

    def test_photo_id_from_other_project_not_reachable(self):
        mine = Project.objects.create(owner=self.owner, title="Second")
        self.assertEqual(self.client.get(reverse("photo_image", args=[mine.pk, self.photo.pk])).status_code, 404)

    def test_no_public_url_serves_files(self):
        self.client.logout()
        for prefix in ("/media/", "/static/", "/private_files/"):
            self.assertEqual(self.client.get(prefix + self.photo.image).status_code, 404)

    def test_delete_requires_post_and_removes_files(self):
        self.assertEqual(self.client.get(reverse("photo_delete", args=self.args)).status_code, 405)
        paths = [os.path.join(self.tmp, self.photo.image), os.path.join(self.tmp, self.photo.thumbnail)]
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.client.post(reverse("photo_delete", args=self.args)).status_code, 302)
        self.assertFalse(self.project.photos.exists())
        self.assertFalse(any(os.path.exists(p) for p in paths))

    def test_project_delete_cascades_files(self):
        path = os.path.join(self.tmp, self.photo.image)
        with self.captureOnCommitCallbacks(execute=True):
            self.project.delete()
        self.assertFalse(os.path.exists(path))

    def test_rollback_preserves_files(self):
        from django.db import transaction
        path = os.path.join(self.tmp, self.photo.image)
        with self.captureOnCommitCallbacks(execute=True):
            with transaction.atomic():
                self.photo.delete()
                transaction.set_rollback(True)
        self.assertTrue(self.project.photos.exists())
        self.assertTrue(os.path.exists(path))

    def test_edit_metadata(self):
        r = self.client.post(reverse("photo_edit", args=self.args), {"caption": "Ceiling", "room": "Hall", "notes": "x"})
        self.assertEqual(r.status_code, 302)
        self.photo.refresh_from_db()
        self.assertEqual((self.photo.caption, self.photo.room, self.photo.include_in_report), ("Ceiling", "Hall", False))

    def test_script_in_caption_is_escaped(self):
        self.photo.caption = "<script>alert(1)</script>"
        self.photo.save()
        self.assertNotContains(self.client.get(self.url), "<script>alert(1)</script>")

class PdfTests(PhotoBase):
    def pdf(self):
        r = self.client.get(reverse("project_pdf_photos", args=[self.project.pk]))
        self.assertEqual(r.status_code, 200)
        return b"".join(r.streaming_content)

    def test_pdf_with_photos_embeds_images(self):
        base = b"".join(self.client.get(reverse("project_pdf", args=[self.project.pk])).streaming_content)
        self.add()
        with_photo = self.pdf()
        self.assertTrue(with_photo.startswith(b"%PDF"))
        self.assertGreater(len(with_photo), len(base))
        self.assertIn(b"/Subtype /Image", with_photo)
        self.assertNotIn(b"/Subtype /Image", base)

    def test_excluded_photo_not_embedded(self):
        self.add()
        self.project.photos.update(include_in_report=False)
        self.assertNotIn(b"/Subtype /Image", self.pdf())

    def test_standard_pdf_unchanged_and_survives_missing_file(self):
        self.add()
        photo = self.project.photos.get()
        os.remove(os.path.join(self.tmp, photo.image))
        self.assertTrue(self.pdf().startswith(b"%PDF"))
