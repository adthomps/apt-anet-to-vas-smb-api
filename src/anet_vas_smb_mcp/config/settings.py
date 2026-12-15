"""Env-backed settings. Never hardcode secrets."""

from __future__ import annotations

import os
from dataclasses import dataclass

from anet_vas_smb_mcp.utils.constants import AuthMode, EnvNames


@dataclass(frozen=True)
class Settings:
    merchant_id: str | None
    api_key_id: str | None
    secret_key: str | None
    run_environment: str
    auth_mode: str
    p12_path: str | None
    p12_password: str | None
    solution_id: str | None

    def credentials_present(self) -> bool:
        if self.auth_mode == AuthMode.JWT:
            return bool(self.merchant_id and self.api_key_id and self.p12_path)
        return bool(self.merchant_id and self.api_key_id and self.secret_key)

    def missing_credential_names(self) -> list[str]:
        missing: list[str] = []
        if not self.merchant_id:
            missing.append(EnvNames.MERCHANT_ID)
        if not self.api_key_id:
            missing.append(EnvNames.API_KEY_ID)
        if self.auth_mode == AuthMode.JWT:
            if not self.p12_path:
                missing.append(EnvNames.P12_PATH)
        elif not self.secret_key:
            missing.append(EnvNames.SECRET_KEY)
        return missing


def load_settings() -> Settings:
    auth_mode = (os.getenv(EnvNames.AUTH_MODE) or AuthMode.HTTP_SIGNATURE).strip().lower()
    if auth_mode not in {AuthMode.HTTP_SIGNATURE, AuthMode.JWT}:
        auth_mode = AuthMode.HTTP_SIGNATURE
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
