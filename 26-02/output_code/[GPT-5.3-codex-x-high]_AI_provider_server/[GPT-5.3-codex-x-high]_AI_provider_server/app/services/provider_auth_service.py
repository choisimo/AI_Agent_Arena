from __future__ import annotations

import os

from app.domain.errors import ProviderAuthError
from app.domain.models import ProviderAuthConfig


class ProviderAuthService:
    """Builds auth headers and query params for provider requests."""

    def build(
        self,
        auth_config: ProviderAuthConfig,
        extra_headers: dict[str, str] | None = None,
    ) -> tuple[dict[str, str], dict[str, str]]:
        headers = dict(extra_headers or {})
        query_params: dict[str, str] = {}

        auth_type = auth_config.type
        if auth_type == "none":
            return headers, query_params

        if auth_type == "api_key":
            value = self._require_env(auth_config.api_key_env, "api_key")
            self._apply_credential(
                headers=headers,
                query_params=query_params,
                value=value,
                header_name=auth_config.header_name,
                scheme=auth_config.scheme,
                query_param_name=auth_config.query_param_name,
            )
            return headers, query_params

        if auth_type == "device_code":
            value = self._require_env(auth_config.device_code_env, "device_code")
            headers[auth_config.device_code_header] = value
            return headers, query_params

        if auth_type == "web_auth":
            token = self._require_env(auth_config.access_token_env, "access_token")
            self._apply_credential(
                headers=headers,
                query_params=query_params,
                value=token,
                header_name=auth_config.header_name,
                scheme=auth_config.scheme,
                query_param_name=auth_config.query_param_name,
            )
            if auth_config.cookie_name:
                cookie_value = f"{auth_config.cookie_name}={token}"
                existing_cookie = headers.get("Cookie")
                headers["Cookie"] = (
                    f"{existing_cookie}; {cookie_value}" if existing_cookie else cookie_value
                )
            return headers, query_params

        raise ProviderAuthError(f"Unsupported provider auth type: {auth_type}")

    @staticmethod
    def _apply_credential(
        *,
        headers: dict[str, str],
        query_params: dict[str, str],
        value: str,
        header_name: str,
        scheme: str | None,
        query_param_name: str | None,
    ) -> None:
        if query_param_name:
            query_params[query_param_name] = value
            return

        header_value = f"{scheme} {value}" if scheme else value
        headers[header_name] = header_value

    @staticmethod
    def _require_env(env_name: str | None, field_name: str) -> str:
        if not env_name:
            raise ProviderAuthError(
                f"Auth config missing env key for {field_name} credential"
            )

        value = os.getenv(env_name)
        if not value:
            raise ProviderAuthError(
                f"Required environment variable '{env_name}' is missing for provider auth"
            )
        return value
