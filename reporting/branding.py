"""Logo validation and storage. Reuses the Phase 2 content-based image sanitiser and private storage."""
import uuid
from io import BytesIO
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from PIL import Image
from photos.images import process_upload
from photos.storage import private_storage

MAX_LOGO_BYTES = 2 * 1024 * 1024
MAX_LOGO_SIDE = 800

class Logo:
    def __init__(self, data, content_type, ext, width, height):
        self.data, self.content_type, self.ext, self.width, self.height = data, content_type, ext, width, height

def process_logo(upload):
    """Validate by decoded content, strip metadata (re-encode) and downscale. Returns a Logo."""
    if upload.size > MAX_LOGO_BYTES:
        raise ValidationError(f"Logo is too large (limit {MAX_LOGO_BYTES // (1024 * 1024)} MB).")
    processed = process_upload(upload)
    img = Image.open(BytesIO(processed.data))
    if max(img.size) > MAX_LOGO_SIDE:
        img.thumbnail((MAX_LOGO_SIDE, MAX_LOGO_SIDE))
        out = BytesIO()
        if processed.format == "PNG":
            img.save(out, "PNG", optimize=True)
        else:
            img.save(out, "JPEG", quality=90, optimize=True)
        data = out.getvalue()
    else:
        data = processed.data
    return Logo(data, processed.content_type, processed.ext, img.width, img.height)

def store_logo(owner_id, logo):
    return private_storage.save(f"branding/{owner_id}/{uuid.uuid4().hex}.{logo.ext}", ContentFile(logo.data))

def read_logo(profile):
    """Bytes of the stored logo, or None when absent or unreadable."""
    if not profile or not profile.logo:
        return None
    try:
        with private_storage.open(profile.logo, "rb") as fh:
            return fh.read()
    except OSError:
        return None
