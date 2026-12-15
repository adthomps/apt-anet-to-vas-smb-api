"""HTTP Signature helpers — structural only; no live signing with secrets in scaffold.

When live API mode is enabled, implement Digest + Signature headers per VAS SMB docs
using credentials from Settings. Do not log secret material.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SignaturePlan:
    """Describes which headers a client must build — values intentionally omitted."""

    algorithm: str = "HmacSHA256"
    required_headers: tuple[str, ...] = (
        "host",
        "date",
        "(request-target)",
        "digest",
        "v-c-merchant-id",
    )
    notes: str = (
        "Build Signature and Signature-Input (or CyberSource-compatible Signature) "
        "from Key ID + shared secret. Never embed the secret in source or MCP responses."
    )


def describe_http_signature_plan() -> str:
    plan = SignaturePlan()
    headers = ", ".join(f"`{h}`" for h in plan.required_headers)
    return (
        f"### HTTP Signature plan\n\n"
        f"- Algorithm: `{plan.algorithm}`\n"
        f"- Typical covered headers: {headers}\n"
        f"- {plan.notes}\n"
    )
