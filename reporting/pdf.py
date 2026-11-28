"""Professional estimate PDF. Independent of ``estimates.pdf.make_pdf``, which stays the standard/revision PDF."""
from io import BytesIO
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import (BaseDocTemplate, CondPageBreak, Frame, Image, NextPageTemplate,
    PageBreak, PageTemplate, Paragraph, Spacer, Table, TableStyle)
from django.utils import timezone
from .branding import read_logo
from .data import GROUPINGS, group_lines

INK = colors.HexColor("#1d302c")
BRAND = colors.HexColor("#183a34")
ACCENT = colors.HexColor("#2f6f61")
MUTED = colors.HexColor("#66766f")
RULE = colors.HexColor("#d5ded9")
TINT = colors.HexColor("#eef3f0")
WARM = colors.HexColor("#c58b33")

PAGE_W, PAGE_H = letter
MARGIN = 48
WIDTH = PAGE_W - 2 * MARGIN
DISCLAIMER = ("Overhead, profit and tax are each applied independently to direct costs. This estimate is based on the "
    "scope and prices recorded at the time of preparation; verify local tax treatment, code requirements and insurance "
    "requirements before relying on it. It is not an insurer-approved valuation.")

def usd(value):
    return f"${value:,.2f}"

def qty(value):
    text = f"{value:,.3f}".rstrip("0").rstrip(".")
    return text or "0"

def _styles():
    base = getSampleStyleSheet()
    s = {
        "body": ParagraphStyle("RBody", parent=base["BodyText"], fontName="Helvetica", fontSize=9.5, leading=13, textColor=INK),
        "small": ParagraphStyle("RSmall", parent=base["BodyText"], fontName="Helvetica", fontSize=7.5, leading=9.5, textColor=MUTED),
        "label": ParagraphStyle("RLabel", fontName="Helvetica-Bold", fontSize=7.5, leading=10, textColor=MUTED),
        "kicker": ParagraphStyle("RKicker", fontName="Helvetica-Bold", fontSize=10, leading=14, textColor=WARM),
        "cover_title": ParagraphStyle("RCover", fontName="Helvetica-Bold", fontSize=26, leading=31, textColor=BRAND, spaceAfter=6),
        "company": ParagraphStyle("RCompany", fontName="Helvetica-Bold", fontSize=15, leading=19, textColor=BRAND),
        "h1": ParagraphStyle("RH1", fontName="Helvetica-Bold", fontSize=17, leading=22, textColor=BRAND, spaceAfter=10),
        "h2": ParagraphStyle("RH2", fontName="Helvetica-Bold", fontSize=12, leading=16, textColor=BRAND, spaceBefore=10, spaceAfter=6),
        "group": ParagraphStyle("RGroup", fontName="Helvetica-Bold", fontSize=11, leading=14, textColor=colors.white),
        "subgroup": ParagraphStyle("RSub", fontName="Helvetica-Bold", fontSize=9, leading=12, textColor=ACCENT),
        "th": ParagraphStyle("RTh", fontName="Helvetica-Bold", fontSize=7.5, leading=9.5, textColor=MUTED),
        "num": ParagraphStyle("RNum", fontName="Helvetica", fontSize=9, leading=12, textColor=INK, alignment=TA_RIGHT),
        "num_bold": ParagraphStyle("RNumB", fontName="Helvetica-Bold", fontSize=9, leading=12, textColor=INK, alignment=TA_RIGHT),
        "th_num": ParagraphStyle("RThN", fontName="Helvetica-Bold", fontSize=7.5, leading=9.5, textColor=MUTED, alignment=TA_RIGHT),
        "total_label": ParagraphStyle("RTotL", fontName="Helvetica-Bold", fontSize=12, leading=16, textColor=colors.white),
        "total_value": ParagraphStyle("RTotV", fontName="Helvetica-Bold", fontSize=12, leading=16, textColor=colors.white, alignment=TA_RIGHT),
    }
    s["cell"] = ParagraphStyle("RCell", parent=s["body"], fontSize=9, leading=12)
    return s

