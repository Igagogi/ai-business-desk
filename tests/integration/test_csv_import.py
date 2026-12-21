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


def test_import_csv_persists_valid_inquiries_and_reports_skipped_rows(
    client: TestClient,
) -> None:
    response = client.post(
        "/api/v1/inquiries/import-csv",
        files={
            "file": (
                "inquiries.csv",
                "customer_name;message\nАлексей;  Нужна доставка  \n;   \n".encode(),
                "text/csv",
            )
        },
    )

    assert response.status_code == 200
    assert response.json() == {
        "imported_count": 1,
        "skipped_count": 1,
        "errors": [{"row_number": 3, "reason": "Пустое сообщение обращения."}],
    }
    inquiries = client.get("/api/v1/inquiries/").json()
    assert len(inquiries) == 1
    assert inquiries[0]["customer_name"] == "Алексей"
    assert inquiries[0]["message"] == "  Нужна доставка  "
    assert inquiries[0]["status"] == "new"
    assert inquiries[0]["category"] is None
    assert inquiries[0]["priority"] is None
    assert inquiries[0]["summary"] is None
    assert inquiries[0]["draft_response"] is None


def test_import_csv_rejects_missing_required_header(client: TestClient) -> None:
    response = client.post(
        "/api/v1/inquiries/import-csv",
        files={"file": ("inquiries.csv", b"customer_name\nAlex\n", "text/csv")},
    )

    assert response.status_code == 422


def test_import_csv_rejects_empty_and_malformed_files(client: TestClient) -> None:
    empty_response = client.post(
        "/api/v1/inquiries/import-csv",
        files={"file": ("empty.csv", b"", "text/csv")},
    )
    malformed_response = client.post(
        "/api/v1/inquiries/import-csv",
        files={
            "file": (
                "broken.csv",
                b'message\n"unclosed\n',
                "text/csv",
            )
        },
    )

    assert empty_response.status_code == 400
    assert malformed_response.status_code == 400


def test_import_csv_rejects_non_csv_extension(client: TestClient) -> None:
    response = client.post(
        "/api/v1/inquiries/import-csv",
        files={"file": ("inquiries.txt", b"message\nText\n", "text/plain")},
    )

    assert response.status_code == 415


def test_import_csv_rejects_files_over_size_limit(client: TestClient) -> None:
    response = client.post(
        "/api/v1/inquiries/import-csv",
        files={
            "file": (
                "large.csv",
                b"x" * (5 * 1024 * 1024 + 1),
                "text/csv",
            )
        },
    )

    assert response.status_code == 413


def test_import_csv_rejects_more_than_row_limit(client: TestClient) -> None:
    content = ("message\n" + "Request\n" * 1001).encode()
    response = client.post(
        "/api/v1/inquiries/import-csv",
        files={"file": ("many.csv", content, "text/csv")},
    )

    assert response.status_code == 422


def test_import_csv_route_is_not_interpreted_as_inquiry_id(client: TestClient) -> None:
    response = client.post(
        "/api/v1/inquiries/import-csv",
        files={"file": ("inquiries.csv", b"message\nText\n", "text/csv")},
    )

    assert response.status_code == 200
    assert response.json()["imported_count"] == 1
