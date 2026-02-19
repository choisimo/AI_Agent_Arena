import logging
from typing import Any

from .base import BaseProvider, AuthType, ModelInfo, ProviderCapability, ProviderConfig

logger = logging.getLogger(__name__)


class OpenAIProvider(BaseProvider):
    def __init__(self, config: ProviderConfig):
        super().__init__(config)
        self._client = None

    @property
    def provider_id(self) -> str:
        return "openai"

    @property
    def provider_name(self) -> str:
        return "OpenAI"

    async def initialize(self) -> None:
        import httpx
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(self.config.timeout, connect=30.0)
        )

    async def close(self) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None

    async def list_models(self) -> list[ModelInfo]:
        if not self._client:
            await self.initialize()

        url = self.config.custom_endpoints.get("models", f"{self.config.base_url}/models")
        headers = self._build_headers()

        try:
            response = await self._client.get(url, headers=headers)
            response.raise_for_status()
            data = response.json()

            models = []
            for model in data.get("data", []):
                models.append(ModelInfo(
                    id=model.get("id", ""),
                    name=model.get("id", ""),
                    provider_id=self.provider_id,
                    context_length=model.get("context_length", 128000),
                    capabilities=self._parse_capabilities(model),
                    status="active" if not model.get("deprecated") else "deprecated",
                    deprecated=model.get("deprecated", False),
                    raw_data=model,
                ))
            return models
        except Exception as e:
            logger.error(f"Failed to list models from OpenAI: {e}")
            return []

    def _build_headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.config.api_key:
            headers["Authorization"] = f"Bearer {self.config.api_key}"
        if self.config.organization:
            headers["OpenAI-Organization"] = self.config.organization
        headers.update(self.config.headers)
        return headers

    def _parse_capabilities(self, model: dict[str, Any]) -> list[ProviderCapability]:
        capabilities = [ProviderCapability.TEXT, ProviderCapability.STREAMING]
        if model.get("supports_vision"):
            capabilities.append(ProviderCapability.VISION)
        if model.get("supports_tool_calls"):
            capabilities.append(ProviderCapability.TOOL_CALL)
        if model.get("supports_function_calling"):
            capabilities.append(ProviderCapability.FUNCTION_CALL)
        if model.get("supports_embeddings"):
            capabilities.append(ProviderCapability.EMBEDDINGS)
        return capabilities

    async def chat_completions(
        self,
        model: str,
        messages: list[dict[str, Any]],
        **kwargs: Any
    ) -> dict[str, Any] | Any:
        if not self._client:
            await self.initialize()

        url = f"{self.config.base_url}/chat/completions"
        headers = self._build_headers()

        payload = {
            "model": model,
            "messages": messages,
        }
        payload.update({k: v for k, v in kwargs.items() if v is not None})

        stream = kwargs.get("stream", False)

        if stream:
            return self._stream_response(url, payload, headers)

        try:
            response = await self._client.post(url, headers=headers, json=payload)
            response.raise_for_status()
            return response.json()
        except Exception as e:
            logger.error(f"Chat completions failed: {e}")
            raise

    async def _stream_response(self, url: str, payload: dict[str, Any], headers: dict[str, str]):
        if not self._client:
            await self.initialize()

        async with self._client.stream("POST", url, headers=headers, json=payload) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                if line.strip():
                    yield line + "\n"

    def get_capabilities(self) -> list[ProviderCapability]:
        return [
            ProviderCapability.TEXT,
            ProviderCapability.VISION,
            ProviderCapability.TOOL_CALL,
            ProviderCapability.FUNCTION_CALL,
            ProviderCapability.STREAMING,
            ProviderCapability.EMBEDDINGS,
        ]


