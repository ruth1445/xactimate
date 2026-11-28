from io import BytesIO
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle

def make_pdf(project, extra_story=None, subtitle=None):
    out = BytesIO()
    doc = SimpleDocTemplate(out, pagesize=letter, leftMargin=42, rightMargin=42, topMargin=42, bottomMargin=42)
    styles = getSampleStyleSheet()
    def p(value, style="BodyText"):
        return Paragraph(escape(str(value)).replace("\n", "<br/>"), styles[style])
    def usd(value):
        return f"${value:,.2f}"
    story = [p("Estimate Desk", "Heading2"), p(project.title, "Title"), p(f"Estimate #{project.pk} | {project.get_status_display()}" + (f" | {subtitle}" if subtitle else "")),
             p(f"Customer: {project.customer or '-'}"), p(f"Property: {project.address or '-'}"),
             p(f"Claim: {project.claim_number or '-'}"), p(f"Damage: {project.damage_type or '-'}"), Spacer(1, 12)]
    rows = [[p(s) for s in ("Area / Activity", "Unit", "Qty", "Unit cost", "Amount")]]
    for item in project.lines.all():
        rows.append([p(f"{item.area + ': ' if item.area else ''}{item.description}"),
                     p(item.unit), p(item.quantity), p(usd(item.unit_price)), p(usd(item.amount))])
    table = Table(rows, colWidths=[225, 50, 60, 90, 90], repeatRows=1, hAlign="LEFT")
    table.setStyle(TableStyle([("BACKGROUND", (0,0), (-1,0), colors.HexColor("#e6eeec")),
        ("VALIGN", (0,0), (-1,-1), "TOP"), ("LINEBELOW", (0,0), (-1,0), 1, colors.HexColor("#365d56")),
        ("ROWBACKGROUNDS", (0,1), (-1,-1), [colors.white, colors.HexColor("#f4f7f6")])]))
    story.extend([table, Spacer(1, 12)])
    t = project.totals()
    for label, key in [("Direct costs", "subtotal"), (f"Overhead ({project.overhead_pct}%)", "overhead"),
        (f"Profit ({project.profit_pct}%)", "profit"), (f"Tax ({project.tax_pct}%)", "tax"), ("Total estimated cost", "total")]:
        story.append(p(f"{label}: {usd(t[key])}", "Heading2" if key == "total" else "BodyText"))
    story.extend([Spacer(1, 8), p("Percentages are independently applied to direct costs. Verify local tax, scope and insurance requirements before use.")])
    if project.notes:
        story.extend([p("Notes", "Heading2"), p(project.notes)])
    if extra_story:
        story.extend(extra_story)
    def page(canvas, doc):
        canvas.setFont("Helvetica", 8)
        canvas.drawRightString(570, 24, f"Estimate #{project.pk}  |  Page {doc.page}")
    doc.build(story, onFirstPage=page, onLaterPages=page)
    out.seek(0)
    return out
