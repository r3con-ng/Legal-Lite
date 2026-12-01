from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

VERCEL_UPLOAD_MB = 4  # Leave room for multipart data under the 4.5 MB function limit.
VERCEL_FUNCTION_SECONDS = 300  # Match vercel.json and the frontend API route.


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    app_env: Literal["development", "test", "production"] = "development"
    database_url: str = "sqlite:///./storage/legal-lite.db"
    upload_dir: Path = Path("./storage/uploads")
    max_upload_mb: int = Field(20, ge=1, le=50)
    max_document_pages: int = Field(100, ge=1, le=200)
    max_extracted_chars: int = Field(200_000, ge=1000, le=500_000)
    frontend_origin: str = "http://localhost:3000,http://127.0.0.1:3000"
    secure_cookies: bool = False
    session_hours: int = Field(24, ge=1, le=168)
    report_hours: int = Field(24, ge=1, le=168)
    job_slots: int = Field(3, ge=1, le=12)

    ocr_provider: Literal["auto", "tesseract", "paddle", "off"] = "auto"
    tesseract_languages: str = "eng+hin"
    ocr_timeout_seconds: int = Field(18, ge=1, le=90)
    extraction_budget_seconds: int = Field(150, ge=10, le=600)

    ollama_enabled: bool = True
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen2.5:7b-instruct"
    ollama_timeout_seconds: int = Field(35, ge=1, le=180)
    model_budget_seconds: int = Field(200, ge=5, le=1800)
    model_max_clauses: int = Field(24, ge=1, le=100)
    ollama_embedding_model: str = "bge-m3"
    vector_retrieval_enabled: bool = True

    cloud_inference_enabled: bool = False
    cloud_provider: Literal["gemini", "groq", "openai"] = "gemini"
    cloud_provider_api_key: SecretStr = SecretStr("")
    cloud_model: str = ""
    report_font_dir: Path | None = Path(__file__).resolve().parent / "data" / "fonts"

    vercel_env: Literal["development", "preview", "production"] | None = None
    vercel_url: str = ""
    vercel_branch_url: str = ""
    vercel_project_production_url: str = ""

    @model_validator(mode="before")
    @classmethod
    def hosted_defaults(cls, values):
        if values.get("vercel_env") in {"preview", "production"}:
            values.setdefault("app_env", "production")
            values.setdefault("secure_cookies", True)
            values.setdefault("frontend_origin", "")
            values.setdefault("ollama_enabled", False)
        return values

    @field_validator("database_url", mode="before")
    @classmethod
    def use_psycopg_driver(cls, value: str) -> str:
        if value.startswith("postgres://"):
            return "postgresql+psycopg://" + value.removeprefix("postgres://")
        if value.startswith("postgresql://"):
            return "postgresql+psycopg://" + value.removeprefix("postgresql://")
        return value

    @property
    def max_upload_bytes(self) -> int:
        return self.upload_limit_mb * 1024 * 1024

    @property
    def upload_limit_mb(self) -> int:
        return min(self.max_upload_mb, VERCEL_UPLOAD_MB) if self.hosted else self.max_upload_mb

    @property
    def hosted(self) -> bool:
        return self.vercel_env in {"preview", "production"}

    @property
    def cors_origins(self) -> list[str]:
        origins = [value.strip().removesuffix("/") for value in self.frontend_origin.split(",") if value.strip()]
        if self.hosted:
            domains = [self.vercel_url, self.vercel_branch_url]
            if self.vercel_env == "production":
                domains.append(self.vercel_project_production_url)
            origins.extend(f"https://{domain}" for domain in domains if domain)
        return list(dict.fromkeys(origins))

    @property
    def cloud_available(self) -> bool:
        return self.cloud_inference_enabled and bool(self.cloud_provider_api_key.get_secret_value())

    @property
    def cloud_display_name(self) -> str:
        return {"gemini": "Google Gemini", "groq": "Groq", "openai": "OpenAI"}[self.cloud_provider]

    @model_validator(mode="after")
    def validate_production(self):
        for value in self.cors_origins:
            url = urlsplit(value)
            if (url.scheme not in {"http", "https"} or not url.hostname or url.username is not None
                or url.path or any(char in value for char in "*?#") or any(char.isspace() for char in value)):
                raise ValueError("FRONTEND_ORIGIN must list explicit HTTP(S) origins without paths")
            _ = url.port  # Fail at startup for invalid/out-of-range ports.
        if self.hosted and self.app_env != "production":
            raise ValueError("Vercel deployments require APP_ENV=production")
        if self.hosted and max(self.extraction_budget_seconds, self.model_budget_seconds) > VERCEL_FUNCTION_SECONDS - 30:
            raise ValueError("Vercel extraction and model budgets may not exceed 270 seconds")
        if self.app_env == "production":
            if not self.secure_cookies or not self.cors_origins or any(
                not value.startswith("https://") for value in self.cors_origins
            ):
                raise ValueError("Production requires secure cookies and explicit HTTPS origins")
            if not self.database_url.startswith("postgresql+psycopg://"):
                raise ValueError("Production requires PostgreSQL via psycopg")
        if self.cloud_inference_enabled and not self.cloud_available:
            raise ValueError("Set CLOUD_PROVIDER_API_KEY to enable cloud inference")
        return self
