"""Developer-run Sandbox credential check.

This module is not an MCP tool. The developer starts
``scripts/verify_sandbox_credentials.py`` themselves. It sends one read-only,
non-payment GET to the locked Sandbox host, signed with a shared-secret JWT
built from environment variables, and reports pass or fail with a reason.

Hard rules (do not relax):

- Host is fixed to the VAS Sandbox host. Production, other
  hosts, and host overrides from env or arguments are refused before any
  network call.
- Method is GET with no body. Payment paths (``/pts/...``) are never called.
- Secrets come only from environment variables and are never printed. Output
  names env vars and says whether they are set; echoed identifiers are masked.
- The caller must pass ``confirm="yes"`` (script flag ``--confirm yes``).
- The MCP server never imports this module and never signs a VAS request.

Endpoint: ``GET /reporting/v3/report-definitions`` ("Viewing Report Definitions"
in the official Reporting Developer Guide). It needs no query parameters, reads
only a list of report definition names, and exercises the same JWT auth as every
REST call. Official docs:
https://developer.visaacceptance.com/docs/vas/en-us/reporting/developer/all/rest/reporting.html
(section ``#reporting-definitions-view``). The official "test your setup" page
for shared-secret JWT POSTs a payment to ``/pts/v2/payments``; that is
deliberately NOT used here.

JWT construction follows the official shared-secret page:
https://developer.visaacceptance.com/docs/vas/en-us/platform/developer/all/rest/rest-getting-started/restgs-jwt-shared-secret-intro/restgs-jwt-con-shared-secret-intro.html
(header ``alg`` HS256, ``typ`` JWT, ``kid`` = key id; HMAC key is the
Base64-decoded shared secret; claims ``iat``, ``exp`` <= iat+120s, ``iss``,
``jti``, ``request-host``, lowercase ``request-method``,
``request-resource-path``, ``v-c-jwt-version`` 2, ``v-c-merchant-id``; no
``digest`` on an empty GET).
"""

from __future__ import annotations

import base64
import binascii
import email.utils
import hashlib
import hmac
import json
import re
import time
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable

from anet_vas_smb_mcp import __version__
from anet_vas_smb_mcp.config.settings import Settings
from anet_vas_smb_mcp.utils.constants import ApiHosts, AuthMode, EnvNames, PortalUrls

SANDBOX_HOST = ApiHosts.VAS_CAS  # https://apitest.visaacceptance.com
SANDBOX_HOSTNAME = ApiHosts.VAS_CAS_HOSTNAME
CHECK_PATH = "/reporting/v3/report-definitions"
CHECK_METHOD = "GET"
TIMEOUT_SECONDS = 15
JWT_LIFETIME_SECONDS = 120
CLOCK_SKEW_WARN_SECONDS = 60
ENDPOINT_DOC_URL = (
    "https://developer.visaacceptance.com/docs/vas/en-us/reporting/developer/all/rest/"
    "reporting.html#reporting-definitions-view"
)
JWT_DOC_URL = (
    "https://developer.visaacceptance.com/docs/vas/en-us/platform/developer/all/rest/"
    "rest-getting-started/restgs-jwt-shared-secret-intro/restgs-jwt-con-shared-secret-intro.html"
)
CONFIRM_VALUES = {"yes", "y", "true", "confirm"}
SANDBOX_ENV_WORDS = {"", "sandbox", "cas", "test", "apitest"}
UUID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Never follow a redirect: the bearer token must not leave the Sandbox host."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D401, ANN001
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def urlopen(request: urllib.request.Request, timeout: float = TIMEOUT_SECONDS) -> Any:
    """Single network seam. Tests patch this name."""
    return _OPENER.open(request, timeout=timeout)


@dataclass
class HttpResult:
    status: int | None
    headers: dict[str, str] = field(default_factory=dict)
    body: str = ""
    network_error: str = ""


def mask(value: str | None) -> str:
    """Show at most the first 4 characters of an identifier."""
    if not value:
        return "(not set)"
    if len(value) <= 6:
        return "*" * len(value)
    return value[:4] + "…" + f"({len(value)} chars)"


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def decode_shared_secret(secret: str) -> bytes | None:
    """Return the HMAC key (Base64-decoded secret) or None when not Base64."""
    try:
        return base64.b64decode(secret.strip(), validate=True)
    except (binascii.Error, ValueError):
        return None


