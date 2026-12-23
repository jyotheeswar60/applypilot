"""Deterministic ATS readiness scorer and best-suited job title analyzer for Resume Maker.

Strictly grounded in the supplied resume data — never invents candidate skills or credentials.
"""

from __future__ import annotations

import re
from typing import Any

# Template parser-friendliness scores (out of 10)
TEMPLATE_ATS_SCORES: dict[str, tuple[int, str]] = {
    "classic_ats": (10, "Single-column monochrome layout — maximum compatibility with strict ATS parsers."),
    "modern_indigo": (9, "Single-column structured layout with clear section headings — strong ATS compatibility."),
    "minimal_slate": (9, "Clean single-column typography with standard headings — strong ATS compatibility."),
    "fresher_campus": (9, "Single-column layout highlighting education & projects — strong ATS compatibility."),
    "two_column_pro": (7, "Two-column sidebar looks sharp for recruiter emails; older ATS portals may prefer Classic ATS."),
}

# Curated Indian hiring role taxonomy: (title, core_skills, bonus_skills, keywords)
ROLE_TAXONOMY: list[tuple[str, list[str], list[str], list[str]]] = [
    (
        "Python Backend Developer",
        ["python", "sql", "fastapi", "django", "flask", "rest api", "postgresql"],
        ["docker", "redis", "celery", "aws", "git", "linux", "microservices"],
        ["backend", "api", "python", "server", "database"],
    ),
    (
        "Full Stack Developer",
        ["javascript", "typescript", "react", "node.js", "html", "css", "sql"],
        ["next.js", "python", "mongodb", "postgresql", "docker", "git", "tailwind", "rest api"],
        ["full stack", "fullstack", "web", "frontend", "backend"],
    ),
    (
        "Frontend Developer",
        ["html", "css", "javascript", "react", "typescript"],
        ["next.js", "tailwind", "redux", "vue", "angular", "figma", "git", "responsive"],
        ["frontend", "ui", "web", "browser", "spa"],
    ),
    (
        "Java Backend Developer",
        ["java", "spring", "spring boot", "sql", "rest api"],
        ["microservices", "hibernate", "maven", "kafka", "docker", "aws", "git", "kubernetes"],
        ["java", "spring", "enterprise", "backend"],
    ),
    (
        "Data Analyst",
        ["sql", "excel", "python", "power bi", "tableau"],
        ["pandas", "numpy", "statistics", "data visualization", "looker", "etl", "r"],
        ["analyst", "analytics", "dashboard", "reporting", "kpi", "insights"],
    ),
    (
        "Data Scientist / ML Engineer",
        ["python", "machine learning", "sql", "pandas", "numpy"],
        ["scikit-learn", "tensorflow", "pytorch", "nlp", "deep learning", "aws", "docker", "statistics"],
        ["ml", "model", "ai", "prediction", "data science", "llm"],
    ),
    (
        "AI / LLM Engineer",
        ["python", "openai", "llm", "langchain", "fastapi"],
        ["rag", "vector", "pytorch", "transformers", "docker", "prompt", "embeddings", "sql"],
        ["ai", "agent", "llm", "generative", "nlp", "genai"],
    ),
    (
        "DevOps / Cloud Engineer",
        ["docker", "kubernetes", "aws", "linux", "ci/cd"],
        ["terraform", "azure", "gcp", "jenkins", "github actions", "python", "bash", "ansible", "nginx"],
        ["devops", "cloud", "infrastructure", "deployment", "sre", "pipeline"],
    ),
    (
        "QA / Test Automation Engineer",
        ["selenium", "testing", "pytest", "cypress", "postman"],
        ["java", "python", "playwright", "api testing", "jira", "sql", "ci/cd", "manual testing"],
        ["qa", "quality", "automation", "test", "bug", "regression"],
    ),
    (
        "Mobile App Developer",
        ["flutter", "react native", "android", "kotlin", "swift"],
        ["dart", "firebase", "rest api", "git", "ios", "java", "typescript"],
        ["mobile", "app", "android", "ios", "play store"],
    ),
    (
        "Software Engineer (SDE)",
        ["python", "java", "c++", "javascript", "data structures", "algorithms", "sql"],
        ["git", "rest api", "docker", "system design", "aws", "react", "linux"],
        ["software", "engineer", "sde", "developer", "coding"],
    ),
    (
        "Business Analyst",
        ["sql", "excel", "requirements", "stakeholder", "power bi"],
        ["jira", "agile", "scrum", "tableau", "communication", "documentation", "product"],
        ["business", "requirement", "process", "brd", "client"],
    ),
    (
        "Product Manager",
        ["product", "roadmap", "agile", "analytics", "sql"],
        ["jira", "figma", "stakeholder", "user research", "kpi", "a/b testing", "communication"],
        ["product", "feature", "launch", "strategy", "growth"],
    ),
    (
        "UI/UX Designer",
        ["figma", "ui", "ux", "wireframing", "prototyping"],
        ["adobe xd", "sketch", "user research", "css", "html", "design system", "accessibility"],
        ["design", "designer", "usability", "visual", "prototype"],
    ),
    (
        "Cybersecurity Analyst",
        ["security", "linux", "networking", "siem", "vulnerability"],
        ["python", "owasp", "firewall", "penetration testing", "cloud security", "wireshark", "iso 27001"],
        ["cyber", "security", "soc", "incident", "compliance"],
    ),
    (
        "Technical Support / Cloud Support",
        ["linux", "sql", "troubleshooting", "communication", "networking"],
        ["aws", "jira", "python", "customer support", "itil", "ticketing", "windows"],
        ["support", "troubleshoot", "incident", "ticket", "sla"],
    ),
    (
        "Graduate Trainee / Software Intern",
        ["python", "java", "c", "c++", "javascript", "html", "sql"],
        ["git", "react", "communication", "problem solving", "data structures", "oop"],
        ["intern", "fresher", "graduate", "trainee", "campus", "b.tech", "b.e", "mca"],
    ),
]

