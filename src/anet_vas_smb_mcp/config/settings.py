"""Env-backed settings. Never hardcode secrets."""

from __future__ import annotations

import os
from dataclasses import dataclass, field

from anet_vas_smb_mcp.utils.constants import AuthMode, EnvNames


@dataclass(frozen=True)
class Settings:
    merchant_id: str | None
    api_key_id: str | None
    secret_key: str | None = field(repr=False)
    run_environment: str
    auth_mode: str
    p12_path: str | None
    p12_password: str | None = field(repr=False)
    solution_id: str | None

    def credentials_present(self) -> bool:
        if not (self.merchant_id and self.api_key_id):
            return False
        if self.p12_path or self.secret_key:
            return True
        return False

    def missing_credential_names(self) -> list[str]:
        missing: list[str] = []
        if not self.merchant_id:
            missing.append(EnvNames.MERCHANT_ID)
        if not self.api_key_id:
            missing.append(EnvNames.API_KEY_ID)
        if not self.p12_path and not self.secret_key:
            missing.append(EnvNames.P12_PATH)
            missing.append(EnvNames.SECRET_KEY)
        return missing


def load_settings() -> Settings:
    auth_mode = (os.getenv(EnvNames.AUTH_MODE) or AuthMode.JWT).strip().lower()
    if auth_mode not in {
        AuthMode.JWT,
        AuthMode.P12,
        AuthMode.SHARED_SECRET,
        AuthMode.REST_SDK,
    }:
        auth_mode = AuthMode.JWT
    return Settings(
        merchant_id=_empty_to_none(os.getenv(EnvNames.MERCHANT_ID)),
        api_key_id=_empty_to_none(os.getenv(EnvNames.API_KEY_ID)),
        secret_key=_empty_to_none(os.getenv(EnvNames.SECRET_KEY)),
        run_environment=(
            os.getenv(EnvNames.RUN_ENVIRONMENT) or "https://apitest.visaacceptance.com"
        ).rstrip("/"),
        auth_mode=auth_mode,
        p12_path=_empty_to_none(os.getenv(EnvNames.P12_PATH)),
        p12_password=_empty_to_none(os.getenv(EnvNames.P12_PASSWORD)),
        solution_id=_empty_to_none(os.getenv(EnvNames.SOLUTION_ID)),
    )


def _empty_to_none(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None
