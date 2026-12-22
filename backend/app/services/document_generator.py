"""ATS-friendly PDF (ReportLab) and DOCX (python-docx) resume and cover letter generators."""

from __future__ import annotations

import io
from typing import Any
from xml.sax.saxutils import escape


def generate_resume_docx(resume_data: dict[str, Any]) -> bytes:
    """Generate a clean, single-column ATS-friendly DOCX resume."""
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Inches, Pt, RGBColor

    doc = Document()
    for section in doc.sections:
        section.top_margin = Inches(0.55)
        section.bottom_margin = Inches(0.55)
        section.left_margin = Inches(0.65)
        section.right_margin = Inches(0.65)

    accent = RGBColor(0x1E, 0x3A, 0x5F)
    muted = RGBColor(0x4B, 0x55, 0x63)

    # Header
    name = resume_data.get("full_name") or "Candidate"
    p_name = doc.add_paragraph()
    p_name.alignment = WD_ALIGN_PARAGRAPH.LEFT
    r_name = p_name.add_run(str(name))
    r_name.bold = True
    r_name.font.size = Pt(18)
    r_name.font.color.rgb = accent

    contact_parts = [
        resume_data.get("email"),
        resume_data.get("phone"),
        resume_data.get("current_city"),
    ]
    contact_line = "  |  ".join(str(p) for p in contact_parts if p)
    if contact_line:
        p_contact = doc.add_paragraph()
        r_contact = p_contact.add_run(contact_line)
        r_contact.font.size = Pt(9.5)
        r_contact.font.color.rgb = muted

    def add_section_heading(title: str) -> None:
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(10)
        p.paragraph_format.space_after = Pt(3)
        run = p.add_run(title.upper())
        run.bold = True
        run.font.size = Pt(10.5)
        run.font.color.rgb = accent

    # Summary
    summary = resume_data.get("summary")
    if summary:
        add_section_heading("Professional Summary")
        p = doc.add_paragraph(str(summary))
        p.paragraph_format.space_after = Pt(4)

    # Skills
    skills = resume_data.get("skills") or {}
    tech = skills.get("technical") or []
    soft = skills.get("soft") or []
    if tech or soft:
        add_section_heading("Skills")
        if tech:
            p = doc.add_paragraph()
            p.add_run("Technical: ").bold = True
            p.add_run(", ".join(str(s) for s in tech))
        if soft:
            p = doc.add_paragraph()
            p.add_run("Soft Skills: ").bold = True
            p.add_run(", ".join(str(s) for s in soft))

    # Experience
    experience = resume_data.get("experience") or []
    if experience:
        add_section_heading("Experience")
        for exp in experience:
            title = exp.get("title") or "Role"
            company = exp.get("company") or ""
            dates = " - ".join(str(x) for x in [exp.get("start_date"), exp.get("end_date")] if x)
            p = doc.add_paragraph()
            p.paragraph_format.space_after = Pt(1)
            r = p.add_run(f"{title}" + (f" — {company}" if company else ""))
            r.bold = True
            if dates:
                p.add_run(f"  ({dates})").font.color.rgb = muted
            if exp.get("description"):
                doc.add_paragraph(str(exp["description"]))
            for bullet in exp.get("highlights") or []:
                doc.add_paragraph(str(bullet), style="List Bullet")

    # Internships
    internships = resume_data.get("internships") or []
    if internships:
        add_section_heading("Internships")
        for item in internships:
            title = item.get("title") or "Intern"
            company = item.get("company") or ""
            p = doc.add_paragraph()
            p.add_run(f"{title}" + (f" — {company}" if company else "")).bold = True
            if item.get("description"):
                doc.add_paragraph(str(item["description"]))
            for bullet in item.get("highlights") or []:
                doc.add_paragraph(str(bullet), style="List Bullet")

    # Projects
    projects = resume_data.get("projects") or []
    if projects:
        add_section_heading("Projects")
        for proj in projects:
            name = proj.get("name") or "Project"
            tech_list = ", ".join(str(t) for t in proj.get("technologies") or [])
            p = doc.add_paragraph()
            p.add_run(str(name)).bold = True
            if tech_list:
                p.add_run(f"  [{tech_list}]").font.color.rgb = muted
            if proj.get("description"):
                doc.add_paragraph(str(proj["description"]))
            for bullet in proj.get("highlights") or []:
                doc.add_paragraph(str(bullet), style="List Bullet")

    # Education
    education = resume_data.get("education") or []
    if education:
        add_section_heading("Education")
        for edu in education:
            degree = edu.get("degree") or "Degree"
            inst = edu.get("institution") or ""
            years = " - ".join(str(x) for x in [edu.get("start_year"), edu.get("end_year")] if x)
            line = f"{degree}" + (f", {inst}" if inst else "") + (f" ({years})" if years else "")
            if edu.get("grade"):
                line += f" — {edu['grade']}"
            doc.add_paragraph(line)

    # Certifications & Achievements
    certs = resume_data.get("certifications") or []
    if certs:
        add_section_heading("Certifications")
        for c in certs:
            doc.add_paragraph(str(c), style="List Bullet")

    achievements = resume_data.get("achievements") or []
    if achievements:
        add_section_heading("Achievements")
        for a in achievements:
            doc.add_paragraph(str(a), style="List Bullet")

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def generate_resume_pdf(resume_data: dict[str, Any]) -> bytes:
    """Generate a clean, single-column ATS-friendly PDF resume using ReportLab."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import inch
    from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=0.6 * inch,
        rightMargin=0.6 * inch,
        topMargin=0.55 * inch,
        bottomMargin=0.55 * inch,
    )

    styles = getSampleStyleSheet()
    accent = colors.HexColor("#1E3A5F")
    muted = colors.HexColor("#4B5563")

    name_style = ParagraphStyle("Name", parent=styles["Title"], fontSize=18, textColor=accent, alignment=0, spaceAfter=2)
    contact_style = ParagraphStyle("Contact", parent=styles["Normal"], fontSize=9, textColor=muted, spaceAfter=8)
    heading_style = ParagraphStyle("SecHead", parent=styles["Heading2"], fontSize=10.5, textColor=accent, spaceBefore=10, spaceAfter=3)
    body_style = ParagraphStyle("Body", parent=styles["Normal"], fontSize=9.5, leading=13, spaceAfter=3)
    bold_style = ParagraphStyle("BoldItem", parent=body_style, fontName="Helvetica-Bold", spaceAfter=1)
    bullet_style = ParagraphStyle("BulletItem", parent=body_style, leftIndent=12, bulletIndent=4, spaceAfter=2)

    story: list[Any] = []
    story.append(Paragraph(escape(str(resume_data.get("full_name") or "Candidate")), name_style))

    contact_parts = [resume_data.get("email"), resume_data.get("phone"), resume_data.get("current_city")]
    contact_line = "  |  ".join(escape(str(p)) for p in contact_parts if p)
    if contact_line:
        story.append(Paragraph(contact_line, contact_style))
    story.append(HRFlowable(width="100%", thickness=0.75, color=accent, spaceAfter=6))

    def section(title: str) -> None:
        story.append(Paragraph(escape(title.upper()), heading_style))
        story.append(HRFlowable(width="100%", thickness=0.35, color=colors.HexColor("#CBD5E1"), spaceAfter=4))

    if resume_data.get("summary"):
        section("Professional Summary")
        story.append(Paragraph(escape(str(resume_data["summary"])), body_style))

    skills = resume_data.get("skills") or {}
    tech = skills.get("technical") or []
    soft = skills.get("soft") or []
    if tech or soft:
        section("Skills")
        if tech:
            story.append(Paragraph(f"<b>Technical:</b> {escape(', '.join(str(s) for s in tech))}", body_style))
        if soft:
            story.append(Paragraph(f"<b>Soft Skills:</b> {escape(', '.join(str(s) for s in soft))}", body_style))

    for sec_title, key in [("Experience", "experience"), ("Internships", "internships")]:
        items = resume_data.get(key) or []
        if items:
            section(sec_title)
            for exp in items:
                title = escape(str(exp.get("title") or "Role"))
                company = escape(str(exp.get("company") or ""))
                dates = " - ".join(escape(str(x)) for x in [exp.get("start_date"), exp.get("end_date")] if x)
                header = f"{title}" + (f" — {company}" if company else "") + (f" ({dates})" if dates else "")
                story.append(Paragraph(header, bold_style))
                if exp.get("description"):
                    story.append(Paragraph(escape(str(exp["description"])), body_style))
                for b in exp.get("highlights") or []:
                    story.append(Paragraph(escape(str(b)), bullet_style, bulletText="•"))
                story.append(Spacer(1, 3))

    projects = resume_data.get("projects") or []
    if projects:
        section("Projects")
        for proj in projects:
            name = escape(str(proj.get("name") or "Project"))
            tech_list = escape(", ".join(str(t) for t in proj.get("technologies") or []))
            story.append(Paragraph(f"{name}" + (f" [{tech_list}]" if tech_list else ""), bold_style))
            if proj.get("description"):
                story.append(Paragraph(escape(str(proj["description"])), body_style))
            for b in proj.get("highlights") or []:
                story.append(Paragraph(escape(str(b)), bullet_style, bulletText="•"))

    education = resume_data.get("education") or []
    if education:
        section("Education")
        for edu in education:
            degree = escape(str(edu.get("degree") or "Degree"))
            inst = escape(str(edu.get("institution") or ""))
            years = " - ".join(escape(str(x)) for x in [edu.get("start_year"), edu.get("end_year")] if x)
            line = f"{degree}" + (f", {inst}" if inst else "") + (f" ({years})" if years else "")
            if edu.get("grade"):
                line += f" — {escape(str(edu['grade']))}"
            story.append(Paragraph(line, body_style))

    for sec_title, key in [("Certifications", "certifications"), ("Achievements", "achievements")]:
        items = resume_data.get(key) or []
        if items:
            section(sec_title)
            for item in items:
                story.append(Paragraph(escape(str(item)), bullet_style, bulletText="•"))

    doc.build(story)
    return buf.getvalue()


def generate_cover_letter_docx(cover_letter_text: str, candidate_name: str = "") -> bytes:
    from docx import Document
    from docx.shared import Inches, Pt

    doc = Document()
    for section in doc.sections:
        section.top_margin = Inches(0.8)
        section.bottom_margin = Inches(0.8)
        section.left_margin = Inches(0.85)
        section.right_margin = Inches(0.85)

    if candidate_name:
        p = doc.add_paragraph()
        r = p.add_run(candidate_name)
        r.bold = True
        r.font.size = Pt(14)

    for block in (cover_letter_text or "").split("\n\n"):
        cleaned = block.strip()
        if cleaned:
            p = doc.add_paragraph(cleaned)
            p.paragraph_format.space_after = Pt(8)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def generate_cover_letter_pdf(cover_letter_text: str, candidate_name: str = "") -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import inch
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=0.8 * inch,
        rightMargin=0.8 * inch,
        topMargin=0.75 * inch,
        bottomMargin=0.75 * inch,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("CLName", parent=styles["Title"], fontSize=15, alignment=0, textColor=colors.HexColor("#1E3A5F"), spaceAfter=12)
    body_style = ParagraphStyle("CLBody", parent=styles["Normal"], fontSize=10.5, leading=15, spaceAfter=10)

    story: list[Any] = []
    if candidate_name:
        story.append(Paragraph(escape(candidate_name), title_style))
    for block in (cover_letter_text or "").split("\n\n"):
        cleaned = block.strip()
        if cleaned:
            story.append(Paragraph(escape(cleaned).replace("\n", "<br/>"), body_style))
            story.append(Spacer(1, 2))
    doc.build(story)
    return buf.getvalue()
