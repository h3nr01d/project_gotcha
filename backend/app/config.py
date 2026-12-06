"""Application settings, loaded from environment variables (and backend/.env).

Every money-moving or data-exposing default is the safe one: MOCK_SQUAD is on,
CORS allows only localhost, and payouts are capped.
"""

from functools import lru_cache
from typing import List, Optional

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict
from typing_extensions import Annotated


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: str = "development"

    # Supabase. The backend uses the service-role key; RLS blocks everyone else.
    supabase_url: str
    supabase_service_key: str
    # Only for projects still on the legacy shared HS256 secret. Projects on
    # asymmetric signing keys are verified through their public JWKS instead.
    supabase_jwt_secret: Optional[str] = None

    # Comma-separated list, e.g. "http://localhost:3000,https://gotcha.example".
    allowed_origins: Annotated[List[str], NoDecode] = ["http://localhost:3000"]

    # Squad. MOCK_SQUAD defaults to true: real transfers need an explicit opt-in.
    mock_squad: bool = True
    squad_api_key: Optional[str] = None
    squad_base_url: str = "https://sandbox-api-d.squadco.com"
    squad_ref_prefix: str = "GOTCHA"
    squad_webhook_secret: Optional[str] = None

    # Limits.
    max_upload_mb: int = 10
    max_payout_total_naira: int = 50_000_000

    # Analysis jobs.
    job_lease_seconds: int = 300
    job_max_attempts: int = 3

    @field_validator("allowed_origins", mode="before")
    @classmethod
    def _split_origins(cls, value):
        if isinstance(value, str):
            return [o.strip() for o in value.split(",") if o.strip()]
        return value

    @field_validator("supabase_url")
    @classmethod
    def _strip_trailing_slash(cls, value: str) -> str:
        return value.rstrip("/")

    @property
    def jwks_url(self) -> str:
        return f"{self.supabase_url}/auth/v1/.well-known/jwks.json"

    @property
    def jwt_issuer(self) -> str:
        return f"{self.supabase_url}/auth/v1"

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()
