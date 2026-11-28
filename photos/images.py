"""Validation and sanitising of uploaded images, based on actual content (not name or MIME header)."""
from io import BytesIO
from django.core.exceptions import ValidationError
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_BYTES = 10 * 1024 * 1024
MAX_PIXELS = 40_000_000
THUMB_SIZE = (360, 270)
ALLOWED = {"JPEG": ("jpg", "image/jpeg", {".jpg", ".jpeg"}), "PNG": ("png", "image/png", {".png"})}

class Processed:
    def __init__(self, fmt, data, thumb, width, height):
        self.format, self.data, self.thumb, self.width, self.height = fmt, data, thumb, width, height
        self.ext, self.content_type, _ = ALLOWED[fmt]

def _flatten(img):
    """Return an RGB copy (white background for transparency)."""
    if img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGBA")
        bg = Image.new("RGB", img.size, "white")
        bg.paste(img, mask=img.getchannel("A"))
        return bg
    return img.convert("RGB")

def process_upload(upload):
    name = (upload.name or "").lower()
    dot = name.rfind(".")
    ext = name[dot:] if dot != -1 else ""
    if ext not in {e for v in ALLOWED.values() for e in v[2]}:
        raise ValidationError("Only .jpg, .jpeg and .png photographs are accepted.")
    if upload.size > MAX_BYTES:
        raise ValidationError(f"Photo is too large (limit {MAX_BYTES // (1024 * 1024)} MB).")
    if upload.size == 0:
        raise ValidationError("The uploaded file is empty.")
    upload.seek(0)
    raw = upload.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValidationError(f"Photo is too large (limit {MAX_BYTES // (1024 * 1024)} MB).")
    try:
        probe = Image.open(BytesIO(raw))
        fmt = probe.format
        if fmt not in ALLOWED:
            raise ValidationError("File content is not a JPEG or PNG image.")
        if ext not in ALLOWED[fmt][2]:
            raise ValidationError("File extension does not match the image content.")
        if probe.width * probe.height > MAX_PIXELS:
            raise ValidationError("Image dimensions are too large.")
        probe.verify()
        img = Image.open(BytesIO(raw))
        img.load()
    except ValidationError:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError, ValueError, EOFError):
        raise ValidationError("This file is not a valid image.")
    img = ImageOps.exif_transpose(img)
    out = BytesIO()
    # Copy pixels into a fresh image without source metadata (including PNG text/EXIF).
    mode = "RGBA" if fmt == "PNG" and ("A" in img.getbands() or "transparency" in img.info) else "RGB"
    pixels = img.convert(mode) if mode == "RGBA" else _flatten(img)
    clean = Image.new(mode, pixels.size)
    clean.paste(pixels)
    if fmt == "JPEG":
        clean.save(out, "JPEG", quality=90, optimize=True)
    else:
        clean.save(out, "PNG", optimize=True)
    thumb_img = _flatten(img)
    thumb_img.thumbnail(THUMB_SIZE)
    thumb = BytesIO()
    thumb_img.save(thumb, "JPEG", quality=80)
    return Processed(fmt, out.getvalue(), thumb.getvalue(), img.width, img.height)

def report_jpeg(data, max_side=1200):
    """Downscaled JPEG used for embedding in PDF reports."""
    img = _flatten(Image.open(BytesIO(data)))
    img.thumbnail((max_side, max_side))
    out = BytesIO()
    img.save(out, "JPEG", quality=80)
    return out.getvalue()
