import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.inquiry import Inquiry  # noqa: F401


@pytest.fixture
def client() -> TestClient:
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=test_engine)
    test_session_local = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=test_engine,
    )

    def override_get_db():
        with test_session_local() as db:
            yield db

    original_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(original_overrides)
        test_engine.dispose()


def test_create_inquiry_returns_created_inquiry(client: TestClient) -> None:
    response = client.post(
        "/api/v1/inquiries/",
        json={"customer_name": "Alex", "message": "Need assistance"},
    )

    assert response.status_code == 201
    data = response.json()
    assert data["id"] is not None
    assert data["customer_name"] == "Alex"
    assert data["message"] == "Need assistance"
    assert data["status"] == "new"
    assert data["category"] is None
    assert data["priority"] is None
    assert data["summary"] is None
    assert data["draft_response"] is None
    assert data["created_at"] is not None
    assert data["updated_at"] is not None


def test_create_inquiry_requires_message(client: TestClient) -> None:
    response = client.post("/api/v1/inquiries/", json={"customer_name": "Alex"})

    assert response.status_code == 422


def test_create_inquiry_rejects_long_customer_name(client: TestClient) -> None:
    response = client.post(
        "/api/v1/inquiries/",
        json={"customer_name": "A" * 256, "message": "Need assistance"},
    )

    assert response.status_code == 422


def test_get_inquiries_returns_list(client: TestClient) -> None:
    client.post(
        "/api/v1/inquiries/",
        json={"customer_name": "Alex", "message": "First request"},
    )
    client.post(
        "/api/v1/inquiries/",
        json={"customer_name": "Sam", "message": "Second request"},
    )

    response = client.get("/api/v1/inquiries/")

    assert response.status_code == 200
    data = response.json()
    assert len(data) == 2
    assert [item["message"] for item in data] == ["Second request", "First request"]
    assert [item["customer_name"] for item in data] == ["Sam", "Alex"]
    assert all(item["status"] == "new" for item in data)


def test_get_inquiry_returns_existing_record(client: TestClient) -> None:
    created = client.post(
        "/api/v1/inquiries/",
        json={"customer_name": "Alex", "message": "Need assistance"},
    ).json()

    response = client.get(f"/api/v1/inquiries/{created['id']}")

    assert response.status_code == 200
    data = response.json()
    assert data["id"] == created["id"]
    assert data["customer_name"] == "Alex"
    assert data["message"] == "Need assistance"
    assert data["status"] == "new"


def test_get_inquiry_returns_404_for_missing_record(client: TestClient) -> None:
    response = client.get("/api/v1/inquiries/999")

    assert response.status_code == 404