_ACTION_VERBS = {
    "built",
    "developed",
    "designed",
    "created",
    "implemented",
    "led",
    "managed",
    "improved",
    "reduced",
    "increased",
    "optimized",
    "deployed",
    "automated",
    "launched",
    "analyzed",
    "delivered",
    "architected",
    "engineered",
    "streamlined",
    "migrated",
    "integrated",
    "tested",
    "resolved",
}

_STOP_WORDS = {
    "the", "and", "for", "with", "that", "this", "from", "will", "have", "has", "are", "was",
    "were", "your", "you", "our", "about", "into", "over", "more", "than", "such", "also",
    "able", "work", "working", "team", "years", "year", "experience", "role", "job", "using",
    "strong", "good", "knowledge", "skills", "skill", "ability", "required", "preferred",
    "plus", "must", "should", "need", "needs", "looking", "candidate", "candidates", "company",
    "responsibilities", "requirements", "qualifications", "degree", "bachelor", "master",
    "india", "remote", "hybrid", "onsite", "full", "time", "part", "build", "make", "help",
}


def _collect_resume_text(data: dict[str, Any]) -> tuple[str, list[str], list[str], list[str]]:
    skills_obj = data.get("skills") or {}
    tech = [str(s).strip() for s in (skills_obj.get("technical") or []) if str(s).strip()]
    soft = [str(s).strip() for s in (skills_obj.get("soft") or []) if str(s).strip()]

    exp_texts: list[str] = []
    for e in data.get("experience") or []:
        if isinstance(e, dict):
            exp_texts.append(f"{e.get('title', '')} {e.get('company', '')} {e.get('description', '')}")

    proj_texts: list[str] = []
    for p in data.get("projects") or []:
        if isinstance(p, dict):
            p_tech = " ".join(str(t) for t in (p.get("technologies") or []))
            proj_texts.append(f"{p.get('name', '')} {p_tech} {p.get('description', '')}")

    edu_texts: list[str] = []
    for ed in data.get("education") or []:
        if isinstance(ed, dict):
            edu_texts.append(f"{ed.get('degree', '')} {ed.get('institution', '')}")

    certs = " ".join(str(c) for c in (data.get("certifications") or []))
    achs = " ".join(str(a) for a in (data.get("achievements") or []))
    full_blob = " ".join(
        [
            str(data.get("full_name") or ""),
            str(data.get("summary") or ""),
            " ".join(tech),
            " ".join(soft),
            " ".join(exp_texts),
            " ".join(proj_texts),
            " ".join(edu_texts),
            certs,
            achs,
        ]
    ).lower()
    return full_blob, tech, soft, exp_texts + proj_texts


def _has_term(blob: str, skill_set: set[str], term: str) -> bool:
    t = term.lower().strip()
    if not t:
        return False
    if t in skill_set:
        return True
    if any(ch in t for ch in ("+", "#", ".", "/")):
        return t in blob
    return re.search(rf"(?<![a-z0-9]){re.escape(t)}(?![a-z0-9])", blob) is not None


