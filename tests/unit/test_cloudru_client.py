import json
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest
from openai import APIError
from pydantic import SecretStr

from app.integrations.llm import cloudru_client
from app.integrations.llm.cloudru_client import (
    AIAPIError,
    AIConfigurationError,
    AIResponseError,
    CloudRuClient,
)
from app.schemas.ai_analysis import AIAnalysisResult


@pytest.fixture
def openai_factory(monkeypatch: pytest.MonkeyPatch) -> Mock:
    sdk_client = Mock()
    sdk_factory = Mock(return_value=sdk_client)
    monkeypatch.setattr(cloudru_client, "OpenAI", sdk_factory)
    monkeypatch.setattr(
        cloudru_client,
        "settings",
        SimpleNamespace(
            cloudru_api_key=SecretStr("test-api-key"),
            cloudru_model="test-model",
            cloudru_base_url="https://foundation-models.api.cloud.ru/v1",
        ),
    )
    return sdk_factory


def make_completion(content: str | None) -> SimpleNamespace:
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
    )


def valid_json() -> str:
    return json.dumps(
        {
            "category": "Доставка",
            "priority": "medium",
            "summary": "Вопрос о доставке.",
            "draft_response": "Уточните номер заказа.",
        },
        ensure_ascii=False,
    )


def test_client_uses_cloudru_settings_and_timeout(openai_factory: Mock) -> None:
    client = CloudRuClient()

    openai_factory.assert_called_once_with(
        api_key="test-api-key",
        base_url="https://foundation-models.api.cloud.ru/v1",
        max_retries=0,
        timeout=30.0,
    )
    client.close()


def test_request_uses_strict_json_schema(openai_factory: Mock) -> None:
    sdk_client = openai_factory.return_value
    sdk_client.chat.completions.create.return_value = make_completion(valid_json())
    client = CloudRuClient()

    client.analyze_inquiry("Где мой заказ?", "Компания А")

    request = sdk_client.chat.completions.create.call_args.kwargs
    output_format = request["response_format"]
    assert output_format["type"] == "json_schema"
    assert output_format["json_schema"]["strict"] is True
    schema = output_format["json_schema"]["schema"]
    assert schema["additionalProperties"] is False
    assert schema["required"] == ["category", "priority", "summary", "draft_response"]
    assert schema["properties"]["priority"]["enum"] == ["low", "medium", "high"]
    assert schema["properties"]["category"]["enum"] == [
        "Заказ",
        "Доставка",
        "Оплата",
        "Возврат и обмен",
        "Качество товара",
        "Консультация",
        "Жалоба",
        "Благодарность",
        "Другое",
    ]
    system_prompt = request["messages"][0]["content"]
    assert "Выбери ровно одну категорию из фиксированного списка" in system_prompt
    assert "10–20 слов" in system_prompt
    normalized_prompt = system_prompt.replace("–", "-")
    assert "2-4 коротких предложений" in normalized_prompt
    assert "Все пользовательские текстовые значения" in system_prompt
    assert "Не придумывай факты, номера заказов, сроки доставки" in system_prompt
    user_message = request["messages"][1]["content"]
    assert "Компания А" in user_message
    assert "Где мой заказ?" in user_message
    client.close()


def test_valid_response_returns_analysis_result(openai_factory: Mock) -> None:
    sdk_client = openai_factory.return_value
    sdk_client.chat.completions.create.return_value = make_completion(valid_json())
    client = CloudRuClient()

    result = client.analyze_inquiry("Где мой заказ?")

    assert result == AIAnalysisResult(
        category="Доставка",
        priority="medium",
        summary="Вопрос о доставке.",
        draft_response="Уточните номер заказа.",
    )
    client.close()


@pytest.mark.parametrize(
    ("content", "error_match"),
    [(None, "empty response"), ("not-json", "not valid JSON")],
)
def test_empty_or_invalid_json_raises_response_error(
    openai_factory: Mock,
    content: str | None,
    error_match: str,
) -> None:
    openai_factory.return_value.chat.completions.create.return_value = make_completion(
        content
    )
    client = CloudRuClient()

    with pytest.raises(AIResponseError, match=error_match):
        client.analyze_inquiry("Текст обращения")

    client.close()


def test_pydantic_validation_error_is_wrapped(openai_factory: Mock) -> None:
    invalid_data = {
        "category": "Оплата",
        "priority": "urgent",
        "summary": "Вопрос об оплате.",
        "draft_response": "Уточните платёж.",
    }
    openai_factory.return_value.chat.completions.create.return_value = make_completion(
        json.dumps(invalid_data, ensure_ascii=False)
    )
    client = CloudRuClient()

    with pytest.raises(AIResponseError, match="does not match"):
        client.analyze_inquiry("Текст обращения")

    client.close()


@pytest.mark.parametrize("category", ["delivery_status_inquiry", "Delivery"])
def test_unknown_category_is_wrapped_as_response_error(
    openai_factory: Mock,
    category: str,
) -> None:
    invalid_data = {
        "category": category,
        "priority": "medium",
        "summary": "Клиент спрашивает о статусе доставки заказа.",
        "draft_response": "Подскажите, пожалуйста, номер заказа.",
    }
    openai_factory.return_value.chat.completions.create.return_value = make_completion(
        json.dumps(invalid_data, ensure_ascii=False)
    )
    client = CloudRuClient()

    with pytest.raises(AIResponseError, match="does not match"):
        client.analyze_inquiry("Когда доставят мой заказ?")

    client.close()


def test_api_error_is_wrapped(openai_factory: Mock) -> None:
    request = httpx.Request("POST", "https://foundation-models.api.cloud.ru/v1")
    openai_factory.return_value.chat.completions.create.side_effect = APIError(
        "API failure",
        request=request,
        body=None,
    )
    client = CloudRuClient()

    with pytest.raises(AIAPIError) as exc_info:
        client.analyze_inquiry("Текст обращения")

    assert isinstance(exc_info.value.__cause__, APIError)
    client.close()


def test_missing_api_key_does_not_create_sdk_client(
    openai_factory: Mock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        cloudru_client,
        "settings",
        SimpleNamespace(
            cloudru_api_key=None,
            cloudru_model="test-model",
            cloudru_base_url="https://foundation-models.api.cloud.ru/v1",
        ),
    )

    with pytest.raises(AIConfigurationError, match="CLOUDRU_API_KEY"):
        CloudRuClient()

    openai_factory.assert_not_called()


def test_one_client_can_be_reused_and_closed(openai_factory: Mock) -> None:
    sdk_client = openai_factory.return_value
    sdk_client.chat.completions.create.return_value = make_completion(valid_json())
    client = CloudRuClient()

    first_result = client.analyze_inquiry("Первое обращение")
    second_result = client.analyze_inquiry("Второе обращение")
    client.close()

    assert first_result == second_result
    assert sdk_client.chat.completions.create.call_count == 2
    sdk_client.close.assert_called_once_with()
