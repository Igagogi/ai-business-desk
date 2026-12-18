from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from sqlalchemy.orm import Session

from app.schemas.ai_analysis import AIAnalysisResult
from app.services import ai_analysis


@pytest.fixture
def analysis_dependencies(
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[Mock, SimpleNamespace, Mock]:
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
    db.get.return_value = inquiry
    groq_client = Mock()
    groq_client.analyze_inquiry.return_value = AIAnalysisResult(
        category="Доставка",
        priority="medium",
        summary="Клиент спрашивает о статусе заказа.",
        draft_response="Уточните номер заказа.",
    )
    groq_client_class = Mock(return_value=groq_client)
    monkeypatch.setattr(ai_analysis, "GroqClient", groq_client_class)
    return db, inquiry, groq_client


def test_analyze_inquiry_saves_all_fields_and_status(
    analysis_dependencies: tuple[Mock, SimpleNamespace, Mock],
) -> None:
    db, inquiry, _ = analysis_dependencies

    result = ai_analysis.analyze_inquiry(db, inquiry.id)

    assert result is inquiry
    assert inquiry.category == "Доставка"
    assert inquiry.priority == "medium"
    assert inquiry.summary == "Клиент спрашивает о статусе заказа."
    assert inquiry.draft_response == "Уточните номер заказа."
    assert inquiry.status == "analyzed"
    db.commit.assert_called_once_with()
    db.rollback.assert_not_called()


def test_analyze_inquiry_raises_when_inquiry_is_missing(
    analysis_dependencies: tuple[Mock, SimpleNamespace, Mock],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db, _, groq_client = analysis_dependencies
    db.get.return_value = None
    groq_client_class = Mock()
    monkeypatch.setattr(ai_analysis, "GroqClient", groq_client_class)

    with pytest.raises(ai_analysis.InquiryNotFoundError, match="id 42"):
        ai_analysis.analyze_inquiry(db, 42)

    groq_client_class.assert_not_called()
    db.commit.assert_not_called()


def test_groq_error_does_not_save_analysis(
    analysis_dependencies: tuple[Mock, SimpleNamespace, Mock],
) -> None:
    db, inquiry, groq_client = analysis_dependencies
    groq_client.analyze_inquiry.side_effect = RuntimeError("Groq failed")

    with pytest.raises(RuntimeError, match="Groq failed"):
        ai_analysis.analyze_inquiry(db, inquiry.id)

    assert inquiry.category is None
    assert inquiry.priority is None
    assert inquiry.summary is None
    assert inquiry.draft_response is None
    assert inquiry.status == "new"
    db.commit.assert_not_called()
    db.rollback.assert_not_called()


def test_commit_error_rolls_back_and_is_reraised(
    analysis_dependencies: tuple[Mock, SimpleNamespace, Mock],
) -> None:
    db, _, _ = analysis_dependencies
    db.commit.side_effect = RuntimeError("Database commit failed")

    with pytest.raises(RuntimeError, match="Database commit failed"):
        ai_analysis.analyze_inquiry(db, 42)

    db.commit.assert_called_once_with()
    db.rollback.assert_called_once_with()


def test_business_context_is_forwarded_to_groq_client(
    analysis_dependencies: tuple[Mock, SimpleNamespace, Mock],
) -> None:
    db, inquiry, groq_client = analysis_dependencies
    business_context = "Компания оказывает услуги доставки."

    ai_analysis.analyze_inquiry(db, inquiry.id, business_context)

    groq_client.analyze_inquiry.assert_called_once_with(
        inquiry.message,
        business_context,
    )


def test_original_inquiry_message_is_forwarded_to_groq_client(
    analysis_dependencies: tuple[Mock, SimpleNamespace, Mock],
) -> None:
    db, inquiry, groq_client = analysis_dependencies

    ai_analysis.analyze_inquiry(db, inquiry.id)

    groq_client.analyze_inquiry.assert_called_once_with(inquiry.message, None)
