"""PDF and DOCX rendering for CVs and application letters.

Both formats share one layout model (`cv_sections`) so they always contain the same information, and
both honour the CV's template (see STYLES). Note: the built-in PDF fonts (Helvetica, Times) cover Latin
characters only.
"""
from io import BytesIO
from xml.sax.saxutils import escape

from django.utils import timezone
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer

WATERMARK_TEXT = "INFINITE AI"

# key -> (default title, kind)
SECTIONS = {
    "professional_summary": ("Professional Profile", "text"),
    "skills": ("Key Skills", "inline"),
    "experience": ("Work Experience", "entries"),
    "education": ("Education", "entries"),
    "certifications": ("Certifications", "bullets"),
    "projects": ("Projects", "entries"),
    "languages": ("Languages", "inline"),
    "references": ("References", "entries"),
}
DEFAULT_ORDER = ["professional_summary", "skills", "experience", "education", "certifications", "projects",
                 "languages", "references"]

_SANS = dict(font="Helvetica", bold="Helvetica-Bold", italic="Helvetica-Oblique", docx_font="Calibri")
_SERIF = dict(font="Times-Roman", bold="Times-Bold", italic="Times-Italic", docx_font="Times New Roman")

# One entry per seeded template slug. Unknown slugs (and CVs without a template) use "modern".
STYLES = {
    "modern": dict(_SANS, accent="#1d4ed8", name_color="#172554", center=True, rule=False, upper=True,
                   size=9, order=DEFAULT_ORDER, titles={}),
    "corporate-classic": dict(_SERIF, accent="#111827", name_color="#111827", center=False, rule=True, upper=True,
                              size=10, titles={},
                              order=["professional_summary", "experience", "education", "skills", "certifications",
                                     "projects", "languages", "references"]),
    "graduate-starter": dict(_SANS, accent="#0f766e", name_color="#134e4a", center=True, rule=True, upper=True,
                             size=9.5, titles={},
                             order=["professional_summary", "education", "projects", "skills", "experience",
                                    "certifications", "languages", "references"]),
    "academic": dict(_SERIF, accent="#7f1d1d", name_color="#450a0a", center=False, rule=True, upper=False,
                     size=10, titles={"projects": "Research & Projects", "experience": "Experience"},
                     order=["professional_summary", "education", "experience", "projects", "certifications", "skills",
                            "languages", "references"]),
    "simple-ats": dict(_SANS, accent="#000000", name_color="#000000", center=False, rule=False, upper=True,
                       size=10, order=DEFAULT_ORDER, titles={}),
}


def get_style(slug):
    return STYLES.get(slug or "", STYLES["modern"])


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


def cv_sections(profile, content, style=None):
    """[(title, kind, data)] for every non-empty section, in the template's order. A key present in the
    generated content wins over the profile (so the AI may drop irrelevant items); a missing key falls
    back to the profile."""
    style = style or STYLES["modern"]
    out = []
    for key in style["order"]:
        default_title, kind = SECTIONS[key]
        title = style["titles"].get(key, default_title)
        value = content[key] if key in content else getattr(profile, key)
        if kind == "text":
            data = _s(value)
        elif kind in ("inline", "bullets"):
            data = [_s(v) for v in (value if isinstance(value, list) else [value]) if _s(v)]
        else:
            items = value if isinstance(value, list) else []
            data = [e for e in (_entry(i) for i in items if isinstance(i, dict))
                    if e["heading"] or e["body"] or e["bullets"]]
        if data:
            out.append((title, kind, data))
    return out


