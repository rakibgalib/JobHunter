from typing import Literal

from pydantic import BaseModel, Field, field_validator

Site = Literal[
    "indeed", "linkedin", "glassdoor", "zip_recruiter", "bdjobs",
    "naukri", "bayt", "seek", "hellowork",
]
JobType = Literal["fulltime", "parttime", "contract", "internship", "temporary"]
Status = Literal["new", "saved", "applied", "interview", "offer", "rejected", "hidden"]


def _clean(values: list[str]) -> list[str]:
    return [v.strip() for v in values if v.strip()]


class Filters(BaseModel):
    search_terms: list[str] = Field(min_length=1, max_length=8)
    sites: list[Site] = Field(default=["indeed", "linkedin"], min_length=1)
    country: str = "usa"
    location: str = ""
    distance: int = Field(50, ge=0, le=500)
    job_types: list[JobType] = []
    remote_only: bool = False
    hours_old: int | None = Field(72, ge=1)
    results_wanted: int = Field(20, ge=1, le=100)
    include_keywords: list[str] = []
    exclude_keywords: list[str] = []
    exclude_companies: list[str] = []
    min_salary: float | None = Field(None, ge=0)  # per year
    salary_currency: str = "USD"
    hide_no_salary: bool = False
    visa_only: bool = False

    @field_validator("search_terms", "include_keywords", "exclude_keywords", "exclude_companies")
    @classmethod
    def strip_blanks(cls, values):
        return _clean(values)

    @field_validator("search_terms")
    @classmethod
    def need_a_term(cls, values):
        if not values:
            raise ValueError("add at least one search term")
        return values


class SearchIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    filters: Filters
    interval_hours: int = Field(0, ge=0, le=168)


class StatusIn(BaseModel):
    status: Status
