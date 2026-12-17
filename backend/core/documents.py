"""PDF and DOCX rendering for CVs and application letters.

Both formats share one layout model (`cv_sections`) so they always contain the same information.
Note: the built-in PDF font (Helvetica) covers Latin characters only.
"""
from io import BytesIO
from xml.sax.saxutils import escape

from django.utils import timezone
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer

WATERMARK_TEXT = "CAREERFORGE AI"
SECTIONS = [
    ("Professional Profile", "professional_summary", "text"),
    ("Key Skills", "skills", "inline"),
    ("Work Experience", "experience", "entries"),
    ("Education", "education", "entries"),
    ("Certifications", "certifications", "bullets"),
    ("Projects", "projects", "entries"),
    ("Languages", "languages", "inline"),
    ("References", "references", "entries"),
]


def _s(value):
    return "" if value is None else str(value).strip()


def _join(parts, sep):
    return sep.join(p for p in (_s(x) for x in parts) if p)


def header_line(profile, email=""):
    return _join([profile.phone, email, profile.location, profile.linkedin, profile.website], " | ")


def _entry(item):
    """Normalise one experience/education/project/reference dict into display parts."""
    primary = _s(item.get("role") or item.get("title") or item.get("degree") or item.get("name"))
    secondary = _s(item.get("company") or item.get("institution") or item.get("position"))
    if item.get("title") and item.get("role"):  # project: "Title — Role"
        primary, secondary = _s(item["title"]), _s(item["role"])
    if item.get("role") and item.get("company"):
        primary, secondary = _s(item["role"]), _s(item["company"])
    dates = _join([item.get("start_date"), item.get("end_date")], " – ")
    meta = _join([dates, item.get("location"), item.get("contact")], " | ")
    body = [_s(item.get(k)) for k in ("description", "details") if _s(item.get(k))]
    bullets = [_s(b) for b in (item.get("bullets") or []) if _s(b)] if isinstance(item.get("bullets"), list) else []
    return {"heading": _join([primary, secondary], " — "), "meta": meta, "body": body, "bullets": bullets}


def cv_sections(profile, content):
    """[(title, kind, data)] for every non-empty section. A key present in the generated content wins
    over the profile (so the AI may drop irrelevant items); a missing key falls back to the profile."""
    out = []
    for title, key, kind in SECTIONS:
        value = content[key] if key in content else getattr(profile, key)
        if kind == "text":
            data = _s(value)
        elif kind in ("inline", "bullets"):
            data = [_s(v) for v in (value if isinstance(value, list) else [value]) if _s(v)]
        else:
            items = value if isinstance(value, list) else []
            data = [e for e in (_entry(i) for i in items if isinstance(i, dict)) if e["heading"] or e["body"] or e["bullets"]]
        if data:
            out.append((title, kind, data))
    return out


def letter_parts(profile, content):
    paragraphs = content.get("paragraphs") if isinstance(content.get("paragraphs"), list) else []
    return {
        "recipient": _s(content.get("recipient")) or "Hiring Manager",
        "subject": _s(content.get("subject")) or "Application",
        "greeting": _s(content.get("greeting")) or "Dear Hiring Manager,",
        "paragraphs": [_s(p) for p in paragraphs if _s(p)],
        "closing": _s(content.get("closing")) or "Yours faithfully,",
        "signature": _s(content.get("signature")) or profile.full_name,
        "date": timezone.localdate().strftime("%d %B %Y").lstrip("0"),
    }


# --- PDF -------------------------------------------------------------------------------------
def _watermark(canvas, doc):
    width, height = canvas._pagesize
    canvas.saveState()
    canvas.setFont("Helvetica-Bold", 38)
    canvas.setFillColor(colors.Color(.82, .82, .82, alpha=.32))
    canvas.translate(width / 2, height / 2)
    canvas.rotate(35)
    canvas.drawCentredString(0, 0, WATERMARK_TEXT)
    canvas.restoreState()


def _no_mark(canvas, doc):
    pass


def _p(text):
    return escape(text).replace("\n", "<br/>")


