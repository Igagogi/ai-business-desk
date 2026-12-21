from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.schemas.business_profile import BusinessProfileResponse, BusinessProfileUpdate


def test_business_profile_update_accepts_company_name_only() -> None:
    profile = BusinessProfileUpdate(company_name="Acme")

    assert profile.company_name == "Acme"


def test_business_profile_update_accepts_all_fields() -> None:
    profile = BusinessProfileUpdate(
        company_name="Acme",
        description="A customer support company.",
        industry="Customer support",
        services="Consulting",
        pricing="Based on the service plan.",
        working_hours="Weekdays, 9:00–18:00",
        policies="Refunds are reviewed individually.",
        faq="Frequently asked questions.",
        communication_style="Friendly and professional.",
    )

    assert profile.company_name == "Acme"
    assert profile.description == "A customer support company."
    assert profile.industry == "Customer support"
    assert profile.services == "Consulting"
    assert profile.pricing == "Based on the service plan."
    assert profile.working_hours == "Weekdays, 9:00–18:00"
    assert profile.policies == "Refunds are reviewed individually."
    assert profile.faq == "Frequently asked questions."
    assert profile.communication_style == "Friendly and professional."


def test_business_profile_update_requires_company_name() -> None:
    with pytest.raises(ValidationError):
        BusinessProfileUpdate()


def test_business_profile_update_rejects_empty_company_name() -> None:
    with pytest.raises(ValidationError):
        BusinessProfileUpdate(company_name="")


def test_business_profile_update_rejects_company_name_over_255_characters() -> None:
    with pytest.raises(ValidationError):
        BusinessProfileUpdate(company_name="A" * 256)


def test_business_profile_update_optional_fields_default_to_none() -> None:
    profile = BusinessProfileUpdate(company_name="Acme")

    assert profile.description is None
    assert profile.industry is None
    assert profile.services is None
    assert profile.pricing is None
    assert profile.working_hours is None
    assert profile.policies is None
    assert profile.faq is None
    assert profile.communication_style is None


@pytest.fixture
def orm_profile() -> SimpleNamespace:
    return SimpleNamespace(
        id=1,
        company_name="Acme",
        description="A customer support company.",
        industry="Customer support",
        services="Consulting",
        pricing="Based on the service plan.",
        working_hours="Weekdays, 9:00–18:00",
        policies="Refunds are reviewed individually.",
        faq="Frequently asked questions.",
        communication_style="Friendly and professional.",
        created_at=datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc),
        updated_at=datetime(2026, 1, 2, 12, 0, tzinfo=timezone.utc),
    )


def test_business_profile_response_validates_orm_like_object(
    orm_profile: SimpleNamespace,
) -> None:
    profile = BusinessProfileResponse.model_validate(orm_profile)

    assert isinstance(profile, BusinessProfileResponse)


def test_business_profile_response_maps_all_fields(
    orm_profile: SimpleNamespace,
) -> None:
    profile = BusinessProfileResponse.model_validate(orm_profile)

    assert profile.id == 1
    assert profile.company_name == "Acme"
    assert profile.description == "A customer support company."
    assert profile.industry == "Customer support"
    assert profile.services == "Consulting"
    assert profile.pricing == "Based on the service plan."
    assert profile.working_hours == "Weekdays, 9:00–18:00"
    assert profile.policies == "Refunds are reviewed individually."
    assert profile.faq == "Frequently asked questions."
    assert profile.communication_style == "Friendly and professional."
    assert profile.created_at == datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
    assert profile.updated_at == datetime(2026, 1, 2, 12, 0, tzinfo=timezone.utc)