def _p(text, style):
    return Paragraph(escape(str(text)).replace("\n", "<br/>"), style)

def _numbered_canvas(footer_left):
    """Canvas that defers page output so every page can show 'Page X of Y'."""
    class NumberedCanvas(Canvas):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self._pages = []

        def showPage(self):
            self._pages.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            total = len(self._pages)
            for state in self._pages:
                self.__dict__.update(state)
                self.saveState()
                self.setStrokeColor(RULE)
                self.setLineWidth(0.6)
                self.line(MARGIN, 34, PAGE_W - MARGIN, 34)
                self.setFont("Helvetica", 7.5)
                self.setFillColor(MUTED)
                self.drawString(MARGIN, 22, footer_left[:110])
                self.drawRightString(PAGE_W - MARGIN, 22, f"Page {self._pageNumber} of {total}")
                self.restoreState()
                super().showPage()
            super().save()
    return NumberedCanvas

def _cover(report, profile, logo, s):
    story = []
    head = []
    if logo:
        img = Image(BytesIO(logo))
        scale = min(170 / img.imageWidth, 70 / img.imageHeight, 1)
        img.drawWidth, img.drawHeight = img.imageWidth * scale, img.imageHeight * scale
        img.hAlign = "LEFT"
        head.append(img)
    company = [_p(profile.company_name, s["company"])] if profile and profile.company_name else []
    company += [_p(line, s["small"]) for line in (profile.contact_lines() if profile else [])]
    if head and company:
        t = Table([[head[0], company]], colWidths=[190, WIDTH - 190], hAlign="LEFT")
        t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
        story.append(t)
    else:
        story += head + company
    story += [Spacer(1, 90), _p("REPAIR ESTIMATE", s["kicker"]), _p(report.title, s["cover_title"])]
    when = report.revision_saved_at or report.generated_at
    version = report.version_label
    if report.revision_saved_at:
        version += f" (saved {timezone.localtime(report.revision_saved_at):%b %d, %Y %H:%M})"
    details = [("Estimate number", f"#{report.estimate_number}"), ("Version", version),
               ("Date", f"{timezone.localtime(when):%B %d, %Y}"), ("Status", report.status_display),
               ("Customer", report.customer or "—"), ("Property", report.address or "—"),
               ("Claim number", report.claim_number or "—"), ("Damage type", report.damage_type or "—")]
    rows = [[_p(k.upper(), s["label"]), _p(v, s["body"])] for k, v in details]
    t = Table(rows, colWidths=[120, WIDTH - 120], hAlign="LEFT")
    t.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.5, RULE), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6), ("LEFTPADDING", (0, 0), (0, -1), 0)]))
    story += [Spacer(1, 18), t, Spacer(1, 30)]
    total = Table([[_p("Estimated total", s["total_label"]), _p(usd(report.totals["total"]), s["total_value"])]],
        colWidths=[WIDTH / 2, WIDTH / 2], hAlign="LEFT")
    total.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), BRAND), ("TOPPADDING", (0, 0), (-1, -1), 12),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 12), ("LEFTPADDING", (0, 0), (-1, -1), 14), ("RIGHTPADDING", (0, 0), (-1, -1), 14)]))
    story.append(total)
    return story