class AnthropicProvider(BaseProvider):
    def __init__(self, config: ProviderConfig):
        super().__init__(config)
        self._client = None

    @property
    def provider_id(self) -> str:
        return "anthropic"

    @property
    def provider_name(self) -> str:
        return "Anthropic"

    async def initialize(self) -> None:
        import httpx
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(self.config.timeout, connect=30.0)
        )

    async def close(self) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None

    async def list_models(self) -> list[ModelInfo]:
        return [
            ModelInfo(id="claude-3-5-sonnet-20241022", name="Claude 3.5 Sonnet", provider_id=self.provider_id, context_length=200000, capabilities=[ProviderCapability.TEXT, ProviderCapability.VISION, ProviderCapability.TOOL_CALL, ProviderCapability.STREAMING]),
            ModelInfo(id="claude-3-5-haiku-20241022", name="Claude 3.5 Haiku", provider_id=self.provider_id, context_length=200000, capabilities=[ProviderCapability.TEXT, ProviderCapability.VISION, ProviderCapability.STREAMING]),
            ModelInfo(id="claude-3-opus-20240229", name="Claude 3 Opus", provider_id=self.provider_id, context_length=200000, capabilities=[ProviderCapability.TEXT, ProviderCapability.VISION, ProviderCapability.TOOL_CALL, ProviderCapability.STREAMING]),
        ]

    async def chat_completions(self, model: str, messages: list[dict[str, Any]], **kwargs: Any) -> dict[str, Any]:
        if not self._client:
            await self.initialize()

        url = f"{self.config.base_url}/messages"
        headers = self._build_headers()

        system_message = ""
        filtered_messages = []
        for msg in messages:
            if msg.get("role") == "system":
                system_message = msg.get("content", "")
            else:
                filtered_messages.append(msg)

        payload = {
            "model": model,
            "messages": filtered_messages,
            "max_tokens": kwargs.get("max_tokens", 4096),
        }
        if system_message:
            payload["system"] = system_message
        if temperature := kwargs.get("temperature"):
            payload["temperature"] = temperature
        if top_p := kwargs.get("top_p"):
            payload["top_p"] = top_p
        if stream := kwargs.get("stream"):
            payload["stream"] = stream

        try:
            response = await self._client.post(url, headers=headers, json=payload)
            response.raise_for_status()
            return response.json()
        except Exception as e:
            logger.error(f"Chat completions failed: {e}")
            raise

    def _build_headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json", "anthropic-version": "2023-06-01"}
        if self.config.api_key:
            headers["x-api-key"] = self.config.api_key
        headers.update(self.config.headers)
        return headers

    def get_capabilities(self) -> list[ProviderCapability]:
        return [ProviderCapability.TEXT, ProviderCapability.VISION, ProviderCapability.TOOL_CALL, ProviderCapability.STREAMING]


class AzureOpenAIProvider(BaseProvider):
    def __init__(self, config: ProviderConfig):
        super().__init__(config)
        self._client = None
        self._deployment_name = config.custom_endpoints.get("deployment_name", "")

    @property
    def provider_id(self) -> str:
        return "azure"

    @property
    def provider_name(self) -> str:
        return "Azure OpenAI"

    async def initialize(self) -> None:
        import httpx
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(self.config.timeout, connect=30.0)
        )

    async def close(self) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None

    async def list_models(self) -> list[ModelInfo]:
        if not self._client:
            await self.initialize()

        url = f"{self.config.base_url}/models"
        headers = self._build_headers()

        try:
            response = await self._client.get(url, headers=headers)
            response.raise_for_status()
            data = response.json()

            models = []
            for model in data.get("data", []):
                models.append(ModelInfo(
                    id=model.get("id", ""),
                    name=model.get("id", ""),
                    provider_id=self.provider_id,
                    capabilities=[ProviderCapability.TEXT, ProviderCapability.STREAMING],
                    status="active",
                    raw_data=model,
                ))
            return models
        except Exception as e:
            logger.error(f"Failed to list models from Azure: {e}")
            return []

    def _build_headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json", "api-key": self.config.api_key or ""}
        headers.update(self.config.headers)
        return headers

    async def chat_completions(self, model: str, messages: list[dict[str, Any]], **kwargs: Any) -> dict[str, Any]:
        if not self._client:
            await self.initialize()

        deployment = self._deployment_name or model
        url = f"{self.config.base_url}/deployments/{deployment}/chat/completions?api-version=2024-02-15-preview"
        headers = self._build_headers()

        payload = {"messages": messages}
        payload.update({k: v for k, v in kwargs.items() if v is not None})

        try:
            response = await self._client.post(url, headers=headers, json=payload)
            response.raise_for_status()
            return response.json()
        except Exception as e:
            logger.error(f"Chat completions failed: {e}")
            raise

    def get_capabilities(self) -> list[ProviderCapability]:
        return [ProviderCapability.TEXT, ProviderCapability.VISION, ProviderCapability.TOOL_CALL, ProviderCapability.STREAMING]


