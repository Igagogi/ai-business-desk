from collections.abc import Iterator
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.session import get_db
from app.integrations.llm.cloudru_client import (
    AIAPIError,
    AIConfigurationError,
    AIResponseError,
)
from app.main import app
from app.models.business_profile import BusinessProfile
from app.models.inquiry import Inquiry  # noqa: F401
from app.schemas.ai_analysis import AIAnalysisResult
from app.services import ai_analysis as ai_analysis_service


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


def create_inquiry(session_factory: sessionmaker[Session]) -> Inquiry:
    with session_factory() as db:
        inquiry = Inquiry(
            customer_name="Alex",
            message="Где мой заказ?",
        )
        db.add(inquiry)
        db.commit()
        db.refresh(inquiry)
        return inquiry


def patch_cloudru_client(
    monkeypatch: pytest.MonkeyPatch,
    analyze_mock: Mock,
) -> Mock:
    cloudru_client = Mock()
    cloudru_client.analyze_inquiry = analyze_mock
    cloudru_client_factory = Mock(return_value=cloudru_client)
    monkeypatch.setattr(ai_analysis_service, "CloudRuClient", cloudru_client_factory)
    return cloudru_client_factory


def test_analyze_inquiry_endpoint_returns_saved_analysis(
    client: TestClient,
    db_session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    inquiry = create_inquiry(db_session_factory)
    original_message = inquiry.message
    result = AIAnalysisResult(
        category="Доставка",
        priority="medium",
        summary="Клиент спрашивает о заказе.",
        draft_response="Уточните номер заказа.",
    )
    analyze_mock = Mock(return_value=result)
    patch_cloudru_client(monkeypatch, analyze_mock)

    response = client.post(f"/api/v1/inquiries/{inquiry.id}/analyze")

    assert response.status_code == 200
    data = response.json()
    assert data["id"] == inquiry.id
    assert data["message"] == original_message
    assert data["category"] == result.category
    assert data["priority"] == result.priority
    assert data["summary"] == result.summary
    assert data["draft_response"] == result.draft_response
    assert data["status"] == "analyzed"

    with db_session_factory() as db:
        saved_inquiry = db.get(Inquiry, inquiry.id)
        assert saved_inquiry is not None
        assert saved_inquiry.message == original_message
        assert saved_inquiry.status == "analyzed"


def test_analyze_inquiry_endpoint_returns_404_for_missing_inquiry(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cloudru_client_factory = patch_cloudru_client(monkeypatch, Mock())

    response = client.post("/api/v1/inquiries/999/analyze")

    assert response.status_code == 404
    assert response.json()["detail"] == "Inquiry not found"
    cloudru_client_factory.assert_not_called()


@pytest.mark.parametrize(
    "service_error",
    [
        AIAPIError("private API details"),
        AIResponseError("private model response details"),
        AIConfigurationError("private configuration details"),
    ],
    ids=["cloudru-api-error", "invalid-model-response", "cloudru-configuration-error"],
)
def test_analyze_inquiry_endpoint_returns_503_for_cloudru_errors(
    client: TestClient,
    db_session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
    service_error: Exception,
) -> None:
    inquiry = create_inquiry(db_session_factory)
    analyze_mock = Mock(side_effect=service_error)
    patch_cloudru_client(monkeypatch, analyze_mock)

    response = client.post(f"/api/v1/inquiries/{inquiry.id}/analyze")

    assert response.status_code == 503
    assert response.json()["detail"] == "AI analysis is temporarily unavailable"
    assert "private" not in response.text


def test_analyze_inquiry_endpoint_logs_api_diagnostics_and_returns_503(
    client: TestClient,
    db_session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    inquiry = create_inquiry(db_session_factory)
    api_error = RuntimeError("upstream failure")
    api_error.status_code = 502  # type: ignore[attr-defined]
    api_error.request_id = "request-123"  # type: ignore[attr-defined]
    service_error = AIAPIError("Cloud.ru API request failed.")
    service_error.__cause__ = api_error
    patch_cloudru_client(monkeypatch, Mock(side_effect=service_error))

    response = client.post(f"/api/v1/inquiries/{inquiry.id}/analyze")

    assert response.status_code == 503
    assert response.json()["detail"] == "AI analysis is temporarily unavailable"
    assert (
        "AI analysis failed: type=AIAPIError status_code=502 "
        "request_id=request-123"
    ) in caplog.text
    assert "upstream failure" in caplog.text
    assert "request-123" not in response.text


def test_analyze_inquiry_endpoint_passes_original_message_to_cloudru(
    client: TestClient,
    db_session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    inquiry = create_inquiry(db_session_factory)
    original_message = inquiry.message
    analyze_mock = Mock(
        return_value=AIAnalysisResult(
            category="Доставка",
            priority="low",
            summary="Вопрос о доставке.",
            draft_response="Уточните детали обращения.",
        )
    )
    patch_cloudru_client(monkeypatch, analyze_mock)

    response = client.post(f"/api/v1/inquiries/{inquiry.id}/analyze")

    assert response.status_code == 200
    analyze_mock.assert_called_once_with(original_message, None)
    with db_session_factory() as db:
        saved_inquiry = db.get(Inquiry, inquiry.id)
        assert saved_inquiry is not None
        assert saved_inquiry.message == original_message


def test_analyze_inquiry_endpoint_passes_business_profile_context(
    client: TestClient,
    db_session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    inquiry = create_inquiry(db_session_factory)
    with db_session_factory() as db:
        db.add(
            BusinessProfile(
                id=1,
                company_name="Компания А",
                services="Доставка товаров",
                pricing="Доставка бесплатная",
                working_hours="Ежедневно с 9 до 18",
                policies="Возврат в течение 14 дней",
            )
        )
        db.commit()

    analyze_mock = Mock(
        return_value=AIAnalysisResult(
            category="Доставка",
            priority="medium",
            summary="Вопрос о заказе.",
            draft_response="Уточните номер заказа.",
        )
    )
    patch_cloudru_client(monkeypatch, analyze_mock)

    response = client.post(f"/api/v1/inquiries/{inquiry.id}/analyze")

    assert response.status_code == 200
    analyze_mock.assert_called_once()
    passed_message, business_context = analyze_mock.call_args.args
    assert passed_message == inquiry.message
    assert "Название компании: Компания А" in business_context
    assert "Услуги и продукты: Доставка товаров" in business_context
    assert "Цены и тарифы: Доставка бесплатная" in business_context
    assert "График работы: Ежедневно с 9 до 18" in business_context
    assert "Правила и условия: Возврат в течение 14 дней" in business_context
