"""Tests for provider system."""

import pytest

from app.domain.base import AuthType, Capabilities, ContextWindow, Cost
from app.domain.provider import ProviderConfig, ProviderModel
from app.providers.base import ChatRequest, ChatResponse, ModelNotFoundError
from app.providers.opencode import OpenCodeProvider


class TestProviderModel:
    """Tests for ProviderModel domain entity."""

    def test_model_is_free_when_cost_zero(self):
        model = ProviderModel(
            id="test-model",
            name="Test Model",
            provider_id="test",
            cost=Cost(input_per_token=0, output_per_token=0),
        )
        assert model.is_free is True

    def test_model_is_not_free_when_cost_positive(self):
        model = ProviderModel(
            id="test-model",
            name="Test Model",
            provider_id="test",
            cost=Cost(input_per_token=0.01, output_per_token=0.03),
        )
        assert model.is_free is False

    def test_model_to_openai_format(self):
        model = ProviderModel(
            id="gpt-5-nano",
            name="GPT-5 Nano",
            provider_id="opencode",
        )
        result = model.to_openai_format()
        
        assert result["id"] == "opencode/gpt-5-nano"
        assert result["object"] == "model"
        assert result["owned_by"] == "opencode"


class TestOpenCodeProvider:
    """Tests for OpenCode provider."""

    @pytest.fixture
    def provider(self):
        config = ProviderConfig(
            base_url="https://opencode.ai/zen/v1",
            api_key="public",
            auth_type=AuthType.API_KEY,
        )
        return OpenCodeProvider(config)

    def test_provider_id(self, provider):
        assert provider.provider_id == "opencode"
        assert provider.provider_name == "OpenCode Zen"

    @pytest.mark.asyncio
    async def test_get_models(self, provider):
        await provider.initialize()
        models = await provider.get_models()
        await provider.close()
        
        assert isinstance(models, list)
        # Should have at least some models
        assert len(models) > 0

    @pytest.mark.asyncio
    async def test_parse_model_id(self, provider):
        assert provider._parse_model_id("opencode/gpt-5-nano") == "gpt-5-nano"
        assert provider._parse_model_id("gpt-5-nano") == "gpt-5-nano"


class TestChatRequest:
    """Tests for ChatRequest DTO."""

    def test_chat_request_creation(self):
        request = ChatRequest(
            model="gpt-5-nano",
            messages=[{"role": "user", "content": "Hello"}],
            temperature=0.7,
            max_tokens=100,
        )
        
        assert request.model == "gpt-5-nano"
        assert request.temperature == 0.7
        assert request.max_tokens == 100
        assert request.stream is False


class TestChatResponse:
    """Tests for ChatResponse DTO."""

    def test_chat_response_creation(self):
        response = ChatResponse(
            id="test-id",
            model="gpt-5-nano",
            provider="opencode",
            content="Hello, world!",
            finish_reason="stop",
            usage={"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
        )
        
        assert response.id == "test-id"
        assert response.content == "Hello, world!"
        assert response.finish_reason == "stop"
