"""ATS-friendly PDF (ReportLab) and DOCX (python-docx) generators with 5 distinct templates."""

from __future__ import annotations

import io
from typing import Any
from xml.sax.saxutils import escape

RESUME_TEMPLATES: list[dict[str, str]] = [
    {
        "id": "modern_indigo",
        "name": "Modern Executive",
        "tagline": "Bold indigo header band with crisp section dividers.",
        "best_for": "Software Engineers & Product Roles",
        "accent": "#312E81",
    },
    {
        "id": "classic_ats",
        "name": "Classic ATS",
        "tagline": "Ultra-clean single-column monochrome layout for strict ATS parsers.",
        "best_for": "MNCs, Consulting & Banking",
        "accent": "#111827",
    },
    {
        "id": "minimal_slate",
        "name": "Minimal Slate",
        "tagline": "Airy typography with subtle slate accent bars and generous spacing.",
        "best_for": "Startups, Design & Remote Roles",
        "accent": "#0F766E",
    },
    {
        "id": "two_column_pro",
        "name": "Two-Column Pro",
        "tagline": "Dark navy sidebar for contact & skills paired with a spacious main column.",
        "best_for": "Direct Recruiter Emails & Portfolios",
        "accent": "#1E293B",
    },
    {
        "id": "fresher_campus",
        "name": "Fresher & Campus",
        "tagline": "Spotlights Education & Projects right at the top with clean teal accents.",
        "best_for": "Graduates, Internships & Entry-Level",
        "accent": "#047857",
    },
]

TEMPLATE_IDS = {t["id"] for t in RESUME_TEMPLATES}


def _safe(val: Any) -> str:
    return escape(str(val or ""))


def _contact_line(data: dict[str, Any]) -> str:
    parts = [data.get("email"), data.get("phone"), data.get("current_city")]
    return "  |  ".join(str(p).strip() for p in parts if p and str(p).strip())


