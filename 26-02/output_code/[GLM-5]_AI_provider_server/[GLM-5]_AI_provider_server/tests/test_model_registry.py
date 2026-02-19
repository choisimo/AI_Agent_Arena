"""Tests for model registry service."""

import pytest

from app.domain.provider import ProviderModel
from app.service.model_registry import ModelRegistry


class TestModelRegistry:
    """Tests for ModelRegistry service."""

    @pytest.fixture
    def registry(self):
        return ModelRegistry()

    def test_singleton_pattern(self, registry):
        instance1 = ModelRegistry.get_instance()
        instance2 = ModelRegistry.get_instance()
        assert instance1 is instance2

    def test_resolve_model_string_with_provider(self, registry):
        # Setup test data
        from app.domain.base import Cost, ContextWindow, Capabilities
        from app.domain.provider import Provider
        
        provider = Provider(
            id="test-provider",
            name="Test Provider",
            display_name="Test Provider",
        )
        model = ProviderModel(
            id="test-model",
            name="Test Model",
            provider_id="test-provider",
        )
        provider.add_model(model)
        registry._providers["test-provider"] = provider
        registry._models["test-provider/test-model"] = model
        registry._models["test-model"] = model

        # Test resolution
        result = registry.resolve_model_string("test-provider/test-model")
        assert result == ("test-provider", "test-model")

        result = registry.resolve_model_string("test-model")
        assert result == ("test-provider", "test-model")

    def test_get_free_models(self, registry):
        from app.domain.base import Cost
        
        # Setup test data
        provider = Provider(
            id="test",
            name="Test",
            display_name="Test",
        )
        
        free_model = ProviderModel(
            id="free-model",
            name="Free Model",
            provider_id="test",
            cost=Cost(input_per_token=0, output_per_token=0),
            status="active",
        )
        paid_model = ProviderModel(
            id="paid-model",
            name="Paid Model",
            provider_id="test",
            cost=Cost(input_per_token=0.01, output_per_token=0.03),
            status="active",
        )
        deprecated_model = ProviderModel(
            id="deprecated-model",
            name="Deprecated Model",
            provider_id="test",
            cost=Cost(input_per_token=0, output_per_token=0),
            status="deprecated",
        )
        
        provider.models = {
            "free-model": free_model,
            "paid-model": paid_model,
            "deprecated-model": deprecated_model,
        }
        
        registry._providers["test"] = provider
        registry._models["test/free-model"] = free_model
        registry._models["test/paid-model"] = paid_model
        registry._models["test/deprecated-model"] = deprecated_model
        registry._models["free-model"] = free_model
        registry._models["paid-model"] = paid_model
        registry._models["deprecated-model"] = deprecated_model

        free_models = registry.get_free_models()
        
        # Should only include free and active models
        assert len(free_models) == 1
        assert free_models[0].id == "free-model"
