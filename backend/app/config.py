from __future__ import annotations

import secrets
from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(PROJECT_ROOT / ".env"), str(BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_ENV: str = "development"
    APP_NAME: str = "EC2Rust"
    APP_VERSION: str = "1.0.0"

    # Secret key is read from environment; in development if unset a random ephemeral key is generated
    SECRET_KEY: str = ""
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 1440

    DATABASE_URL: str = f"sqlite:///{(BACKEND_DIR / 'ec2rust.db').as_posix()}"
    STORAGE_DIR: str = str(BACKEND_DIR / "storage")
    SAMPLES_DIR: str = str(PROJECT_ROOT / "samples")

    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"

    # Upload validation limits
    MAX_SOURCE_UPLOAD_BYTES: int = 2 * 1024 * 1024  # 2 MiB
    MAX_SVD_UPLOAD_BYTES: int = 10 * 1024 * 1024    # 10 MiB

    # LLM settings
    LLM_PROVIDER: str = "mock"  # mock | ollama | openai
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "codellama:7b"
    LLM_API_KEY: str = ""
    LLM_BASE_URL: str = "https://api.openai.com/v1"
    LLM_MODEL: str = "gpt-4o-mini"
    LLM_TIMEOUT_SECONDS: int = 60

    # GitHub OAuth (optional)
    GITHUB_CLIENT_ID: str = ""
    GITHUB_CLIENT_SECRET: str = ""
    GITHUB_REDIRECT_URI: str = "http://localhost:8000/api/auth/github/callback"
    FRONTEND_URL: str = "http://localhost:5173"

    # Pipeline settings
    MAX_REPAIR_ITERATIONS: int = 5
    SUBPROCESS_TIMEOUT_SECONDS: int = 45

    # External toolchain binaries
    C2RUST_BIN: str = "c2rust"
    RUSTC_BIN: str = "rustc"
    CARGO_BIN: str = "cargo"
    CLIPPY_BIN: str = "cargo-clippy"
    CARGO_GEIGER_BIN: str = "cargo-geiger"
    SVD2RUST_BIN: str = "svd2rust"
    QEMU_ARM_BIN: str = "qemu-system-arm"
    QEMU_RISCV_BIN: str = "qemu-system-riscv32"
    OLLAMA_BIN: str = "ollama"

    def resolved_secret_key(self) -> str:
        if self.SECRET_KEY and self.SECRET_KEY.strip():
            return self.SECRET_KEY.strip()
        if self.APP_ENV.lower() == "production":
            raise RuntimeError("SECRET_KEY must be set via environment in production.")
        # Ephemeral secret generated once per process for local dev when unset
        if not hasattr(self, "_ephemeral_secret"):
            object.__setattr__(self, "_ephemeral_secret", secrets.token_hex(32))
        return getattr(self, "_ephemeral_secret")

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def storage_path(self) -> Path:
        p = Path(self.STORAGE_DIR)
        if not p.is_absolute():
            p = (BACKEND_DIR / p).resolve()
        return p

    @property
    def samples_path(self) -> Path:
        return Path(self.SAMPLES_DIR).resolve()


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