def _extract_jd_keywords(target_title: str, jd_text: str) -> list[str]:
    """Extract meaningful technical terms & role keywords from a target title / job description."""
    combined = f"{target_title} {jd_text}".lower()
    if not combined.strip():
        return []

    known_terms: set[str] = set()
    for _, core, bonus, _ in ROLE_TAXONOMY:
        known_terms.update(core)
        known_terms.update(bonus)

    matched_known = sorted(
        term for term in known_terms if _has_term(combined, set(), term)
    )

    tokens = re.findall(r"[a-z][a-z0-9\+\#\.\-]{2,}", combined)
    freq: dict[str, int] = {}
    for tok in tokens:
        if tok in _STOP_WORDS or tok.isdigit():
            continue
        freq[tok] = freq.get(tok, 0) + 1

    extra = [
        tok
        for tok, count in sorted(freq.items(), key=lambda kv: (-kv[1], kv[0]))
        if (count >= 2 or tok in target_title.lower()) and tok not in matched_known
    ][:10]

    ordered = list(dict.fromkeys([*matched_known, *extra]))
    return ordered[:20]


def analyze_resume_ats(
    resume_data: dict[str, Any],
    template: str = "modern_indigo",
    target_job_title: str = "",
    job_description: str = "",
) -> dict[str, Any]:
    """Compute an explainable ATS readiness score (0-100) and top suited job titles."""
    blob, tech, soft, bullet_sources = _collect_resume_text(resume_data)
    all_skills_lower = {s.lower() for s in tech + soft}

    # 1. Contact Completeness (15 pts)
    contact_fields = [
        ("name", bool(str(resume_data.get("full_name") or "").strip())),
        ("email", bool(str(resume_data.get("email") or "").strip())),
        ("phone", bool(str(resume_data.get("phone") or "").strip())),
        ("city", bool(str(resume_data.get("current_city") or "").strip())),
    ]
    contact_present = sum(1 for _, ok in contact_fields if ok)
    contact_pts = round((contact_present / 4) * 15)

    # 2. Section Coverage (20 pts)
    has_summary = len(str(resume_data.get("summary") or "").strip()) >= 25
    has_skills = len(tech) + len(soft) >= 1
    has_exp_or_proj = bool(resume_data.get("experience")) or bool(resume_data.get("projects"))
    has_edu = bool(resume_data.get("education"))
    sec_count = sum([has_summary, has_skills, has_exp_or_proj, has_edu])
    section_pts = sec_count * 5

    # 3. Skill & Keyword Depth (20 pts)
    skill_total = len(tech) + len(soft)
    if skill_total >= 10:
        skill_pts = 20
    else:
        skill_pts = min(20, skill_total * 2)

    # 4. Measurable Impact & Action Verbs (15 pts)
    bullet_blob = " ".join(bullet_sources).lower()
    has_numbers = len(re.findall(r"\b\d+(?:\.\d+)?%?\+?\b", bullet_blob))
    verb_hits = sum(
        1 for v in _ACTION_VERBS if re.search(rf"\b{v}\b", bullet_blob)
    )
    impact_pts = min(8, has_numbers * 2) + min(7, verb_hits * 2)

    # 5. Template ATS Compatibility (10 pts)
    tpl_key = template if template in TEMPLATE_ATS_SCORES else "modern_indigo"
    tpl_pts, tpl_note = TEMPLATE_ATS_SCORES[tpl_key]

    # 6. Target Job / JD Alignment (20 pts)
    target_keywords = _extract_jd_keywords(target_job_title, job_description)
    matched_kw: list[str] = []
    missing_kw: list[str] = []
    if target_keywords:
        for kw in target_keywords:
            if _has_term(blob, all_skills_lower, kw):
                matched_kw.append(kw)
            else:
                missing_kw.append(kw)
        align_pts = round((len(matched_kw) / len(target_keywords)) * 20)
        align_detail = f"Matched {len(matched_kw)} of {len(target_keywords)} keywords from target role/JD."
    else:
        # Without a specific target JD, evaluate general depth (experience + projects + certs/achievements)
        extras = (
            (1 if resume_data.get("experience") else 0)
            + (1 if resume_data.get("projects") else 0)
            + (1 if resume_data.get("certifications") else 0)
            + (1 if resume_data.get("achievements") else 0)
        )
        align_pts = extras * 5
        align_detail = "Paste a target job title or JD to score exact keyword alignment."

    ats_score = max(0, min(100, contact_pts + section_pts + skill_pts + impact_pts + tpl_pts + align_pts))
    if ats_score >= 80:
        grade = "Strong ATS Ready"
    elif ats_score >= 65:
        grade = "Good"
    elif ats_score >= 45:
        grade = "Needs Work"
    else:
        grade = "Incomplete"

    # Best-suited job titles ranked strictly from resume skills/keywords
    scored_roles: list[dict[str, Any]] = []
    has_exp = bool(resume_data.get("experience"))
    for title, core, bonus, keywords in ROLE_TAXONOMY:
        matched_core = [s for s in core if _has_term(blob, all_skills_lower, s)]
        matched_bonus = [s for s in bonus if _has_term(blob, all_skills_lower, s)]
        kw_hits = [k for k in keywords if _has_term(blob, all_skills_lower, k)]

        core_ratio = len(matched_core) / max(len(core), 1)
        bonus_ratio = len(matched_bonus) / max(len(bonus), 1)
        kw_ratio = len(kw_hits) / max(len(keywords), 1)
        fit = round((core_ratio * 65 + bonus_ratio * 25 + kw_ratio * 10))
        if title == "Graduate Trainee / Software Intern" and not has_exp and has_edu:
            fit = min(98, fit + 12)
        fit = max(0, min(98, fit))

        all_matched = list(dict.fromkeys([*matched_core, *matched_bonus]))
        missing_core = [s for s in core if s not in matched_core]

        if all_matched:
            reason = f"Matches {', '.join(s.title() if len(s) > 3 else s.upper() for s in all_matched[:4])}."
        elif kw_hits:
            reason = f"Aligned with keywords: {', '.join(kw_hits[:3])}."
        else:
            reason = "Add relevant skills to improve fit for this role."

        scored_roles.append(
            {
                "title": title,
                "fit_score": fit,
                "matched_skills": [s.title() if len(s) > 3 else s.upper() for s in all_matched[:6]],
                "missing_skills": [s.title() if len(s) > 3 else s.upper() for s in missing_core[:4]],
                "reason": reason,
            }
        )

    scored_roles.sort(key=lambda r: (-r["fit_score"], r["title"]))
    best_roles = [r for r in scored_roles if r["fit_score"] > 0][:5]
    if not best_roles:
        best_roles = scored_roles[:3]

    # Actionable honest tips
    tips: list[str] = []
    missing_contact = [name for name, ok in contact_fields if not ok]
    if missing_contact:
        tips.append(f"Add missing contact details: {', '.join(missing_contact)}.")
    if not has_summary:
        tips.append("Write a concise 2–3 line Professional Summary highlighting your core strengths.")
    if skill_total < 6:
        tips.append("List at least 6–10 verified technical & soft skills relevant to your target roles.")
    if not has_exp_or_proj:
        tips.append("Add at least one work experience entry or project describing what you built.")
    if has_exp_or_proj and has_numbers == 0:
        tips.append("Include real measurable outcomes where known (e.g. users served, %, hours saved).")
    if has_exp_or_proj and verb_hits < 2:
        tips.append("Start bullet points with strong action verbs (Built, Developed, Automated, Improved).")
    if tpl_key == "two_column_pro":
        tips.append("For strict MNC/portal ATS uploads, also export using Classic ATS (10/10 parser score).")
    if missing_kw:
        tips.append(
            f"Target JD keywords not found on resume (only add if truly accurate): {', '.join(missing_kw[:5])}."
        )

    return {
        "ats_score": ats_score,
        "ats_grade": grade,
        "template": tpl_key,
        "template_ats_score": tpl_pts,
        "template_note": tpl_note,
        "breakdown": [
            {"label": "Contact Info", "score": contact_pts, "max_score": 15, "detail": f"{contact_present}/4 fields present."},
            {"label": "Section Coverage", "score": section_pts, "max_score": 20, "detail": f"{sec_count}/4 core sections filled."},
            {"label": "Skills & Keywords", "score": skill_pts, "max_score": 20, "detail": f"{skill_total} skills listed."},
            {"label": "Impact & Action Verbs", "score": impact_pts, "max_score": 15, "detail": f"{verb_hits} verbs, {has_numbers} metrics."},
            {"label": "Template Readability", "score": tpl_pts, "max_score": 10, "detail": tpl_note},
            {"label": "Role / JD Alignment", "score": align_pts, "max_score": 20, "detail": align_detail},
        ],
        "best_roles": best_roles,
        "target_job_title": target_job_title.strip(),
        "matched_keywords": matched_kw,
        "missing_keywords": missing_kw,
        "tips": tips[:6],
    }