def build_shared_secret_jwt(
    *,
    merchant_id: str,
    key_id: str,
    secret_key: bytes,
    now: int | None = None,
    host: str = SANDBOX_HOSTNAME,
    path: str = CHECK_PATH,
    method: str = CHECK_METHOD,
) -> tuple[str, dict[str, Any]]:
    """Build an HS256 JWS for an empty-body request. Returns (token, claims)."""
    issued = int(time.time()) if now is None else int(now)
    header = {"alg": "HS256", "typ": "JWT", "kid": key_id}
    claims: dict[str, Any] = {
        "iat": issued,
        "exp": issued + JWT_LIFETIME_SECONDS,
        "iss": merchant_id,
        "jti": str(uuid.uuid4()),
        "request-host": host,
        "request-method": method.lower(),
        "request-resource-path": path,
        "v-c-jwt-version": "2",
        "v-c-merchant-id": merchant_id,
    }
    signing_input = (
        _b64url(json.dumps(header, separators=(",", ":")).encode("utf-8"))
        + "."
        + _b64url(json.dumps(claims, separators=(",", ":")).encode("utf-8"))
    )
    signature = hmac.new(secret_key, signing_input.encode("ascii"), hashlib.sha256).digest()
    return signing_input + "." + _b64url(signature), claims