class OpenCodeZenProvider(BaseProvider):
    def __init__(self, config: ProviderConfig):
        super().__init__(config)
        self._client = None

    @property
    def provider_id(self) -> str:
        return "opencode-zen"

    @property
    def provider_name(self) -> str:
        return "OpenCode Zen"

    async def initialize(self) -> None:
        import httpx
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(self.config.timeout, connect=30.0)
        )

    async def close(self) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None

    async def list_models(self) -> list[ModelInfo]:
        if not self._client:
            await self.initialize()

        models_url = self.config.custom_endpoints.get("models_dev_url", "https://models.dev/api.json")

        try:
            response = await self._client.get(models_url)
            response.raise_for_status()
            data = response.json()

            models = []
            opencode_provider = data.get("opencode", {})
            provider_models = opencode_provider.get("models", {})

            for model_id, model_data in provider_models.items():
                cost = model_data.get("cost", {})
                input_cost = cost.get("input", 0) or 0
                output_cost = cost.get("output", 0) or 0

                limit = model_data.get("limit", {})
                modalities = model_data.get("modalities", {})

                capabilities = []
                if "text" in modalities.get("input", []):
                    capabilities.append(ProviderCapability.TEXT)
                if "image" in modalities.get("input", []):
                    capabilities.append(ProviderCapability.VISION)
                if "audio" in modalities.get("input", []):
                    capabilities.append(ProviderCapability.AUDIO)
                if model_data.get("tool_call"):
                    capabilities.append(ProviderCapability.TOOL_CALL)
                if model_data.get("reasoning"):
                    capabilities.append(ProviderCapability.REASONING)

                models.append(ModelInfo(
                    id=model_id,
                    name=model_data.get("name", model_id),
                    provider_id=self.provider_id,
                    context_length=limit.get("context", 8192),
                    is_free=input_cost == 0,
                    input_cost=input_cost,
                    output_cost=output_cost,
                    capabilities=capabilities,
                    status=model_data.get("status", "active"),
                    deprecated=model_data.get("status") == "deprecated",
                    raw_data=model_data,
                ))
            return models
        except Exception as e:
            logger.error(f"Failed to list models from OpenCode Zen: {e}")
            return []

    def _build_headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.config.api_key:
            headers["Authorization"] = f"Bearer {self.config.api_key}"
        headers.update(self.config.headers)
        return headers

    async def chat_completions(self, model: str, messages: list[dict[str, Any]], **kwargs: Any) -> dict[str, Any]:
        if not self._client:
            await self.initialize()

        url = f"{self.config.base_url}/chat/completions"
        headers = self._build_headers()

        payload = {"model": model, "messages": messages}
        if temperature := kwargs.get("temperature"):
            payload["temperature"] = temperature
        if max_tokens := kwargs.get("max_tokens"):
            payload["max_tokens"] = max_tokens
        if top_p := kwargs.get("top_p"):
            payload["top_p"] = top_p
        if stop := kwargs.get("stop"):
            payload["stop"] = stop
        payload["stream"] = kwargs.get("stream", False)

        try:
            response = await self._client.post(url, headers=headers, json=payload)
            response.raise_for_status()
            return response.json()
        except Exception as e:
            logger.error(f"Chat completions failed: {e}")
            raise

    def get_capabilities(self) -> list[ProviderCapability]:
        return [ProviderCapability.TEXT, ProviderCapability.VISION, ProviderCapability.AUDIO, ProviderCapability.TOOL_CALL, ProviderCapability.REASONING, ProviderCapability.STREAMING]


class GitHubCopilotProvider(BaseProvider):
    def __init__(self, config: ProviderConfig):
        super().__init__(config)
        self._client = None

    @property
    def provider_id(self) -> str:
        return "github-copilot"

    @property
    def provider_name(self) -> str:
        return "GitHub Copilot"

    async def initialize(self) -> None:
        import httpx
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(self.config.timeout, connect=30.0)
        )

    async def close(self) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None

    async def list_models(self) -> list[ModelInfo]:
        return [
            ModelInfo(id="gpt-4o", name="GPT-4o GitHub Copilot", provider_id=self.provider_id, context_length=128000, capabilities=[ProviderCapability.TEXT, ProviderCapability.VISION, ProviderCapability.TOOL_CALL, ProviderCapability.STREAMING]),
            ModelInfo(id="gpt-4.1", name="GPT-4.1 GitHub Copilot", provider_id=self.provider_id, context_length=128000, capabilities=[ProviderCapability.TEXT, ProviderCapability.VISION, ProviderCapability.TOOL_CALL, ProviderCapability.STREAMING]),
            ModelInfo(id="gpt-5-mini", name="GPT-5 Mini GitHub Copilot", provider_id=self.provider_id, context_length=128000, capabilities=[ProviderCapability.TEXT, ProviderCapability.VISION, ProviderCapability.STREAMING]),
        ]

    def _build_headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {self.config.api_key or ''}", "Editor-Version": "vscode/1.85.0"}
        headers.update(self.config.headers)
        return headers

    async def chat_completions(self, model: str, messages: list[dict[str, Any]], **kwargs: Any) -> dict[str, Any]:
        if not self._client:
            await self.initialize()

        url = f"{self.config.base_url}/chat/completions"
        headers = self._build_headers()

        payload = {"model": model, "messages": messages}
        payload.update({k: v for k, v in kwargs.items() if v is not None})

        try:
            response = await self._client.post(url, headers=headers, json=payload)
            response.raise_for_status()
            return response.json()
        except Exception as e:
            logger.error(f"Chat completions failed: {e}")
            raise

    def get_capabilities(self) -> list[ProviderCapability]:
        return [ProviderCapability.TEXT, ProviderCapability.VISION, ProviderCapability.TOOL_CALL, ProviderCapability.STREAMING]
