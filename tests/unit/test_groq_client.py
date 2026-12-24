import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from groq import GroqError
from pydantic import SecretStr

from app.integrations.llm import groq_client
from app.integrations.llm.groq_client import (
    GroqAPIError,
    GroqClient,
    GroqConfigurationError,
    GroqResponseError,
)
from app.schemas.ai_analysis import AIAnalysisResult


@pytest.fixture
def groq_factory(monkeypatch: pytest.MonkeyPatch) -> Mock:
    sdk_client = Mock()
    sdk_factory = Mock(return_value=sdk_client)
    monkeypatch.setattr(groq_client, "Groq", sdk_factory)
    monkeypatch.setattr(
        groq_client,
        "settings",
        SimpleNamespace(
            groq_api_key=SecretStr("test-api-key"),
            groq_model="test-model",
            groq_proxy_url=None,
            groq_tls_version="1.2",
        ),
    )
    return sdk_factory


def make_completion(content: str | None) -> SimpleNamespace:
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
    )


def test_analyze_inquiry_returns_validated_result(groq_factory: Mock) -> None:
    expected = {
        "category": "Оплата",
        "priority": "high",
        "summary": "Клиент спрашивает о счёте.",
        "draft_response": "Пожалуйста, уточните номер счёта.",
    }
    sdk_client = groq_factory.return_value
    sdk_client.chat.completions.create.return_value = make_completion(
        json.dumps(expected, ensure_ascii=False)
    )

    result = GroqClient().analyze_inquiry("Вопрос по счёту")

    assert isinstance(result, AIAnalysisResult)
    assert result.category == expected["category"]
    assert result.priority == expected["priority"]
    assert result.summary == expected["summary"]
    assert result.draft_response == expected["draft_response"]
    groq_factory.assert_called_once_with(api_key="test-api-key", max_retries=0)
    sdk_client.close.assert_called_once_with()