def _kv_table(rows, s, widths, total_last=False, header=None):
    data = [[_p(h, s["th"] if i == 0 else s["th_num"]) for i, h in enumerate(header)]] if header else []
    bold = ParagraphStyle("RCellB", parent=s["cell"], fontName="Helvetica-Bold")
    for n, row in enumerate(rows, start=1):
        strong = total_last and n == len(rows)
        data.append([_p(row[0], bold if strong else s["cell"])] + [_p(v, s["num_bold"] if strong else s["num"]) for v in row[1:]])
    t = Table(data, colWidths=widths, hAlign="LEFT", repeatRows=1 if header else 0)
    style = [("LINEBELOW", (0, 0), (-1, -1), 0.5, RULE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
             ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]
    if header:
        style.append(("LINEBELOW", (0, 0), (-1, 0), 1, ACCENT))
    if total_last:
        style += [("BACKGROUND", (0, -1), (-1, -1), TINT), ("LINEABOVE", (0, -1), (-1, -1), 1, ACCENT)]
    t.setStyle(TableStyle(style))
    return t

def _share(part, whole):
    return f"{(part / whole * 100):.1f}%" if whole else "—"

def _summary(report, s, mode, groups):
    t = report.totals
    rows = [("Direct costs", usd(t["subtotal"])), (f"Overhead ({report.overhead_pct}%)", usd(t["overhead"])),
            (f"Profit ({report.profit_pct}%)", usd(t["profit"])), (f"Tax ({report.tax_pct}%)", usd(t["tax"])),
            ("Estimated total", usd(t["total"]))]
    story = [_p("Estimate summary", s["h1"]),
             _p(f"{len(report.lines)} line item{'s' if len(report.lines) != 1 else ''} · {report.version_label}", s["small"]),
             Spacer(1, 8), _kv_table(rows, s, [WIDTH - 140, 140], total_last=True)]
    _, rooms = group_lines(report, "room")
    _, cats = group_lines(report, "category")
    if report.has_rooms:
        story += [_p("Cost by room", s["h2"]), _kv_table([(g.name, len(g.lines), usd(g.subtotal), _share(g.subtotal, t["subtotal"]))
            for g in rooms], s, [WIDTH - 250, 60, 110, 80], header=["Room", "Items", "Direct cost", "Share"])]
    if report.has_categories:
        story += [_p("Cost by repair category", s["h2"]), _kv_table([(g.name, len(g.lines), usd(g.subtotal), _share(g.subtotal, t["subtotal"]))
            for g in cats], s, [WIDTH - 250, 60, 110, 80], header=["Category", "Items", "Direct cost", "Share"])]
    story += [Spacer(1, 10), _p(DISCLAIMER, s["small"])]
    return story

COLS = [26, WIDTH - 26 - 58 - 40 - 76 - 82, 58, 40, 76, 82]

def _line_table(lines, s, show_sources):
    data = [[_p(h, s["th"] if i in (0, 1, 3) else s["th_num"]) for i, h in enumerate(("#", "Description", "Qty", "Unit", "Unit price", "Amount"))]]
    for l in lines:
        desc = [_p(l.description, s["cell"])]
        if show_sources:
            meta = " · ".join(x for x in (l.source, l.region, f"{timezone.localtime(l.price_date):%b %d, %Y}" if l.price_date else "") if x)
            if meta:
                desc.append(_p(meta, s["small"]))
        data.append([_p(l.number, s["small"]), desc, _p(qty(l.quantity), s["num"]), _p(l.unit, s["cell"]),
                     _p(usd(l.unit_price), s["num"]), _p(usd(l.amount), s["num"])])
    t = Table(data, colWidths=COLS, repeatRows=1, hAlign="LEFT")
    t.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, 0), 1, ACCENT), ("LINEBELOW", (0, 1), (-1, -1), 0.4, RULE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
    return t

def _subtotal_row(label, amount, s, strong=False):
    style = s["num_bold"]
    t = Table([[_p(label, ParagraphStyle("st", parent=s["cell"], fontName="Helvetica-Bold" if strong else "Helvetica")), _p(usd(amount), style)]],
        colWidths=[WIDTH - 120, 120], hAlign="LEFT")
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), TINT if strong else colors.white),
        ("LINEABOVE", (0, 0), (-1, 0), 0.8, ACCENT if strong else RULE), ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
    return t

def _group_bar(name, s):
    t = Table([[_p(name, s["group"])]], colWidths=[WIDTH], hAlign="LEFT")
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), ACCENT), ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6), ("LEFTPADDING", (0, 0), (-1, -1), 8)]))
    return t

