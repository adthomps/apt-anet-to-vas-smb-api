"""Live API tool handlers: env presence status and the opt-in Sandbox credential check.

Only `verify_sandbox_credentials` (alias `ping_environment`) opens a network
connection, and only to the Sandbox host after `confirm="yes"`. It never sends a payment.
"""

from __future__ import annotations

from anet_vas_smb_mcp.config.settings import Settings, load_settings
from anet_vas_smb_mcp.prompts import errors
from anet_vas_smb_mcp.services.sandbox_check import run_sandbox_check


class LiveApiToolHandler:
    def __init__(self, settings: Settings | None = None) -> None:
        self._injected_settings = settings
        self._settings = settings

    @property
    def settings(self) -> Settings:
        if self._settings is None:
            self._settings = load_settings()
        return self._settings

    def refresh_settings(self) -> Settings:
        if self._injected_settings is not None:
            self._settings = self._injected_settings
            return self._settings
        self._settings = load_settings()
        return self._settings

    def check_credential_status(self) -> str:
        settings = self.refresh_settings()
        missing = settings.missing_credential_names()
        present = settings.credentials_present()
        lines = [
            "# Credential status",
            "",
            f"- Auth mode: `{settings.auth_mode}`",
            f"- Run environment: `{settings.run_environment}`",
            f"- Merchant ID set: `{bool(settings.merchant_id)}`",
            f"- API Key ID set: `{bool(settings.api_key_id)}`",
            f"- Secret key set: `{bool(settings.secret_key)}`",
            f"- P12 path set: `{bool(settings.p12_path)}`",
            f"- Solution ID set: `{bool(settings.solution_id)}`",
            f"- Ready for live tools: `{present}`",
            "",
        ]
        if missing:
            lines.append(errors.missing_credentials(missing))
        else:
            lines.append(
                "Credentials appear configured (presence only — this tool does not call the network). "
                "To check them against the Sandbox host, call `verify_sandbox_credentials` "
                'with `confirm="yes"`.'
            )
            lines.append("")
            lines.append(errors.live_api_disabled())
        return "\n".join(lines)

    def verify_sandbox_credentials(self, confirm: str = "", environment: str = "") -> str:
        """Opt-in: one signed, read-only GET to the Sandbox host. Refuses without confirm."""
        settings = self.refresh_settings()
        return run_sandbox_check(settings, confirm=confirm, environment=environment)

    def ping_environment(self, confirm: str = "", environment: str = "") -> str:
        """Alias of `verify_sandbox_credentials` (kept for existing clients)."""
        return self.verify_sandbox_credentials(confirm=confirm, environment=environment)
