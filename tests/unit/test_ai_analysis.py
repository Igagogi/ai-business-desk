from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from sqlalchemy.orm import Session

from app.integrations.llm.cloudru_client import (
    AIAPIError,
    AIConfigurationError,
    AIResponseError,
)
from app.models.business_profile import BusinessProfile
from app.models.inquiry import Inquiry
from app.schemas.ai_analysis import AIAnalysisResult
from app.services import ai_analysis


@pytest.fixture
def analysis_dependencies(
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[Mock, SimpleNamespace, SimpleNamespace, Mock, Mock]:
    db = Mock(spec=Session)
    inquiry = SimpleNamespace(
        id=42,
        message="Оригинальный текст обращения",
        category=None,
        priority=None,
        summary=None,
        draft_response=None,
        status="new",
    )
    profile = SimpleNamespace(
        id=1,
        company_name="Компания А",
        description="Описание компании",
        industry="Розничная торговля",
        services="Доставка товаров",
        pricing="Доставка бесплатная",
        working_hours="Ежедневно с 9 до 18",
        policies="Возврат в течение 14 дней",
        faq="Частые вопросы",
        communication_style="Вежливо и доброжелательно",
    )

    def get_record(model: type, record_id: int) -> SimpleNamespace | None:
        if model is Inquiry and record_id == inquiry.id:
            return inquiry
        if model is BusinessProfile and record_id == 1:
            return profile
        return None

    db.get.side_effect = get_record
    cloudru_client = Mock()
    cloudru_client.analyze_inquiry.return_value = AIAnalysisResult(
        category="Доставка",
        priority="medium",
        summary="Клиент спрашивает о статусе заказа.",
        draft_response="Уточните номер заказа.",
    )
    cloudru_client_class = Mock(return_value=cloudru_client)
    monkeypatch.setattr(ai_analysis, "CloudRuClient", cloudru_client_class)
    return db, inquiry, profile, cloudru_client, cloudru_client_class


def test_analyze_inquiry_saves_all_fields_and_status(
    analysis_dependencies: tuple[Mock, SimpleNamespace, SimpleNamespace, Mock, Mock],
) -> None:
    db, inquiry, _, _, _ = analysis_dependencies

    result = ai_analysis.analyze_inquiry(db, inquiry.id)

    assert result is inquiry
    assert inquiry.category == "Доставка"
    assert inquiry.priority == "medium"
    assert inquiry.summary == "Клиент спрашивает о статусе заказа."
    assert inquiry.draft_response == "Уточните номер заказа."
    assert inquiry.status == "analyzed"
    db.commit.assert_called_once_with()
    db.rollback.assert_not_called()
    analysis_dependencies[3].close.assert_called_once_with()


def test_analyze_inquiry_raises_when_inquiry_is_missing(
    analysis_dependencies: tuple[Mock, SimpleNamespace, SimpleNamespace, Mock, Mock],
) -> None:
    db, _, _, _, cloudru_client_class = analysis_dependencies
    db.get.side_effect = lambda model, record_id: None

    with pytest.raises(ai_analysis.InquiryNotFoundError, match="id 42"):
        ai_analysis.analyze_inquiry(db, 42)

    cloudru_client_class.assert_not_called()
    db.commit.assert_not_called()


@pytest.mark.parametrize(
    ("client_error", "expected_error"),
    [
        (AIAPIError("private API details"), AIAPIError),
        (AIConfigurationError("private configuration details"), AIConfigurationError),
        (AIResponseError("private response details"), AIResponseError),
    ],
)
def test_cloudru_error_does_not_save_analysis_and_closes_client(
    analysis_dependencies: tuple[Mock, SimpleNamespace, SimpleNamespace, Mock, Mock],
    client_error: Exception,
    expected_error: type[RuntimeError],
) -> None:
    db, inquiry, _, cloudru_client, _ = analysis_dependencies
    cloudru_client.analyze_inquiry.side_effect = client_error

    with pytest.raises(expected_error) as exc_info:
        ai_analysis.analyze_inquiry(db, inquiry.id)

    assert exc_info.value is client_error
    cloudru_client.close.assert_called_once_with()
    assert inquiry.category is None
    assert inquiry.priority is None
    assert inquiry.summary is None
    assert inquiry.draft_response is None
    assert inquiry.status == "new"
    db.commit.assert_not_called()
    db.rollback.assert_not_called()


def test_commit_error_rolls_back_and_is_reraised(
    analysis_dependencies: tuple[Mock, SimpleNamespace, SimpleNamespace, Mock, Mock],
) -> None:
    db, inquiry, _, _, _ = analysis_dependencies
    db.commit.side_effect = RuntimeError("Database commit failed")

    with pytest.raises(RuntimeError, match="Database commit failed"):
        ai_analysis.analyze_inquiry(db, inquiry.id)

    db.commit.assert_called_once_with()
    db.rollback.assert_called_once_with()


def test_business_profile_fields_are_in_business_context(
    analysis_dependencies: tuple[Mock, SimpleNamespace, SimpleNamespace, Mock, Mock],
) -> None:
    db, inquiry, _, cloudru_client, _ = analysis_dependencies

    ai_analysis.analyze_inquiry(db, inquiry.id)

    business_context = cloudru_client.analyze_inquiry.call_args.args[1]
    assert "Название компании: Компания А" in business_context
    assert "Услуги и продукты: Доставка товаров" in business_context
    assert "Цены и тарифы: Доставка бесплатная" in business_context
    assert "График работы: Ежедневно с 9 до 18" in business_context
    assert "Правила и условия: Возврат в течение 14 дней" in business_context


def test_missing_business_profile_uses_none_context(
    analysis_dependencies: tuple[Mock, SimpleNamespace, SimpleNamespace, Mock, Mock],
) -> None:
    db, inquiry, _, cloudru_client, _ = analysis_dependencies
    db.get.side_effect = lambda model, record_id: (
        inquiry if model is Inquiry and record_id == inquiry.id else None
    )

    ai_analysis.analyze_inquiry(db, inquiry.id)

    cloudru_client.analyze_inquiry.assert_called_once_with(inquiry.message, None)


def test_empty_profile_fields_are_excluded_from_context(
    analysis_dependencies: tuple[Mock, SimpleNamespace, SimpleNamespace, Mock, Mock],
) -> None:
    db, inquiry, profile, cloudru_client, _ = analysis_dependencies
    profile.description = None
    profile.industry = "   "
    profile.services = "Доставка товаров"
    profile.pricing = ""
    profile.working_hours = None
    profile.policies = "  "
    profile.faq = None
    profile.communication_style = ""

    ai_analysis.analyze_inquiry(db, inquiry.id)

    business_context = cloudru_client.analyze_inquiry.call_args.args[1]
    assert business_context == (
        "Название компании: Компания А\nУслуги и продукты: Доставка товаров"
    )
    assert "Описание компании" not in business_context
    assert "Сфера деятельности" not in business_context
    assert "Цены и тарифы" not in business_context
    assert "График работы" not in business_context
    assert "Правила и условия" not in business_context


def test_original_message_is_passed_without_changes(
    analysis_dependencies: tuple[Mock, SimpleNamespace, SimpleNamespace, Mock, Mock],
) -> None:
    db, inquiry, _, cloudru_client, _ = analysis_dependencies
    original_message = inquiry.message

    ai_analysis.analyze_inquiry(db, inquiry.id)

    cloudru_client.analyze_inquiry.assert_called_once()
    assert cloudru_client.analyze_inquiry.call_args.args[0] == original_message
    assert inquiry.message == original_message
