from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

Site = Literal[
    "indeed", "linkedin", "glassdoor", "zip_recruiter", "bdjobs",
    "naukri", "bayt", "seek", "hellowork", "jooble", "relocate_me", "remotive", "remoteok",
]
# any: no visa filter. open: drop jobs that rule out foreign hires.
# sponsors: keep only jobs that say they arrange the work permit or visa.
Visa = Literal["any", "open", "sponsors"]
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
    visa: Visa = "any"

    @model_validator(mode="before")
    @classmethod
    def older_searches(cls, data):
        # searches saved before "visa" replaced "visa_only"
        if isinstance(data, dict) and "visa_only" in data:
            data = dict(data)
            if data.pop("visa_only") and "visa" not in data:
                data["visa"] = "sponsors"
        return data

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
