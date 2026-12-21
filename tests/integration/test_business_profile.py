from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.business_profile import BusinessProfile


@pytest.fixture
def db_session_factory() -> Iterator[sessionmaker[Session]]:
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=test_engine)
    test_session_factory = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=test_engine,
    )
    try:
        yield test_session_factory
    finally:
        test_engine.dispose()


@pytest.fixture
def client(
    db_session_factory: sessionmaker[Session],
) -> Iterator[TestClient]:
    def override_get_db() -> Iterator[Session]:
        with db_session_factory() as db:
            yield db

    original_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(original_overrides)


def profile_payload() -> dict[str, str]:
    return {
        "company_name": "Acme",
        "description": "Customer support company.",
        "industry": "Support",
        "services": "Consulting",
        "pricing": "By agreement",
        "working_hours": "Weekdays",
        "policies": "Standard policies",
        "faq": "Common questions",
        "communication_style": "Friendly",
    }


def test_get_business_profile_returns_404_when_missing(client: TestClient) -> None:
    response = client.get("/api/v1/business-profile")

    assert response.status_code == 404
    assert response.json()["detail"] == "Business profile not found"


def test_put_business_profile_creates_profile(client: TestClient) -> None:
    response = client.put(
        "/api/v1/business-profile",
        json=profile_payload(),
    )

    assert response.status_code == 200
    data = response.json()
    assert data["id"] == 1
    assert data["company_name"] == "Acme"
    assert data["description"] == "Customer support company."
    assert data["created_at"] is not None
    assert data["updated_at"] is not None


def test_get_business_profile_returns_created_profile(client: TestClient) -> None:
    client.put("/api/v1/business-profile", json=profile_payload())

    response = client.get("/api/v1/business-profile")

    assert response.status_code == 200
    assert response.json()["company_name"] == "Acme"
    assert response.json()["services"] == "Consulting"


def test_put_business_profile_updates_existing_profile(client: TestClient) -> None:
    client.put("/api/v1/business-profile", json=profile_payload())
    updated_payload = profile_payload()
    updated_payload["company_name"] = "Updated Acme"
    updated_payload["description"] = "Updated company description."

    response = client.put("/api/v1/business-profile", json=updated_payload)

    assert response.status_code == 200
    assert response.json()["id"] == 1
    assert response.json()["company_name"] == "Updated Acme"
    assert response.json()["description"] == "Updated company description."


def test_put_business_profile_clears_omitted_optional_fields(
    client: TestClient,
) -> None:
    client.put("/api/v1/business-profile", json=profile_payload())

    response = client.put(
        "/api/v1/business-profile",
        json={"company_name": "Acme Minimal"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["company_name"] == "Acme Minimal"
    for field in (
        "description",
        "industry",
        "services",
        "pricing",
        "working_hours",
        "policies",
        "faq",
        "communication_style",
    ):
        assert data[field] is None


def test_repeated_put_does_not_create_another_profile(
    client: TestClient,
    db_session_factory: sessionmaker[Session],
) -> None:
    first_response = client.put(
        "/api/v1/business-profile",
        json=profile_payload(),
    )
    second_payload = profile_payload()
    second_payload["company_name"] = "Updated Acme"
    second_response = client.put(
        "/api/v1/business-profile",
        json=second_payload,
    )

    assert first_response.status_code == 200
    assert second_response.status_code == 200
    with db_session_factory() as db:
        profile_count = db.scalar(
            select(func.count()).select_from(BusinessProfile)
        )
    assert profile_count == 1
    assert second_response.json()["id"] == 1


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"company_name": ""},
        {"company_name": "A" * 256},
    ],
    ids=["missing-company-name", "empty-company-name", "long-company-name"],
)
def test_put_business_profile_rejects_invalid_request(
    client: TestClient,
    payload: dict[str, str],
) -> None:
    response = client.put("/api/v1/business-profile", json=payload)

    assert response.status_code == 422
