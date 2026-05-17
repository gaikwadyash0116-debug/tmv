"""
Mock AI utilities for the Career Match Hub.
Uses simple Python set logic to compute realistic match scores.
"""
import re


COMMON_TECH_SKILLS = {
    "python", "django", "flask", "fastapi", "javascript", "typescript",
    "react", "angular", "vue", "node.js", "node", "express", "html", "css",
    "bootstrap", "tailwind", "sql", "mysql", "postgresql", "mongodb", "redis",
    "git", "github", "docker", "kubernetes", "aws", "azure", "gcp", "linux",
    "java", "spring", "c++", "c#", "go", "rust", "ruby", "php", "swift",
    "kotlin", "android", "ios", "ml", "ai", "tensorflow", "pytorch",
    "pandas", "numpy", "scikit-learn", "nlp", "rest", "graphql", "ci/cd",
    "jenkins", "selenium", "pytest", "jira", "agile", "scrum",
}

EDUCATION_LEVELS = ["phd", "m.tech", "mtech", "mba", "m.sc", "msc", "b.tech", "btech", "b.e", "be", "b.sc", "bsc", "diploma"]


def _tokenize(text):
    text = (text or "").lower()
    # split on commas, spaces, slashes, pipes
    tokens = re.split(r"[,;/|]+", text)
    return [t.strip() for t in tokens if t.strip()]


def parse_skill_list(text):
    """Return cleaned list of skills from free text."""
    tokens = _tokenize(text)
    cleaned = []
    for t in tokens:
        # remove leading bullets / dashes
        t = re.sub(r"^[\-\*\u2022\d\.\s]+", "", t).strip()
        if t and len(t) < 40:
            cleaned.append(t)
    return cleaned


def compute_match(user_skills_text, required_skills_text, experience_years=0, education_level=""):
    """
    Calculate a match score using set logic.
    Returns dict with:
      - match_score (0..100)
      - skills_match (0..50)
      - experience_score (0..30)
      - education_score (0..20)
      - matched_skills, missing_skills (lists)
    """
    user_set = {s.lower() for s in parse_skill_list(user_skills_text)}
    req_set = {s.lower() for s in parse_skill_list(required_skills_text)}

    if not req_set:
        return {
            "match_score": 0, "skills_match": 0, "experience_score": 0,
            "education_score": 0, "matched_skills": [], "missing_skills": [],
        }

    matched = sorted(user_set & req_set)
    missing = sorted(req_set - user_set)

    skills_ratio = len(matched) / max(1, len(req_set))
    skills_match = round(skills_ratio * 50)

    # Experience: 30 points max — scale 0 → 5+ years
    try:
        exp = float(experience_years)
    except (TypeError, ValueError):
        exp = 0
    experience_score = min(30, round((exp / 5.0) * 30))

    # Education: 20 points based on level
    edu = (education_level or "").lower()
    if any(k in edu for k in ["phd", "doctor"]):
        education_score = 20
    elif any(k in edu for k in ["m.tech", "mtech", "mba", "msc", "m.sc", "master"]):
        education_score = 18
    elif any(k in edu for k in ["b.tech", "btech", "b.e", "bsc", "b.sc", "bachelor"]):
        education_score = 16
    elif edu:
        education_score = 12
    else:
        education_score = 8

    match_score = skills_match + experience_score + education_score  # max 100
    return {
        "match_score": match_score,
        "skills_match": skills_match,
        "experience_score": experience_score,
        "education_score": education_score,
        "matched_skills": matched,
        "missing_skills": missing,
    }


def analyze_resume(text):
    """Extract skills, ATS score and recommendations from resume text."""
    tokens = set(_tokenize(text))
    detected = sorted(t for t in tokens if t in COMMON_TECH_SKILLS)

    # naive experience detection ("X years")
    exp_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:\+)?\s*(?:years|yrs)", (text or "").lower())
    experience_years = float(exp_match.group(1)) if exp_match else 0.0

    # education detection
    edu_found = ""
    lower = (text or "").lower()
    for lvl in EDUCATION_LEVELS:
        if lvl in lower:
            edu_found = lvl.upper()
            break

    # ATS score: combination of detected skills count, length, experience, education
    skills_pts = min(50, len(detected) * 5)
    length_pts = 20 if len(text or "") > 400 else (len(text or "") // 20)
    exp_pts = min(15, int(experience_years * 3))
    edu_pts = 15 if edu_found else 5
    ats = min(100, skills_pts + length_pts + exp_pts + edu_pts)

    # recommendations
    recs = []
    if len(detected) < 6:
        recs.append("Add more technical skills relevant to your target roles.")
    if experience_years < 1:
        recs.append("Highlight internships, freelance work or open-source contributions to boost experience.")
    if not edu_found:
        recs.append("Mention your highest education level (B.Tech / M.Tech / etc.) clearly.")
    if "project" not in lower:
        recs.append("List 2-3 major projects with measurable outcomes.")
    if not recs:
        recs.append("Your resume looks strong — keep it updated with recent work.")

    return {
        "ats_score": ats,
        "detected_skills": detected,
        "experience_years": experience_years,
        "education_level": edu_found,
        "recommendations": " ".join(recs),
    }


def recommend_missing_skills(user_skills, target_skills_pool):
    user_set = {s.lower() for s in user_skills}
    return sorted(s for s in target_skills_pool if s.lower() not in user_set)
