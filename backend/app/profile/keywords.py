"""Free fallback: match a fixed list of technology skills. Weak outside software and data."""

import re

from .models import ProfileData, Role

ROLES = {
    "Python Developer": ["python", "django", "flask", "fastapi", "sql"],
    "Backend Developer": ["python", "java", "node.js", "go", "php", "c#", ".net", "sql", "rest", "docker"],
    "Frontend Developer": ["javascript", "typescript", "react", "vue", "angular", "html", "css"],
    "Full Stack Developer": ["javascript", "react", "node.js", "sql", "html", "css", "php", "laravel"],
    "Mobile Developer": ["android", "ios", "kotlin", "swift", "flutter", "react native"],
    "Data Analyst": ["sql", "excel", "power bi", "tableau", "python", "statistics"],
    "Data Scientist": ["python", "machine learning", "pandas", "tensorflow", "pytorch", "statistics"],
    "DevOps Engineer": ["docker", "kubernetes", "aws", "azure", "terraform", "linux", "ci/cd", "jenkins"],
    "QA Engineer": ["testing", "selenium", "playwright", "cypress", "test automation", "postman"],
    "UI/UX Designer": ["figma", "photoshop", "illustrator", "wireframing", "prototyping"],
}


def _has(text: str, skill: str) -> bool:
    return re.search(rf"(?<![\w.]){re.escape(skill)}(?![\w+#])", text, re.I) is not None


def parse(text: str) -> ProfileData:
    skills = sorted({s for group in ROLES.values() for s in group if _has(text, s)})
    ranked = sorted(
        ((len(set(group) & set(skills)), title, group) for title, group in ROLES.items()),
        key=lambda item: (-item[0], item[1]),
    )
    roles = [
        Role(
            title=title,
            reason="Your CV mentions " + ", ".join(s for s in group if s in skills),
            missing_skills=[s for s in group if s not in skills][:4],
        )
        for count, title, group in ranked[:3]
        if count >= 2
    ]
    return ProfileData(
        headline="", seniority="", years_experience=None, location="", skills=skills,
        past_titles=[], education=[], languages=[], roles=roles,
    )