def letter_parts(profile, content):
    paragraphs = content.get("paragraphs") if isinstance(content.get("paragraphs"), list) else []
    return {
        "recipient": _s(content.get("recipient")) or "Hiring Manager",
        "recipient_address": _s(content.get("recipient_address")),
        "subject": _s(content.get("subject")) or "Application",
        "greeting": _s(content.get("greeting")) or "Dear Hiring Manager,",
        "paragraphs": [_s(p) for p in paragraphs if _s(p)],
        "closing": _s(content.get("closing")) or "Yours faithfully,",
        "signature": _s(content.get("signature")) or profile.full_name,
        # The date stamped when the letter was written (editable); older letters fall back to today.
        "date": _s(content.get("date")) or f"{timezone.localdate().day} {timezone.localdate():%B %Y}",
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


def make_pdf(profile, content, kind="cv", marked=True, email="", template=None):
    stl = get_style(template)
    out = BytesIO()
    doc = SimpleDocTemplate(out, pagesize=A4, rightMargin=48, leftMargin=48, topMargin=48, bottomMargin=48,
                            title=f"{profile.full_name or 'Document'}", author=profile.full_name or "")
    base = getSampleStyleSheet()["BodyText"]
    align = TA_CENTER if stl["center"] else TA_LEFT
    size = stl["size"]
    accent = colors.HexColor(stl["accent"])
    name = ParagraphStyle("NameCF", parent=base, fontName=stl["bold"], fontSize=21, leading=25, alignment=align,
                          textColor=colors.HexColor(stl["name_color"]), spaceAfter=4)
    contact = ParagraphStyle("ContactCF", parent=base, fontName=stl["font"], fontSize=size, leading=size + 3,
                             alignment=align)
    section = ParagraphStyle("SectionCF", parent=base, fontName=stl["bold"], fontSize=size + 1.5,
                             leading=size + 4, textColor=accent, spaceBefore=10, spaceAfter=3 if stl["rule"] else 5)
    body = ParagraphStyle("BodyCF", parent=base, fontName=stl["font"], fontSize=size, leading=size + 3, spaceAfter=4)
    head = ParagraphStyle("HeadCF", parent=body, fontName=stl["bold"])
    meta = ParagraphStyle("MetaCF", parent=body, fontName=stl["italic"], textColor=colors.HexColor("#475569"))
    bullet = ParagraphStyle("BulletCF", parent=body, leftIndent=12, bulletIndent=2, spaceAfter=2)
    letter = ParagraphStyle("LetterCF", parent=body, fontSize=10.5, leading=15, spaceAfter=8)
    letter_bold = ParagraphStyle("LetterBoldCF", parent=letter, fontName=stl["bold"])

    story = [Paragraph(_p(profile.full_name or "Your Name"), name)]
    if header_line(profile, email):
        story.append(Paragraph(_p(header_line(profile, email)), contact))
    if kind == "cv":
        story += [HRFlowable(width="100%", color=colors.HexColor("#cbd5e1")), Spacer(1, 6)]
        for title, skind, data in cv_sections(profile, content, stl):
            story.append(Paragraph(_p(title.upper() if stl["upper"] else title), section))
            if stl["rule"]:
                story.append(HRFlowable(width="100%", thickness=.6, color=accent, spaceAfter=4))
            if skind == "text":
                story.append(Paragraph(_p(data), body))
            elif skind == "inline":
                story.append(Paragraph(_p(", ".join(data)), body))
            elif skind == "bullets":
                story += [Paragraph(_p(b), bullet, bulletText="•") for b in data]
            else:
                for e in data:
                    if e["heading"]:
                        story.append(Paragraph(_p(e["heading"]), head))
                    if e["meta"]:
                        story.append(Paragraph(_p(e["meta"]), meta))
                    story += [Paragraph(_p(t), body) for t in e["body"]]
                    story += [Paragraph(_p(b), bullet, bulletText="•") for b in e["bullets"]]
    else:
        lp = letter_parts(profile, content)
        to = _join([lp["recipient"], lp["recipient_address"]], "\n")
        story += [Spacer(1, 18), Paragraph(_p(lp["date"]), letter), Paragraph(_p(to), letter),
                  Paragraph(_p(lp["subject"]), letter_bold), Paragraph(_p(lp["greeting"]), letter)]
        story += [Paragraph(_p(t), letter) for t in lp["paragraphs"]]
        story += [Paragraph(_p(lp["closing"]), letter), Spacer(1, 18), Paragraph(_p(lp["signature"]), letter)]

    mark = _watermark if marked else _no_mark  # ReportLab fails if the callback is None
    doc.build(story, onFirstPage=mark, onLaterPages=mark)
    out.seek(0)
    return out


# --- DOCX ------------------------------------------------------------------------------------
def _rgb(hex_color):
    return RGBColor.from_string(hex_color.lstrip("#").upper())


def make_docx(profile, content, kind="cv", marked=True, email="", template=None):
    stl = get_style(template)
    d = Document()
    for s in d.sections:
        s.top_margin = s.bottom_margin = Inches(.7)
        s.left_margin = s.right_margin = Inches(.8)
    normal = d.styles["Normal"]
    normal.font.name = stl["docx_font"]
    normal.font.size = Pt(10.5)
    d.core_properties.author = profile.full_name or ""
    d.core_properties.title = f"{profile.full_name or 'Document'} - {'CV' if kind == 'cv' else 'Application letter'}"
    if marked:
        d.sections[0].header.paragraphs[0].text = f"{WATERMARK_TEXT} - FREE VERSION (WATERMARKED)"

    p = d.add_paragraph()
    p.alignment = 1 if stl["center"] else 0
    r = p.add_run(profile.full_name or "Your Name")
    r.bold = True
    r.font.size = Pt(22)
    r.font.color.rgb = _rgb(stl["name_color"])
    if header_line(profile, email):
        d.add_paragraph(header_line(profile, email)).alignment = 1 if stl["center"] else 0

    if kind == "cv":
        for title, skind, data in cv_sections(profile, content, stl):
            h = d.add_heading(title.upper() if stl["upper"] else title, level=2)
            for run in h.runs:
                run.font.name = stl["docx_font"]
                run.font.color.rgb = _rgb(stl["accent"])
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
        for line in _join([lp["recipient"], lp["recipient_address"]], "\n").split("\n"):
            d.add_paragraph(line)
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