def test_proxy_mode_uses_socks5_and_tls_12(
    groq_factory: Mock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    transport = Mock()
    httpx_factory = Mock(return_value=transport)
    monkeypatch.setattr(groq_client.httpx, "Client", httpx_factory)
    monkeypatch.setattr(
        groq_client,
        "settings",
        SimpleNamespace(
            groq_api_key=SecretStr("test-api-key"),
            groq_model="test-model",
            groq_proxy_url="socks5://127.0.0.1:10808",
            groq_tls_version="1.2",
        ),
    )
    sdk_client = groq_factory.return_value
    sdk_client.close.side_effect = transport.close
    sdk_client.chat.completions.create.return_value = make_completion(
        json.dumps(
            {
                "category": "Оплата",
                "priority": "low",
                "summary": "Вопрос об оплате.",
                "draft_response": "Уточните номер платежа.",
            },
            ensure_ascii=False,
        )
    )

    result = GroqClient().analyze_inquiry("Вопрос по оплате")

    assert isinstance(result, AIAnalysisResult)
    httpx_factory.assert_called_once()
    httpx_kwargs = httpx_factory.call_args.kwargs
    assert httpx_kwargs["proxy"] == "socks5://127.0.0.1:10808"
    assert httpx_kwargs["timeout"] == 30.0
    assert httpx_kwargs["verify"].minimum_version == groq_client.ssl.TLSVersion.TLSv1_2
    assert httpx_kwargs["verify"].maximum_version == groq_client.ssl.TLSVersion.TLSv1_2
    groq_factory.assert_called_once_with(
        api_key="test-api-key",
        max_retries=0,
        http_client=transport,
    )
    sdk_client.close.assert_called_once_with()
    transport.close.assert_called_once_with()


def test_unsupported_proxy_tls_version_raises_configuration_error(
    groq_factory: Mock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        groq_client,
        "settings",
        SimpleNamespace(
            groq_api_key=SecretStr("test-api-key"),
            groq_model="test-model",
            groq_proxy_url="socks5://127.0.0.1:10808",
            groq_tls_version="1.3",
        ),
    )

    with pytest.raises(GroqConfigurationError, match="GROQ_TLS_VERSION"):
        GroqClient()

    groq_factory.assert_not_called()


@pytest.mark.parametrize(
    "proxy_url",
    ["127.0.0.1:10808", "socks5://:10808"],
    ids=["missing-scheme", "missing-hostname"],
)
def test_invalid_proxy_url_raises_configuration_error_before_sdk_creation(
    proxy_url: str,
    groq_factory: Mock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        groq_client,
        "settings",
        SimpleNamespace(
            groq_api_key=SecretStr("test-api-key"),
            groq_model="test-model",
            groq_proxy_url=proxy_url,
            groq_tls_version="1.2",
        ),
    )

    with pytest.raises(GroqConfigurationError, match="GROQ_PROXY_URL"):
        GroqClient()

    groq_factory.assert_not_called()


def test_missing_api_key_raises_configuration_error(
    groq_factory: Mock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        groq_client,
        "settings",
        SimpleNamespace(groq_api_key=None, groq_model="test-model"),
    )

    with pytest.raises(GroqConfigurationError):
        GroqClient()

    groq_factory.assert_not_called()


def test_missing_model_raises_configuration_error(
    groq_factory: Mock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        groq_client,
        "settings",
        SimpleNamespace(
            groq_api_key=SecretStr("test-api-key"),
            groq_model=None,
        ),
    )

    with pytest.raises(GroqConfigurationError):
        GroqClient()

    groq_factory.assert_not_called()


def test_groq_error_is_wrapped_as_api_error(groq_factory: Mock) -> None:
    sdk_client = groq_factory.return_value
    sdk_client.chat.completions.create.side_effect = GroqError("mock API failure")

    with pytest.raises(GroqAPIError) as exc_info:
        GroqClient().analyze_inquiry("Текст обращения")

    assert isinstance(exc_info.value.__cause__, GroqError)
    sdk_client.close.assert_called_once_with()


def test_empty_response_raises_response_error(groq_factory: Mock) -> None:
    sdk_client = groq_factory.return_value
    sdk_client.chat.completions.create.return_value = make_completion(None)

    with pytest.raises(GroqResponseError, match="empty response"):
        GroqClient().analyze_inquiry("Текст обращения")


def test_invalid_json_raises_response_error(groq_factory: Mock) -> None:
    sdk_client = groq_factory.return_value
    sdk_client.chat.completions.create.return_value = make_completion("not-json")

    with pytest.raises(GroqResponseError, match="not valid JSON"):
        GroqClient().analyze_inquiry("Текст обращения")


def test_json_not_matching_schema_raises_response_error(groq_factory: Mock) -> None:
    invalid_data = {
        "category": "Оплата",
        "priority": "urgent",
        "summary": "Вопрос о счёте.",
        "draft_response": "Уточните номер счёта.",
    }
    sdk_client = groq_factory.return_value
    sdk_client.chat.completions.create.return_value = make_completion(
        json.dumps(invalid_data, ensure_ascii=False)
    )

    with pytest.raises(GroqResponseError, match="does not match"):
        GroqClient().analyze_inquiry("Текст обращения")


def test_request_contains_russian_prompt_context_and_original_message(
    groq_factory: Mock,
) -> None:
    sdk_client = groq_factory.return_value
    sdk_client.chat.completions.create.return_value = make_completion(
        json.dumps(
            {
                "category": "Доставка",
                "priority": "medium",
                "summary": "Вопрос о доставке.",
                "draft_response": "Уточните номер заказа.",
            },
            ensure_ascii=False,
        )
    )
    business_context = "Компания доставляет товары по будням."
    original_message = "Где мой заказ?"

    GroqClient().analyze_inquiry(original_message, business_context)

    request = sdk_client.chat.completions.create.call_args.kwargs
    system_prompt = request["messages"][0]["content"]
    user_message = request["messages"][1]["content"]
    assert "Проанализируй обращение клиента" in system_prompt
    assert "category" in system_prompt
    assert "priority" in system_prompt
    assert "summary" in system_prompt
    assert "draft_response" in system_prompt
    assert (
        "Значения category, summary и draft_response формируй только на"
        in system_prompt
    )
    assert "русском языке. Не смешивай русский и английский языки" in system_prompt
    assert business_context in user_message
    assert original_message in user_message
    assert "<business_context>" in user_message
    assert "</business_context>" in user_message
    assert "<original_customer_message>" in user_message
    assert "</original_customer_message>" in user_message


