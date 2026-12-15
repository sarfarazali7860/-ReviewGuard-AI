"""One-page-style PDF summary of an analysis (reportlab, built-in fonts, no review text included).

Only numbers computed by the model and the file name are printed. Text is escaped before it goes
into the PDF, and characters the built-in font cannot draw are replaced with '?'.
"""
import io
from datetime import datetime, timezone
from xml.sax.saxutils import escape

from reportlab.graphics.shapes import Drawing, Rect, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

NAVY = colors.HexColor("#0B2545")
RED = colors.HexColor("#D6403F")
GREEN = colors.HexColor("#1E8C73")
BLUE = colors.HexColor("#3E7CB1")
GREY = colors.HexColor("#566679")
LINE = colors.HexColor("#DBE4EF")


def _safe(value):
    """Plain text that is safe inside a reportlab Paragraph and drawable by Helvetica."""
    text = "" if value is None else str(value)
    text = text.encode("latin-1", "replace").decode("latin-1")
    return escape(text)


def _pct(v):
    return "-" if v is None else f"{v:.2f}%"


def _bars(title, items, width=480, bar_h=14):
    """Horizontal bars: items = [(label, value, colour)]."""
    top = max([v for _, v, _ in items] + [1])
    h = 22 + len(items) * (bar_h + 8)
    d = Drawing(width, h)
    d.add(String(0, h - 12, title, fontName="Helvetica-Bold", fontSize=9, fillColor=NAVY))
    y = h - 22 - bar_h
    for label, value, colour in items:
        d.add(String(0, y + 3, label, fontName="Helvetica", fontSize=8, fillColor=GREY))
        w = 300 * value / top
        d.add(Rect(110, y, max(w, 0.5), bar_h, fillColor=colour, strokeColor=None))
        d.add(String(116 + w, y + 3, str(value), fontName="Helvetica-Bold", fontSize=8, fillColor=NAVY))
        y -= bar_h + 8
    return d


def build_pdf(summary, model_card, disclaimer):
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=1.8 * cm,
                            bottomMargin=1.8 * cm, title="ReviewGuard AI analysis summary", author="ReviewGuard AI")
    ss = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=ss["Title"], fontName="Helvetica-Bold", fontSize=20, textColor=NAVY, alignment=0, spaceAfter=2)
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], fontName="Helvetica-Bold", fontSize=12, textColor=NAVY, spaceBefore=12, spaceAfter=4)
    body = ParagraphStyle("b", parent=ss["BodyText"], fontName="Helvetica", fontSize=9.5, leading=13, textColor=colors.HexColor("#1B2733"))
    small = ParagraphStyle("s", parent=body, fontSize=8, leading=11, textColor=GREY)

    source = summary.get("source") or {}
    f = summary.get("file") or {}
    se = summary.get("sentiment") or {}
    story = [Paragraph("ReviewGuard AI", h1),
             Paragraph("Analysis summary", ParagraphStyle("sub", parent=body, fontSize=11, textColor=GREY)),
             Paragraph("Source: %s &nbsp;|&nbsp; Created: %s" % (
                 _safe(source.get("name") or "unknown"), datetime.now(timezone.utc).strftime("%d %b %Y %H:%M UTC")), small),
             Spacer(1, 8)]

    rows = [["Measure", "Value"],
            ["Reviews extracted", str(summary["total_reviews_extracted"])],
            ["Rows / columns in file", "%s / %s" % (f.get("rows", "-"), f.get("columns", "-"))],
            ["Analysed / not analysable", "%s / %s" % (summary["analysed"], summary["skipped"])],
            ["Potentially Fake", "%s (%s)" % (summary["potentially_fake"], _pct(summary["fake_percentage"]))],
            ["Likely Genuine", "%s (%s)" % (summary["likely_genuine"], _pct(summary["genuine_percentage"]))],
            ["Average rating", "-" if summary["average_rating"] is None else "%s / 5" % summary["average_rating"]],
            ["Product category", _safe(summary.get("category") or "Not provided")]]
    if se.get("available"):
        rows.append(["Sentiment", "%s positive, %s negative, %s neutral" % (se["positive"], se["negative"], se["neutral"])])
    t = Table(rows, colWidths=[6 * cm, 11 * cm])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), NAVY), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                           ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
                           ("FONTSIZE", (0, 0), (-1, -1), 9), ("GRID", (0, 0), (-1, -1), 0.4, LINE),
                           ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F3F7FB")]),
                           ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
    story += [Paragraph("Key numbers", h2), t, Paragraph("Charts", h2),
              _bars("Fake vs genuine (reviews)", [("Potentially Fake", summary["potentially_fake"], RED),
                                                  ("Likely Genuine", summary["likely_genuine"], GREEN)])]
    if summary["rated_reviews"]:
        story.append(_bars("Rating distribution", [(f"{i} star", summary["rating_distribution"][str(i)], BLUE) for i in range(1, 6)]))
    if se.get("available"):
        story.append(_bars("Sentiment", [("Positive", se["positive"], GREEN), ("Negative", se["negative"], RED),
                                         ("Neutral", se["neutral"], GREY)]))
    if summary.get("messages"):
        story.append(Paragraph("Notes", h2))
        story += [Paragraph("- " + _safe(m), body) for m in summary["messages"]]
    story += [Paragraph("Model", h2),
              Paragraph("%s. Trained on: %s." % (_safe(model_card.get("model_name")), _safe(str(model_card.get("trained_on") or "").rstrip(". "))), body),
              Spacer(1, 6), Paragraph("<b>Important:</b> " + _safe(disclaimer) +
                                      " A \"Potentially Fake\" result means the wording resembles reviews the model learned from; it is not proof.", small)]
    doc.build(story)
    return buf.getvalue()
