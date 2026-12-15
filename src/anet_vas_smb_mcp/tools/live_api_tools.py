"""Live API tool handlers — credential checks only until Adam enables calling."""

from __future__ import annotations

from anet_vas_smb_mcp.config.settings import Settings, load_settings
from anet_vas_smb_mcp.prompts import errors


class LiveApiToolHandler:
    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings

    @property
    def settings(self) -> Settings:
        if self._settings is None:
            self._settings = load_settings()
        return self._settings

    def refresh_settings(self) -> Settings:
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
                "Credentials appear configured (presence only — values are not validated "
                "against the network in this scaffold)."
            )
            lines.append("")
            lines.append(errors.live_api_disabled())
        return "\n".join(lines)

    def ping_environment(self) -> str:
        """Scaffold: does not call the network yet."""
        status = self.check_credential_status()
        return (
            status
            + "\n\n### ping_environment\n\n"
            "Network ping is intentionally not implemented in 0.1.0. "
            "Once live mode is approved, this tool will perform a minimal authenticated "
            "read against the configured `VAS_SMB_RUN_ENVIRONMENT`."
        )
