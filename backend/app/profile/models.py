from pydantic import BaseModel, Field


class Role(BaseModel):
    title: str
    reason: str
    missing_skills: list[str]


class ProfileData(BaseModel):
    """What Claude returns and what the user can edit."""

    headline: str
    seniority: str
    years_experience: float | None
    location: str
    skills: list[str]
    past_titles: list[str]
    education: list[str]
    languages: list[str]
    roles: list[Role]


class Profile(ProfileData):
    linkedin_url: str = Field("", max_length=300)
    method: str = "manual"  # claude | keywords | manual