def generate_resume_docx(resume_data: dict[str, Any], template: str = "modern_indigo") -> bytes:
    """Generate a clean ATS-friendly DOCX resume styled for the selected template."""
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Inches, Pt, RGBColor

    tpl = template if template in TEMPLATE_IDS else "modern_indigo"
    hex_map = {
        "modern_indigo": (0x31, 0x2E, 0x81),
        "classic_ats": (0x11, 0x18, 0x27),
        "minimal_slate": (0x0F, 0x76, 0x6E),
        "two_column_pro": (0x1E, 0x29, 0x3B),
        "fresher_campus": (0x04, 0x78, 0x57),
    }
    accent = RGBColor(*hex_map[tpl])
    muted = RGBColor(0x4B, 0x55, 0x63)

    doc = Document()
    margin = 0.55 if tpl != "minimal_slate" else 0.7
    for section in doc.sections:
        section.top_margin = Inches(margin)
        section.bottom_margin = Inches(margin)
        section.left_margin = Inches(0.65)
        section.right_margin = Inches(0.65)

    name = str(resume_data.get("full_name") or "Candidate")
    p_name = doc.add_paragraph()
    p_name.alignment = WD_ALIGN_PARAGRAPH.CENTER if tpl == "classic_ats" else WD_ALIGN_PARAGRAPH.LEFT
    r_name = p_name.add_run(name)
    r_name.bold = True
    r_name.font.size = Pt(20 if tpl == "modern_indigo" else 18)
    r_name.font.color.rgb = accent

    c_line = _contact_line(resume_data)
    if c_line:
        p_c = doc.add_paragraph()
        p_c.alignment = WD_ALIGN_PARAGRAPH.CENTER if tpl == "classic_ats" else WD_ALIGN_PARAGRAPH.LEFT
        rc = p_c.add_run(c_line)
        rc.font.size = Pt(9.5)
        rc.font.color.rgb = muted

    def add_heading(title: str) -> None:
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(11)
        p.paragraph_format.space_after = Pt(3)
        run = p.add_run(title.upper())
        run.bold = True
        run.font.size = Pt(10.5)
        run.font.color.rgb = accent

    def add_summary() -> None:
        if resume_data.get("summary"):
            add_heading("Professional Summary")
            doc.add_paragraph(str(resume_data["summary"])).paragraph_format.space_after = Pt(4)

    def add_skills() -> None:
        skills = resume_data.get("skills") or {}
        tech = skills.get("technical") or []
        soft = skills.get("soft") or []
        if tech or soft:
            add_heading("Skills")
            if tech:
                p = doc.add_paragraph()
                p.add_run("Technical: ").bold = True
                p.add_run(", ".join(str(s) for s in tech))
            if soft:
                p = doc.add_paragraph()
                p.add_run("Soft Skills: ").bold = True
                p.add_run(", ".join(str(s) for s in soft))

    def add_roles(title: str, key: str) -> None:
        items = resume_data.get(key) or []
        if not items:
            return
        add_heading(title)
        for exp in items:
            role = exp.get("title") or "Role"
            comp = exp.get("company") or ""
            dates = " - ".join(str(x) for x in [exp.get("start_date"), exp.get("end_date")] if x)
            p = doc.add_paragraph()
            p.paragraph_format.space_after = Pt(1)
            p.add_run(f"{role}" + (f" — {comp}" if comp else "")).bold = True
            if dates:
                p.add_run(f"  ({dates})").font.color.rgb = muted
            if exp.get("description"):
                doc.add_paragraph(str(exp["description"]))
            for b in exp.get("highlights") or []:
                doc.add_paragraph(str(b), style="List Bullet")

    def add_projects() -> None:
        projects = resume_data.get("projects") or []
        if not projects:
            return
        add_heading("Projects")
        for proj in projects:
            pname = proj.get("name") or "Project"
            tech_list = ", ".join(str(t) for t in proj.get("technologies") or [])
            p = doc.add_paragraph()
            p.add_run(str(pname)).bold = True
            if tech_list:
                p.add_run(f"  [{tech_list}]").font.color.rgb = muted
            if proj.get("description"):
                doc.add_paragraph(str(proj["description"]))
            for b in proj.get("highlights") or []:
                doc.add_paragraph(str(b), style="List Bullet")

    def add_education() -> None:
        education = resume_data.get("education") or []
        if not education:
            return
        add_heading("Education")
        for edu in education:
            deg = edu.get("degree") or "Degree"
            inst = edu.get("institution") or ""
            years = " - ".join(str(x) for x in [edu.get("start_year"), edu.get("end_year")] if x)
            line = f"{deg}" + (f", {inst}" if inst else "") + (f" ({years})" if years else "")
            if edu.get("grade"):
                line += f" — {edu['grade']}"
            doc.add_paragraph(line)

    def add_list(title: str, key: str) -> None:
        items = resume_data.get(key) or []
        if items:
            add_heading(title)
            for item in items:
                doc.add_paragraph(str(item), style="List Bullet")

    if tpl == "fresher_campus":
        add_summary()
        add_education()
        add_projects()
        add_skills()
        add_roles("Internships", "internships")
        add_roles("Experience", "experience")
    else:
        add_summary()
        add_skills()
        add_roles("Experience", "experience")
        add_roles("Internships", "internships")
        add_projects()
        add_education()
    add_list("Certifications", "certifications")
    add_list("Achievements", "achievements")

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def generate_resume_pdf(resume_data: dict[str, Any], template: str = "modern_indigo") -> bytes:
    """Render one of 5 distinct, publication-grade PDF resume layouts via ReportLab."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import inch
    from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    tpl = template if template in TEMPLATE_IDS else "modern_indigo"
    buf = io.BytesIO()
    styles = getSampleStyleSheet()

    # Shared section builders
    def _build_main_flow(heading_color: colors.Color, body_size: float = 9.3, include_skills: bool = True, fresher_order: bool = False) -> list[Any]:
        h_style = ParagraphStyle(
            "H",
            parent=styles["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=10,
            textColor=heading_color,
            spaceBefore=9,
            spaceAfter=2,
        )
        b_style = ParagraphStyle("B", parent=styles["Normal"], fontSize=body_size, leading=body_size + 3.5, spaceAfter=3, textColor=colors.HexColor("#1F2937"))
        item_style = ParagraphStyle("I", parent=b_style, fontName="Helvetica-Bold", spaceAfter=1)
        bul_style = ParagraphStyle("BL", parent=b_style, leftIndent=11, bulletIndent=3, spaceAfter=1.5)

        out: list[Any] = []

        def sec(title: str) -> None:
            out.append(Paragraph(_safe(title.upper()), h_style))
            out.append(HRFlowable(width="100%", thickness=0.6 if tpl != "minimal_slate" else 0.4, color=heading_color if tpl != "minimal_slate" else colors.HexColor("#CBD5E1"), spaceAfter=4))

        def block_summary() -> None:
            if resume_data.get("summary"):
                sec("Professional Summary")
                out.append(Paragraph(_safe(resume_data["summary"]), b_style))

        def block_skills() -> None:
            if not include_skills:
                return
            skills = resume_data.get("skills") or {}
            tech = skills.get("technical") or []
            soft = skills.get("soft") or []
            if tech or soft:
                sec("Skills")
                if tech:
                    out.append(Paragraph(f"<b>Technical:</b> {_safe(', '.join(str(s) for s in tech))}", b_style))
                if soft:
                    out.append(Paragraph(f"<b>Soft Skills:</b> {_safe(', '.join(str(s) for s in soft))}", b_style))

        def block_roles(title: str, key: str) -> None:
            items = resume_data.get(key) or []
            if not items:
                return
            sec(title)
            for exp in items:
                role = _safe(exp.get("title") or "Role")
                comp = _safe(exp.get("company") or "")
                dates = " - ".join(_safe(x) for x in [exp.get("start_date"), exp.get("end_date")] if x)
                hdr = f"{role}" + (f" — {comp}" if comp else "") + (f"  <font color='#64748B'>({dates})</font>" if dates else "")
                out.append(Paragraph(hdr, item_style))
                if exp.get("description"):
                    out.append(Paragraph(_safe(exp["description"]), b_style))
                for b in exp.get("highlights") or []:
                    out.append(Paragraph(_safe(b), bul_style, bulletText="•"))
                out.append(Spacer(1, 2))

        def block_projects() -> None:
            projects = resume_data.get("projects") or []
            if not projects:
                return
            sec("Projects")
            for proj in projects:
                pname = _safe(proj.get("name") or "Project")
                tech_list = _safe(", ".join(str(t) for t in proj.get("technologies") or []))
                out.append(Paragraph(f"{pname}" + (f"  <font color='#64748B'>[{tech_list}]</font>" if tech_list else ""), item_style))
                if proj.get("description"):
                    out.append(Paragraph(_safe(proj["description"]), b_style))
                for b in proj.get("highlights") or []:
                    out.append(Paragraph(_safe(b), bul_style, bulletText="•"))

        def block_education() -> None:
            education = resume_data.get("education") or []
            if not education:
                return
            sec("Education")
            for edu in education:
                deg = _safe(edu.get("degree") or "Degree")
                inst = _safe(edu.get("institution") or "")
                years = " - ".join(_safe(x) for x in [edu.get("start_year"), edu.get("end_year")] if x)
                line = f"<b>{deg}</b>" + (f", {inst}" if inst else "") + (f" ({years})" if years else "")
                if edu.get("grade"):
                    line += f" — {_safe(edu['grade'])}"
                out.append(Paragraph(line, b_style))

        def block_list(title: str, key: str) -> None:
            items = resume_data.get(key) or []
            if items:
                sec(title)
                for item in items:
                    out.append(Paragraph(_safe(item), bul_style, bulletText="•"))

        if fresher_order:
            block_summary()
            block_education()
            block_projects()
            block_skills()
            block_roles("Internships", "internships")
            block_roles("Experience", "experience")
        else:
            block_summary()
            block_skills()
            block_roles("Experience", "experience")
            block_roles("Internships", "internships")
            block_projects()
            block_education()
        if include_skills:
            block_list("Certifications", "certifications")
        block_list("Achievements", "achievements")
        return out

    # ---------------- Template 4: Two-Column Pro ----------------
    if tpl == "two_column_pro":
        doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=0.35 * inch, rightMargin=0.35 * inch, topMargin=0.35 * inch, bottomMargin=0.35 * inch)
        side_name = ParagraphStyle("SN", parent=styles["Title"], fontName="Helvetica-Bold", fontSize=15, textColor=colors.white, alignment=0, leading=18, spaceAfter=6)
        side_h = ParagraphStyle("SH", parent=styles["Heading3"], fontName="Helvetica-Bold", fontSize=8.5, textColor=colors.HexColor("#93C5FD"), spaceBefore=12, spaceAfter=3)
        side_t = ParagraphStyle("ST", parent=styles["Normal"], fontSize=8.3, leading=11.5, textColor=colors.HexColor("#E2E8F0"), spaceAfter=2)

        left_flow: list[Any] = [Paragraph(_safe(resume_data.get("full_name") or "Candidate"), side_name)]
        for label in [resume_data.get("email"), resume_data.get("phone"), resume_data.get("current_city")]:
            if label:
                left_flow.append(Paragraph(_safe(label), side_t))

        skills = resume_data.get("skills") or {}
        if skills.get("technical"):
            left_flow.append(Paragraph("TECHNICAL SKILLS", side_h))
            for s in skills["technical"]:
                left_flow.append(Paragraph(f"• {_safe(s)}", side_t))
        if skills.get("soft"):
            left_flow.append(Paragraph("SOFT SKILLS", side_h))
            for s in skills["soft"]:
                left_flow.append(Paragraph(f"• {_safe(s)}", side_t))
        if resume_data.get("certifications"):
            left_flow.append(Paragraph("CERTIFICATIONS", side_h))
            for c in resume_data["certifications"]:
                left_flow.append(Paragraph(f"• {_safe(c)}", side_t))

        right_flow = _build_main_flow(colors.HexColor("#1E293B"), body_size=9.0, include_skills=False)
        table = Table([[left_flow, right_flow]], colWidths=[2.35 * inch, 5.2 * inch])
        table.setStyle(
            TableStyle([
                ("BACKGROUND", (0, 0), (0, 0), colors.HexColor("#0F172A")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (0, 0), 14),
                ("RIGHTPADDING", (0, 0), (0, 0), 12),
                ("TOPPADDING", (0, 0), (0, 0), 18),
                ("BOTTOMPADDING", (0, 0), (0, 0), 18),
                ("LEFTPADDING", (1, 0), (1, 0), 16),
                ("RIGHTPADDING", (1, 0), (1, 0), 6),
                ("TOPPADDING", (1, 0), (1, 0), 10),
            ])
        )
        doc.build([table])
        return buf.getvalue()

    # ---------------- Single-column templates ----------------
    margins = 0.65 * inch if tpl == "minimal_slate" else 0.52 * inch
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=margins, rightMargin=margins, topMargin=0.48 * inch, bottomMargin=0.48 * inch)
    story: list[Any] = []
    name_txt = _safe(resume_data.get("full_name") or "Candidate")
    c_line = _safe(_contact_line(resume_data))

    if tpl == "modern_indigo":
        accent = colors.HexColor("#312E81")
        hdr_tbl = Table(
            [[
                Paragraph(name_txt, ParagraphStyle("NI", fontName="Helvetica-Bold", fontSize=19, textColor=colors.white, spaceAfter=2)),
            ], [
                Paragraph(c_line, ParagraphStyle("CI", fontSize=8.8, textColor=colors.HexColor("#E0E7FF"))),
            ]],
            colWidths=[7.2 * inch],
        )
        hdr_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), accent),
            ("LEFTPADDING", (0, 0), (-1, -1), 14),
            ("RIGHTPADDING", (0, 0), (-1, -1), 14),
            ("TOPPADDING", (0, 0), (0, 0), 12),
            ("BOTTOMPADDING", (0, -1), (-1, -1), 12),
        ]))
        story.extend([hdr_tbl, Spacer(1, 8)])
        story.extend(_build_main_flow(accent))

    elif tpl == "classic_ats":
        accent = colors.HexColor("#111827")
        story.append(Paragraph(name_txt, ParagraphStyle("CA", fontName="Helvetica-Bold", fontSize=18, textColor=accent, alignment=1, spaceAfter=2)))
        if c_line:
            story.append(Paragraph(c_line, ParagraphStyle("CAC", fontSize=9, textColor=colors.HexColor("#374151"), alignment=1, spaceAfter=6)))
        story.append(HRFlowable(width="100%", thickness=1.0, color=accent, spaceAfter=6))
        story.extend(_build_main_flow(accent))

    elif tpl == "minimal_slate":
        accent = colors.HexColor("#0F766E")
        story.append(Paragraph(name_txt, ParagraphStyle("MS", fontName="Helvetica-Bold", fontSize=20, textColor=colors.HexColor("#0F172A"), spaceAfter=2)))
        if c_line:
            story.append(Paragraph(c_line, ParagraphStyle("MSC", fontSize=9, textColor=accent, spaceAfter=8)))
        story.append(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor("#CBD5E1"), spaceAfter=6))
        story.extend(_build_main_flow(accent, body_size=9.5))

    else:  # fresher_campus
        accent = colors.HexColor("#047857")
        story.append(Paragraph(name_txt, ParagraphStyle("FC", fontName="Helvetica-Bold", fontSize=19, textColor=accent, spaceAfter=2)))
        if c_line:
            story.append(Paragraph(c_line, ParagraphStyle("FCC", fontSize=9, textColor=colors.HexColor("#374151"), spaceAfter=6)))
        story.append(HRFlowable(width="100%", thickness=1.6, color=accent, spaceAfter=6))
        story.extend(_build_main_flow(accent, fresher_order=True))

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
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=0.8 * inch, rightMargin=0.8 * inch, topMargin=0.75 * inch, bottomMargin=0.75 * inch)
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("CLName", parent=styles["Title"], fontSize=15, alignment=0, textColor=colors.HexColor("#1E3A5F"), spaceAfter=12)
    body_style = ParagraphStyle("CLBody", parent=styles["Normal"], fontSize=10.5, leading=15, spaceAfter=10)

    story: list[Any] = []
    if candidate_name:
        story.append(Paragraph(_safe(candidate_name), title_style))
    for block in (cover_letter_text or "").split("\n\n"):
        cleaned = block.strip()
        if cleaned:
            story.append(Paragraph(_safe(cleaned).replace("\n", "<br/>"), body_style))
            story.append(Spacer(1, 2))
    doc.build(story)
    return buf.getvalue()
