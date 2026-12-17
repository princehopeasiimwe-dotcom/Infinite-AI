from io import BytesIO
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet,ParagraphStyle
from reportlab.lib.enums import TA_CENTER
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,HRFlowable
from xml.sax.saxutils import escape
from docx import Document
from docx.shared import Inches,Pt,RGBColor
def watermark(canvas,doc):
    canvas.saveState(); canvas.setFont("Helvetica-Bold",38); canvas.setFillColor(colors.Color(.82,.82,.82,alpha=.32)); canvas.translate(300,420); canvas.rotate(35); canvas.drawCentredString(0,0,"CAREERFORGE AI"); canvas.restoreState()
def make_pdf(profile,content,kind="cv",marked=True):
    out=BytesIO(); doc=SimpleDocTemplate(out,pagesize=A4,rightMargin=48,leftMargin=48,topMargin=48,bottomMargin=48); st=getSampleStyleSheet()
    st.add(ParagraphStyle(name="NameCF",parent=st["Title"],fontName="Helvetica-Bold",fontSize=21,leading=25,alignment=TA_CENTER,textColor=colors.HexColor("#172554")))
    st.add(ParagraphStyle(name="SectionCF",parent=st["Heading2"],fontSize=10.5,textColor=colors.HexColor("#1d4ed8"),spaceBefore=10,spaceAfter=5))
    st.add(ParagraphStyle(name="BodyCF",parent=st["BodyText"],fontSize=9,leading=12,spaceAfter=4))
    story=[]
    if kind=="cv":
        story=[Paragraph(escape(profile.full_name or "Your Name"),st["NameCF"]),Paragraph(escape(" | ".join(x for x in [profile.phone,profile.location,profile.linkedin,profile.website] if x)),st["BodyCF"]),HRFlowable(width="100%",color=colors.HexColor("#cbd5e1")),Spacer(1,8)]
        sections=[("Professional Profile",content.get("professional_summary") or profile.professional_summary),("Key Skills",content.get("skills") or profile.skills),("Work Experience",content.get("experience") or profile.experience),("Education",content.get("education") or profile.education),("Certifications",content.get("certifications") or profile.certifications),("Projects",content.get("projects") or profile.projects),("Languages",content.get("languages") or profile.languages),("References",content.get("references") or profile.references)]
        for title,value in sections:
            if not value: continue
            story.append(Paragraph(escape(title.upper()),st["SectionCF"]))
            vals=value if isinstance(value,list) else [value]
            for item in vals:
                if isinstance(item,dict):
                    heading=" — ".join(str(item.get(k,"")) for k in ("role","title","degree","institution","company") if item.get(k))
                    if heading: story.append(Paragraph("<b>"+escape(heading)+"</b>",st["BodyCF"]))
                    details=" | ".join(str(item.get(k,"")) for k in ("start_date","end_date","location") if item.get(k))
                    if details: story.append(Paragraph(escape(details),st["BodyCF"]))
                    if item.get("description"): story.append(Paragraph(escape(str(item["description"])),st["BodyCF"]))
                    for b in item.get("bullets",[]) if isinstance(item.get("bullets",[]),list) else []: story.append(Paragraph("• "+escape(str(b)),st["BodyCF"]))
                else: story.append(Paragraph(escape(str(item)),st["BodyCF"]))
    else:
        story=[Paragraph("<b>"+escape(profile.full_name or "Your Name")+"</b>",st["Normal"]),Paragraph(escape(" | ".join(x for x in [profile.phone,profile.location] if x)),st["Normal"]),Spacer(1,25),Paragraph(escape(content.get("recipient","Hiring Manager")),st["Normal"]),Spacer(1,14),Paragraph("<b>"+escape(content.get("subject","Application"))+"</b>",st["Normal"]),Spacer(1,14),Paragraph(escape(content.get("greeting","Dear Hiring Manager,")),st["BodyCF"])]
        story += [Paragraph(escape(p),st["BodyCF"]) for p in content.get("paragraphs",[])]
        story += [Paragraph(escape(content.get("closing","Yours faithfully,")),st["BodyCF"]),Paragraph(escape(content.get("signature",profile.full_name)),st["Normal"])]
    doc.build(story,onFirstPage=watermark if marked else None,onLaterPages=watermark if marked else None); out.seek(0); return out
def make_docx(profile,content,kind="cv",marked=True):
    d=Document(); s=d.sections[0]; s.top_margin=Inches(.65); s.bottom_margin=Inches(.65)
    p=d.add_paragraph(); p.alignment=1; r=p.add_run(profile.full_name or "Your Name"); r.bold=True; r.font.size=Pt(22); r.font.color.rgb=RGBColor(23,37,84)
    d.add_paragraph(" | ".join(x for x in [profile.phone,profile.location,profile.linkedin,profile.website] if x))
    if marked: d.add_paragraph("CAREERFORGE AI — FREE VERSION (WATERMARKED)").alignment=1
    if kind=="letter":
        d.add_paragraph(content.get("recipient","Hiring Manager")); d.add_paragraph(content.get("subject","Application")); d.add_paragraph(content.get("greeting","Dear Hiring Manager,"))
        for p in content.get("paragraphs",[]): d.add_paragraph(p)
        d.add_paragraph(content.get("closing","Yours faithfully,")); d.add_paragraph(content.get("signature",profile.full_name))
    else:
        sections=[("Professional Profile",content.get("professional_summary") or profile.professional_summary),("Key Skills",content.get("skills") or profile.skills),("Work Experience",content.get("experience") or profile.experience),("Education",content.get("education") or profile.education),("Certifications",content.get("certifications") or profile.certifications),("Projects",content.get("projects") or profile.projects),("Languages",content.get("languages") or profile.languages),("References",content.get("references") or profile.references)]
        for title,value in sections:
            if not value: continue
            h=d.add_heading(title,level=2)
            for run in h.runs: run.font.color.rgb=RGBColor(29,78,216)
            for item in value if isinstance(value,list) else [value]:
                if isinstance(item,dict):
                    heading=" — ".join(str(item.get(k,"")) for k in ("role","title","degree","institution","company") if item.get(k))
                    if heading: d.add_paragraph(heading,style="List Bullet")
                    if item.get("description"): d.add_paragraph(str(item["description"]))
                else: d.add_paragraph(str(item),style="List Bullet")
    out=BytesIO(); d.save(out); out.seek(0); return out