def _itemized(report, s, mode, groups, show_sources):
    label = dict(GROUPINGS)[mode]
    story = [_p("Itemized costs", s["h1"]), _p(f"Grouped by: {label}", s["small"]), Spacer(1, 8)]
    if not report.lines:
        return story + [_p("No line items have been added to this estimate.", s["body"])]
    for group in groups:
        story.append(CondPageBreak(90))
        if mode != "none":
            story += [_group_bar(group.name, s), Spacer(1, 4)]
        if group.subgroups:
            for sub in group.subgroups:
                story += [CondPageBreak(70), _p(sub.name, s["subgroup"]), _line_table(sub.lines, s, show_sources)]
                story += [_subtotal_row(f"{sub.name} subtotal", sub.subtotal, s), Spacer(1, 6)]
        else:
            story.append(_line_table(group.lines, s, show_sources))
        if mode != "none":
            story += [_subtotal_row(f"{group.name} total", group.subtotal, s, strong=True), Spacer(1, 14)]
    story.append(_subtotal_row("Direct costs (all items)", report.totals["subtotal"], s, strong=True))
    return story

def build_report_pdf(report, profile=None, grouping="room_category", photos=None, show_sources=True, compress=True):
    """Return a BytesIO containing the professional PDF.

    ``photos`` is an optional list of flowables (e.g. ``photos.pdf.photo_story(project)``) for the appendix.
    """
    out = BytesIO()
    s = _styles()
    company = profile.company_name if profile and profile.company_name else ""
    footer = " · ".join(x for x in (company, f"Estimate #{report.estimate_number}", report.version_label) if x)

    def body_header(canvas, doc):
        canvas.saveState()
        canvas.setFillColor(BRAND)
        canvas.rect(0, PAGE_H - 8, PAGE_W, 8, stroke=0, fill=1)
        canvas.setFont("Helvetica-Bold", 8.5)
        canvas.drawString(MARGIN, PAGE_H - 34, (company or "Repair estimate")[:80])
        canvas.setFont("Helvetica", 8.5)
        canvas.setFillColor(MUTED)
        canvas.drawRightString(PAGE_W - MARGIN, PAGE_H - 34, report.title[:70])
        canvas.setStrokeColor(RULE)
        canvas.line(MARGIN, PAGE_H - 42, PAGE_W - MARGIN, PAGE_H - 42)
        canvas.restoreState()

    def cover_band(canvas, doc):
        canvas.saveState()
        canvas.setFillColor(BRAND)
        canvas.rect(0, PAGE_H - 14, PAGE_W, 14, stroke=0, fill=1)
        canvas.setFillColor(WARM)
        canvas.rect(0, PAGE_H - 18, PAGE_W * 0.28, 4, stroke=0, fill=1)
        canvas.restoreState()

    doc = BaseDocTemplate(out, pagesize=letter, leftMargin=MARGIN, rightMargin=MARGIN, topMargin=MARGIN,
        bottomMargin=MARGIN, title=f"Estimate {report.estimate_number} - {report.title}"[:200],
        author=company[:120], creator="Estimate Desk", pageCompression=1 if compress else 0)
    cover_frame = Frame(MARGIN, MARGIN, WIDTH, PAGE_H - MARGIN - 60, id="cover")
    body_frame = Frame(MARGIN, MARGIN, WIDTH, PAGE_H - 2 * MARGIN - 20, id="body")
    doc.addPageTemplates([PageTemplate("cover", [cover_frame], onPage=cover_band, autoNextPageTemplate="body"),
                          PageTemplate("body", [body_frame], onPage=body_header)])

    mode, groups = group_lines(report, grouping)
    logo = read_logo(profile)
    story = _cover(report, profile, logo, s) + [NextPageTemplate("body"), PageBreak()]
    story += _summary(report, s, mode, groups)
    story += [PageBreak()] + _itemized(report, s, mode, groups, show_sources)
    closing = []
    if report.notes:
        closing += [_p("Project notes", s["h2"]), _p(report.notes, s["body"])]
    if profile and profile.report_footer:
        closing += [_p("Terms and notes", s["h2"]), _p(profile.report_footer, s["body"])]
    if closing:
        story += [Spacer(1, 12)] + closing
    if photos:
        story += [PageBreak(), _p("Appendix · Photographs", s["h1"]),
                  _p("Photographs selected for reports on the project's Photos page.", s["small"])] + list(photos)
    doc.build(story, canvasmaker=_numbered_canvas(footer))
    out.seek(0)
    return out
