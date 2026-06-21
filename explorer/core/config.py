from pathlib import Path
from typing import Literal

from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict


class APIConfig(BaseModel):
    service_name: str
    api_prefix: str


class ExplorerConfig(BaseModel):
    project_path: Path
    allowed_paths: list[Path]
    libclang_path: Path

    default_file_limit: int
    max_file_limit: int

    default_dir_limit: int
    max_dir_limit: int


class LoggingConfig(BaseModel):
    level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"


class ExplorerServiceConfig(BaseSettings):
    api: APIConfig
    explorer: ExplorerConfig
    logging: LoggingConfig = LoggingConfig()

    model_config = SettingsConfigDict(
        env_file=".env",
        env_nested_delimiter="__",
        env_prefix="EXPLORER_",
    )


def load_config(config_path: str = ".env") -> ExplorerServiceConfig:
    return ExplorerServiceConfig(_env_file=config_path)