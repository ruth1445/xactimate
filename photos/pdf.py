from io import BytesIO
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Image as RLImage, Paragraph, Spacer, Table, TableStyle, KeepTogether
from .images import report_jpeg

MAX_REPORT_PHOTOS = 24

def photo_story(project):
    """Flowables for a 'Photographs' section, or [] when nothing is selected."""
    styles = getSampleStyleSheet()
    small = styles["BodyText"].clone("PhotoText", fontSize=8, leading=10)
    def p(text, style=small):
        return Paragraph(escape(str(text)).replace("\n", "<br/>"), style)
    cells = []
    for photo in project.photos.filter(include_in_report=True)[:MAX_REPORT_PHOTOS]:
        try:
            with photo.open_image() as fh:
                data = report_jpeg(fh.read())
        except (OSError, ValueError):
            continue
        w, h = photo.width or 1, photo.height or 1
        scale = min(240 / w, 180 / h)
        img = RLImage(BytesIO(data), width=w * scale, height=h * scale)
        label = [img]
        if photo.room:
            label.append(p(f"Room: {photo.room}"))
        if photo.caption:
            label.append(p(photo.caption))
        if photo.notes:
            label.append(p(photo.notes))
        cells.append(label)
    if not cells:
        return []
    rows = [cells[i:i + 2] for i in range(0, len(cells), 2)]
    rows = [r + [""] * (2 - len(r)) for r in rows]
    table = Table(rows, colWidths=[255, 255], hAlign="LEFT")
    table.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("BOTTOMPADDING", (0, 0), (-1, -1), 12)]))
    return [Spacer(1, 14), Paragraph("Photographs", styles["Heading2"]), table]
