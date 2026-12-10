"""Public deployment metadata: which institution is served and whether demo mode is on."""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, Field

from mealmind_api.modules.identity.deps import DbDep, SettingsDep
from mealmind_api.modules.institutions.service import get_active_institution

router = APIRouter(tags=["deployment"])


class InstitutionOut(BaseModel):
    slug: str
    name: str
    short_name: str
    timezone: str
    student_email_domains: list[str] = Field(
        description="Email domains (and their subdomains) that verify a student (ADR 0023)."
    )


class DeploymentOut(BaseModel):
    institution: InstitutionOut
    demo_mode: bool = Field(
        description="True when the generated synthetic demonstration dataset is shown. "
        "Always false in staging/production."
    )
    synthetic_datasets_visible: list[str] = Field(
        description="Synthetic datasets public pages may show; empty in production."
    )


@router.get("/deployment", response_model=DeploymentOut, summary="Institution and demo-mode status")
def deployment(db: DbDep, settings: SettingsDep) -> DeploymentOut:
    institution = get_active_institution(db, settings)
    return DeploymentOut(
        institution=InstitutionOut(
            slug=institution.slug,
            name=institution.name,
            short_name=institution.short_name,
            timezone=institution.timezone,
            student_email_domains=list(institution.student_email_domains),
        ),
        demo_mode=settings.demo_mode,
        synthetic_datasets_visible=list(settings.visible_synthetic_datasets),
    )