def make_pdf(profile, content, kind="cv", marked=True, email=""):
    out = BytesIO()
    doc = SimpleDocTemplate(out, pagesize=A4, rightMargin=48, leftMargin=48, topMargin=48, bottomMargin=48,
                            title=f"{profile.full_name or 'Document'}", author=profile.full_name or "")
    st = getSampleStyleSheet()
    name = ParagraphStyle("NameCF", parent=st["Title"], fontName="Helvetica-Bold", fontSize=21, leading=25,
                          alignment=TA_CENTER, textColor=colors.HexColor("#172554"))
    contact = ParagraphStyle("ContactCF", parent=st["BodyText"], fontSize=9, leading=12, alignment=TA_CENTER)
    section = ParagraphStyle("SectionCF", parent=st["Heading2"], fontSize=10.5,
                             textColor=colors.HexColor("#1d4ed8"), spaceBefore=10, spaceAfter=5)
    body = ParagraphStyle("BodyCF", parent=st["BodyText"], fontSize=9, leading=12, spaceAfter=4)
    meta = ParagraphStyle("MetaCF", parent=body, textColor=colors.HexColor("#475569"))
    bullet = ParagraphStyle("BulletCF", parent=body, leftIndent=12, bulletIndent=2, spaceAfter=2)
    letter = ParagraphStyle("LetterCF", parent=body, fontSize=10.5, leading=15, spaceAfter=8)

    story = [Paragraph(_p(profile.full_name or "Your Name"), name)]
    if header_line(profile, email):
        story.append(Paragraph(_p(header_line(profile, email)), contact))
    if kind == "cv":
        story += [HRFlowable(width="100%", color=colors.HexColor("#cbd5e1")), Spacer(1, 6)]
        for title, skind, data in cv_sections(profile, content):
            story.append(Paragraph(_p(title.upper()), section))
            if skind == "text":
                story.append(Paragraph(_p(data), body))
            elif skind == "inline":
                story.append(Paragraph(_p(", ".join(data)), body))
            elif skind == "bullets":
                story += [Paragraph(_p(b), bullet, bulletText="•") for b in data]
            else:
                for e in data:
                    if e["heading"]:
                        story.append(Paragraph("<b>" + _p(e["heading"]) + "</b>", body))
                    if e["meta"]:
                        story.append(Paragraph(_p(e["meta"]), meta))
                    story += [Paragraph(_p(t), body) for t in e["body"]]
                    story += [Paragraph(_p(b), bullet, bulletText="•") for b in e["bullets"]]
    else:
        lp = letter_parts(profile, content)
        story += [Spacer(1, 18), Paragraph(_p(lp["date"]), letter), Paragraph(_p(lp["recipient"]), letter),
                  Paragraph("<b>" + _p(lp["subject"]) + "</b>", letter), Paragraph(_p(lp["greeting"]), letter)]
        story += [Paragraph(_p(t), letter) for t in lp["paragraphs"]]
        story += [Paragraph(_p(lp["closing"]), letter), Spacer(1, 18), Paragraph(_p(lp["signature"]), letter)]

    mark = _watermark if marked else _no_mark  # ReportLab fails if the callback is None
    doc.build(story, onFirstPage=mark, onLaterPages=mark)
    out.seek(0)
    return out


# --- DOCX ------------------------------------------------------------------------------------
def make_docx(profile, content, kind="cv", marked=True, email=""):
    d = Document()
    for s in d.sections:
        s.top_margin = s.bottom_margin = Inches(.7)
        s.left_margin = s.right_margin = Inches(.8)
    normal = d.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(10.5)
    d.core_properties.author = profile.full_name or ""
    d.core_properties.title = f"{profile.full_name or 'Document'} - {'CV' if kind == 'cv' else 'Application letter'}"
    if marked:
        d.sections[0].header.paragraphs[0].text = f"{WATERMARK_TEXT} - FREE VERSION (WATERMARKED)"

    p = d.add_paragraph()
    p.alignment = 1
    r = p.add_run(profile.full_name or "Your Name")
    r.bold = True
    r.font.size = Pt(22)
    r.font.color.rgb = RGBColor(23, 37, 84)
    if header_line(profile, email):
        d.add_paragraph(header_line(profile, email)).alignment = 1

    if kind == "cv":
        for title, skind, data in cv_sections(profile, content):
            h = d.add_heading(title, level=2)
            for run in h.runs:
                run.font.color.rgb = RGBColor(29, 78, 216)
            if skind == "text":
                d.add_paragraph(data)
            elif skind == "inline":
                d.add_paragraph(", ".join(data))
            elif skind == "bullets":
                for b in data:
                    d.add_paragraph(b, style="List Bullet")
            else:
                for e in data:
                    if e["heading"]:
                        d.add_paragraph().add_run(e["heading"]).bold = True
                    if e["meta"]:
                        m = d.add_paragraph().add_run(e["meta"])
                        m.italic = True
                        m.font.color.rgb = RGBColor(71, 85, 105)
                    for t in e["body"]:
                        d.add_paragraph(t)
                    for b in e["bullets"]:
                        d.add_paragraph(b, style="List Bullet")
    else:
        lp = letter_parts(profile, content)
        d.add_paragraph(lp["date"])
        d.add_paragraph(lp["recipient"])
        d.add_paragraph().add_run(lp["subject"]).bold = True
        d.add_paragraph(lp["greeting"])
        for t in lp["paragraphs"]:
            d.add_paragraph(t)
        d.add_paragraph(lp["closing"])
        d.add_paragraph(lp["signature"])

    out = BytesIO()
    d.save(out)
    out.seek(0)
    return out