def _send(token: str, opener: Callable[..., Any]) -> HttpResult:
    request = urllib.request.Request(
        SANDBOX_HOST + CHECK_PATH,
        method=CHECK_METHOD,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/hal+json;charset=utf-8, application/json",
            "User-Agent": f"anet-vas-smb-mcp/{__version__} sandbox-credential-check",
        },
    )
    try:
        response = opener(request, timeout=TIMEOUT_SECONDS)
        try:
            status = int(getattr(response, "status", None) or response.getcode())
            headers = {k.lower(): v for k, v in dict(response.headers or {}).items()}
            body = response.read(4096).decode("utf-8", errors="replace")
        finally:
            close = getattr(response, "close", None)
            if callable(close):
                close()
        return HttpResult(status=status, headers=headers, body=body)
    except urllib.error.HTTPError as exc:
        headers = {k.lower(): v for k, v in dict(exc.headers or {}).items()}
        try:
            body = exc.read(4096).decode("utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            body = ""
        return HttpResult(status=int(exc.code), headers=headers, body=body)
    except urllib.error.URLError as exc:
        return HttpResult(status=None, network_error=str(getattr(exc, "reason", exc)))
    except (TimeoutError, OSError) as exc:
        return HttpResult(status=None, network_error=f"{type(exc).__name__}: {exc}")


def _scrub(text: str, secrets: list[str]) -> str:
    out = text
    for item in secrets:
        if item and len(item) >= 4:
            out = out.replace(item, "[redacted]")
    return out


def _clock_skew(date_header: str, local_now: float) -> float | None:
    if not date_header:
        return None
    try:
        server = email.utils.parsedate_to_datetime(date_header)
    except (TypeError, ValueError, IndexError):
        return None
    if server is None:
        return None
    return local_now - server.timestamp()


def _id_heuristics(settings: Settings) -> list[str]:
    notes: list[str] = []
    mid = settings.merchant_id or ""
    kid = settings.api_key_id or ""
    secret = settings.secret_key or ""
    if UUID_RE.match(mid) and not UUID_RE.match(kid):
        notes.append(
            f"`{EnvNames.MERCHANT_ID}` looks like a key id (UUID) and `{EnvNames.API_KEY_ID}` does not. "
            "The kid and iss values may be swapped. Org/merchant id is `iss`; Key ID is `kid`."
        )
    if UUID_RE.match(secret):
        notes.append(
            f"`{EnvNames.SECRET_KEY}` looks like a key id (UUID), not a Base64 shared secret. "
            f"It may be swapped with `{EnvNames.API_KEY_ID}`."
        )
    if kid and secret and kid == secret:
        notes.append(f"`{EnvNames.API_KEY_ID}` and `{EnvNames.SECRET_KEY}` hold the same value.")
    if mid and kid and mid == kid:
        notes.append(f"`{EnvNames.MERCHANT_ID}` and `{EnvNames.API_KEY_ID}` hold the same value.")
    return notes


def _header_lines() -> list[str]:
    return [
        "# Sandbox credential check",
        "",
        f"- Host (locked): `{SANDBOX_HOST}`",
        f"- Request: `{CHECK_METHOD} {CHECK_PATH}` (read-only, non-payment, no body)",
        f"- Endpoint doc: {ENDPOINT_DOC_URL}",
        f"- JWT construction doc: {JWT_DOC_URL}",
        "- This check never sends a payment and never calls Production.",
        "- This is a developer-run script. The MCP does not call it.",
    ]


def _refusal(reason: str, extra: list[str] | None = None) -> str:
    lines = _header_lines() + ["", "## Result: REFUSED (no network call made)", "", f"- {reason}"]
    lines.extend(f"- {item}" for item in (extra or []))
    return "\n".join(lines)


def _env_lines(settings: Settings) -> list[str]:
    return [
        "## Environment variables (presence only)",
        "",
        f"- `{EnvNames.MERCHANT_ID}` (JWT `iss` and `v-c-merchant-id`): {mask(settings.merchant_id)}",
        f"- `{EnvNames.API_KEY_ID}` (JWT `kid`): {mask(settings.api_key_id)}",
        f"- `{EnvNames.SECRET_KEY}`: {'set' if settings.secret_key else 'not set'} (value never shown)",
        f"- `{EnvNames.P12_PATH}`: {'set' if settings.p12_path else 'not set'}",
        f"- `{EnvNames.AUTH_MODE}`: `{settings.auth_mode}`",
    ]


def run_sandbox_check(
    settings: Settings,
    confirm: str = "",
    environment: str = "",
    opener: Callable[..., Any] | None = None,
    clock: Callable[[], float] = time.time,
) -> str:
    """Run the opt-in Sandbox credential check. See module docstring for rules."""
    if (confirm or "").strip().lower() not in CONFIRM_VALUES:
        return _refusal(
            'Pass `confirm="yes"` (script: `--confirm yes`) to send one signed GET to the Sandbox host.',
            [
                f"Use this after creating Sandbox keys on {PortalUrls.SANDBOX} and before writing code.",
                "Credentials are read from environment variables only. Never pass secrets as arguments.",
            ],
        )

    env_word = (environment or "").strip().lower().rstrip("/")
    if env_word not in SANDBOX_ENV_WORDS and env_word != SANDBOX_HOST:
        return _refusal(
            f"Environment `{environment}` refused. This check only calls the Sandbox host `{SANDBOX_HOST}`. "
            "Production and other hosts are never called by this MCP."
        )

    configured = (settings.run_environment or "").rstrip("/")
    if configured and configured.lower() != SANDBOX_HOST:
        return _refusal(
            f"`{EnvNames.RUN_ENVIRONMENT}` is set to a host other than the Sandbox host. "
            "The host cannot be overridden for this check.",
            [
                "Production (`api.visaacceptance.com`) is never called. Authorize.Net hosts are not VAS hosts.",
                f"Unset `{EnvNames.RUN_ENVIRONMENT}` or set it to `{SANDBOX_HOST}` with Sandbox keys, then retry.",
            ],
        )

    missing: list[str] = []
    if not settings.merchant_id:
        missing.append(EnvNames.MERCHANT_ID)
    if not settings.api_key_id:
        missing.append(EnvNames.API_KEY_ID)

    use_shared_secret = bool(settings.secret_key) and settings.auth_mode not in {AuthMode.P12}
    if not settings.secret_key:
        if settings.p12_path or settings.auth_mode in {AuthMode.P12, AuthMode.REST_SDK}:
            form = "P12 certificate" if (settings.p12_path or settings.auth_mode == AuthMode.P12) else "REST Client SDK"
            return _refusal(
                f"The {form} JWT form is not supported in this check yet. Only the shared secret key pair form is.",
                [
                    "This check does not read P12 files. Test a P12 setup with your own code or the official REST Client SDK.",
                    f"For this check, set `{EnvNames.SECRET_KEY}` from a Sandbox REST – Shared Secret key.",
                ]
                + _env_lines(settings)[2:],
            )
        missing.append(EnvNames.SECRET_KEY)
    elif not use_shared_secret:
        return _refusal(
            f"`{EnvNames.AUTH_MODE}` is `p12`. The P12 form is not supported in this check yet.",
            [f"Set `{EnvNames.AUTH_MODE}` to `shared_secret` to check the shared secret key pair instead."],
        )

    if missing:
        return _refusal(
            "Missing environment variables: " + ", ".join(f"`{name}`" for name in missing) + ".",
            ["Set them in the developer environment or the secret store you already use, then retry."],
        )

    key = decode_shared_secret(settings.secret_key or "")
    heuristics = _id_heuristics(settings)
    if key is None or not key:
        return _refusal(
            f"`{EnvNames.SECRET_KEY}` is not valid Base64. The shared secret from the portal is Base64; "
            "the HMAC key is its decoded bytes.",
            heuristics + ["Copy the shared secret again from Payment Configuration > Key Management."],
        )

    sent_at = clock()
    token, claims = build_shared_secret_jwt(
        merchant_id=settings.merchant_id or "",
        key_id=settings.api_key_id or "",
        secret_key=key,
        now=int(sent_at),
    )
    result = _send(token, opener or urlopen)
    secrets = [settings.secret_key or "", token, token.rsplit(".", 1)[-1]]

    lines = _header_lines() + [""] + _env_lines(settings) + [""]
    lines.append(
        f"- JWT: HS256, `kid` = `{EnvNames.API_KEY_ID}`, `iss` = `{EnvNames.MERCHANT_ID}`, "
        f"`iat` {claims['iat']}, `exp` iat+{JWT_LIFETIME_SECONDS}s, no `digest` (empty GET)."
    )
    lines.append("")

    if result.status is None:
        lines += [
            "## Result: FAIL — network error",
            "",
            f"- Could not reach `{SANDBOX_HOST}`: {_scrub(result.network_error, secrets)}",
            "- Check internet access, proxy settings, and TLS inspection. Credentials were not judged.",
        ]
        return "\n".join(lines)

    correlation = result.headers.get("v-c-correlation-id", "")
    skew = _clock_skew(result.headers.get("date", ""), sent_at)
    status = result.status

    if 200 <= status < 300:
        lines += [
            "## Result: PASS",
            "",
            f"- `{CHECK_METHOD} {CHECK_PATH}` returned HTTP {status}. The JWT keys authenticate on Sandbox.",
        ]
        if correlation:
            lines.append(f"- `v-c-correlation-id`: `{correlation}`")
        if skew is not None and abs(skew) > CLOCK_SKEW_WARN_SECONDS:
            lines.append(f"- Warning: local clock differs from the server by about {int(skew)}s. Sync NTP.")
        lines += [
            f"- Next: these keys are Sandbox keys. Production needs separate keys from {PortalUrls.PRODUCTION}.",
            "- Optional request and response MLE stays required ahead of March 1, 2027. This check does not test MLE.",
        ]
        return "\n".join(lines)

    body_excerpt = _scrub(result.body.strip(), secrets)[:300]
    if status == 401:
        lines += ["## Result: FAIL — HTTP 401 authentication failed", ""]
        reasons: list[str] = []
        if skew is not None and abs(skew) > CLOCK_SKEW_WARN_SECONDS:
            direction = "ahead of" if skew > 0 else "behind"
            reasons.append(
                f"Clock skew: local clock is about {abs(int(skew))}s {direction} the server `Date` header. "
                f"`exp` is iat+{JWT_LIFETIME_SECONDS}s, so skew breaks the JWT. Sync NTP and retry."
            )
        reasons.extend(heuristics)
        reasons += [
            f"Wrong kid: `{EnvNames.API_KEY_ID}` must be the Key ID of a Sandbox REST – Shared Secret key.",
            f"Wrong iss: `{EnvNames.MERCHANT_ID}` must be the Sandbox org/merchant id that created the key.",
            f"Wrong secret: `{EnvNames.SECRET_KEY}` must be the shared secret paired with that Key ID.",
            "Wrong environment: Production keys do not work on the Sandbox host (and the reverse).",
            "Digest is not the cause here: an empty GET carries no digest claim.",
        ]
        lines += [f"- {item}" for item in reasons]
    elif status == 403:
        lines += [
            "## Result: FAIL — HTTP 403 forbidden",
            "",
            "- The JWT was accepted far enough to reach authorization. The keys are likely valid.",
            "- The Reporting product is likely not enabled for this Sandbox account, or the key lacks access. "
            "Ask Visa Acceptance support to enable it, or treat auth as working and test a payment by hand "
            "following docs/sandbox-payment-spot-check.md.",
        ]
    elif status == 404:
        lines += [
            "## Result: INCONCLUSIVE — HTTP 404",
            "",
            "- The host answered but the resource was not found. Auth may be fine; the endpoint may be unavailable "
            "for this account.",
        ]
    else:
        lines += [
            f"## Result: FAIL — HTTP {status}",
            "",
            "- Unexpected status. A 5xx is a Sandbox-side problem; retry later.",
        ]
    if correlation:
        lines.append(f"- `v-c-correlation-id`: `{correlation}` (quote this to support)")
    if skew is not None and status != 401 and abs(skew) > CLOCK_SKEW_WARN_SECONDS:
        lines.append(f"- Warning: local clock differs from the server by about {int(skew)}s. Sync NTP.")
    if body_excerpt:
        lines.append(f"- Response body (first 300 chars, scrubbed): `{body_excerpt}`")
    return "\n".join(lines)
