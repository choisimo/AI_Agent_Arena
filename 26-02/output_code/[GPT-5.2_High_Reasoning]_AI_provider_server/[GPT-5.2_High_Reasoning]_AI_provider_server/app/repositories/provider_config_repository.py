from __future__ import annotations

from app.domain.provider_config import ProvidersFileConfig
from app.repositories.yaml_file_repository import ReloadingYamlFileRepository
from app.utils.errors import ConfigError


class ProviderConfigRepository:
    def __init__(self, path: str):
        self._repo = ReloadingYamlFileRepository(path)

    def load(self) -> ProvidersFileConfig:
        data = self._repo.load()
        try:
            return ProvidersFileConfig.model_validate(data)
        except Exception as e:
            raise ConfigError(f"Invalid providers config: {e}")
