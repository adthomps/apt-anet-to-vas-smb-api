"""JWT auth guidance — structural only; no signing with secrets."""

from __future__ import annotations

import json
from typing import Any

from anet_vas_smb_mcp.utils.redact import mask_text
from anet_vas_smb_mcp.utils.catalog import load_guidance_catalog
from anet_vas_smb_mcp.utils.constants import ApiHosts

JWT_FORM_ASK = (
    "Which JWT form should the replacement use: P12 certificate, shared secret key pair, "
    "or REST Client SDK? `jwt` means JWT only. It does not choose a form. No form is assumed."
)


def jwt_form_unanswered_reply() -> str:
    return "\n".join(
        [
            "# JWT form unanswered",
            "",
            f"- {JWT_FORM_ASK}",
            "- Pass `jwt_form` / `auth_mode` as `p12`, `shared_secret`, or `rest_sdk`, or answer `jwt_form`.",
            "- A sample, a usual option, and silence are not answers. Do not assume a form.",
            "- Do not emit a coding sketch, file write, or filled auth config until the form is known.",
            "- When the answered form is REST Client SDK, call `get_auth_guidance` with mode=`rest_sdk` "
            "for official Visa Acceptance / CyberSource REST Client SDK pointers.",
        ]
    )


def official_sdk_resources(language: str = "") -> str:
    """Name and link official REST Client SDK resources. Ask when language is unanswered."""
    catalog = _rest_sdk_catalog()
    install_page = catalog.get("install_page") or (
        "https://developer.visaacceptance.com/docs/vas/en-us/platform/developer/all/rest/"
        "rest-getting-started/restgs-sdk-intro/restgs-sdk-install-intro.html"
    )
    tutorial = catalog.get("setup_tutorial") or (
        "https://docs.visaacceptance.com/experience/merchant/get-started/rest-sdk/sdk-integration/"
    )
    sdks_page = catalog.get("sdks_page") or (
        "https://developer.visaacceptance.com/resources/rest-api-sdks.html"
    )
    lines = [
        "## Official REST Client SDK resources",
        "",
        "- Point the merchant replacement at the official Visa Acceptance / CyberSource REST Client SDK.",
        "- This MCP does not download SDKs, vendor binaries, or ship a live version index.",
        f"- REST API SDKs index: {sdks_page}",
        f"- Install intro (VAS JWT hosts): {install_page}",
        f"- SDK setup tutorial: {tutorial}",
        "- Configure the locked VAS hosts `apitest.visaacceptance.com` / `api.visaacceptance.com`. "
        "Do not copy a host printed only on a GitHub README.",
        "- Live Pay by Link / Invoicing create stays on `@visaacceptance/mcp`. This MCP drafts only.",
    ]
    lang = normalize_language(language)
    if not lang:
        lines.extend(
            [
                "",
                "Language is unanswered. Ask which language the official REST Client SDK should use. "
                "Do not default to Python. Stop before naming one language package.",
            ]
        )
        return "\n".join(lines)
    languages = catalog.get("languages") or {}
    row = languages.get(lang) or {}
    if not row:
        lines.extend(
            [
                "",
                f"Language `{mask_text(language)}` is not on the confirmed install table. "
                "Ask which official SDK language to use. Do not invent a package.",
            ]
        )
        return "\n".join(lines)
    lines.extend(
        [
            "",
            f"- Language: {row.get('label')}",
            f"- Minimum SDK version: `{row.get('minimum_version')}` or later (from the official install table).",
            f"- Install guidance: {row.get('install')}",
            f"- Language README: {row.get('readme')}",
            f"- Language MLE page: {row.get('mle_md')}",
            "- Placeholders only. Do not fill SA→UC bodies or test cards into the replacement.",
        ]
    )
    if row.get("retired_note"):
        lines.append(f"- {row.get('retired_note')}")
    return "\n".join(lines)

FORM_ALIASES = {
    "p12": "p12",
    "certificate": "p12",
    "shared_secret": "shared_secret",
    "shared secret": "shared_secret",
    "shared_secret_key_pair": "shared_secret",
    "rest_sdk": "rest_sdk",
    "rest client sdk": "rest_sdk",
    "sdk": "rest_sdk",
}

LANGUAGE_ALIASES = {
    "python": "python",
    "py": "python",
    "node": "node",
    "nodejs": "node",
    "javascript": "node",
    "js": "node",
    "ts": "node",
    "typescript": "node",
    "java": "java",
    "php": "php",
    "ruby": "ruby",
    "dotnet": "dotnet_framework",
    "dotnet_framework": "dotnet_framework",
    "csharp": "dotnet_framework",
    "c#": "dotnet_framework",
    ".net": "dotnet_framework",
    ".net framework": "dotnet_framework",
    "dotnet_standard": "dotnet_standard",
    ".net standard": "dotnet_standard",
    ".net core": "dotnet_standard",
    "netstandard": "dotnet_standard",
}

SIGNING_KEY_ALIASES = {
    "p12": "p12",
    "certificate": "p12",
    "shared_secret": "shared_secret",
    "shared secret": "shared_secret",
}


def normalize_jwt_form(value: str) -> str:
    """Return p12, shared_secret, rest_sdk, or empty when unanswered.

    `jwt` and overview stay unanswered. They do not choose a form.
    """
    key = (value or "").strip().lower()
    if key in {"", "jwt", "overview", "all"}:
        return ""
    return FORM_ALIASES.get(key, "")


def normalize_language(value: str) -> str:
    return LANGUAGE_ALIASES.get((value or "").strip().lower(), "")


def normalize_signing_key(value: str) -> str:
    return SIGNING_KEY_ALIASES.get((value or "").strip().lower(), "")


def parse_auth_answers(answers: str) -> dict[str, str]:
    if not answers or not str(answers).strip():
        return {}
    try:
        parsed = json.loads(answers)
    except json.JSONDecodeError:
        return {}
    if not isinstance(parsed, dict):
        return {}
    return {str(key): str(value) for key, value in parsed.items() if str(value).strip()}


def detect_jwt_form(blob: str) -> str:
    """Return one form only when the excerpts show exactly one form."""
    text = (blob or "").lower()
    found: list[str] = []
    if any(
        needle in text
        for needle in (
            "rest client sdk",
            "rest_sdk",
            "cybersource-rest-client",
            "cybersource_rest_client",
            "cybersource.rest.client",
        )
    ):
        found.append("rest_sdk")
    if any(needle in text for needle in (".p12", "vas_smb_p12", "p12 certificate", "pkcs12")):
        found.append("p12")
    if any(
        needle in text
        for needle in ("vas_smb_secret_key", "shared secret", "shared_secret", "merchant_secretkey", "merchantsecretkey")
    ):
        found.append("shared_secret")
    unique = list(dict.fromkeys(found))
    if len(unique) == 1:
        return unique[0]
    return ""


def _setup_catalog() -> dict[str, Any]:
    return load_guidance_catalog().get("jwt_setup") or {}


def _rest_sdk_catalog() -> dict[str, Any]:
    return load_guidance_catalog().get("rest_sdk_setup") or {}


def _environment_view(environment: str) -> dict[str, str]:
    key = (environment or "").strip().lower()
    if key in {"sandbox", "cas", "test"}:
        return {
            "label": "Sandbox",
            "host": ApiHosts.VAS_CAS,
            "hostname": ApiHosts.VAS_CAS_HOSTNAME,
            "portal": "https://cte.acceptance.visa.com/",
        }
    if key in {"production", "live", "prod"}:
        return {
            "label": "Production",
            "host": ApiHosts.VAS_PRODUCTION,
            "hostname": ApiHosts.VAS_PRODUCTION_HOSTNAME,
            "portal": "https://acceptance.visa.com/",
        }
    return {}


def shared_jwt_setup_facts(environment: str = "") -> str:
    view = _environment_view(environment)
    lines = [
        "## Shared JWT setup facts",
        "",
        "- JWT only. HTTP Signature is out.",
        "- Three forms stay available: P12 certificate, shared secret key pair, and REST Client SDK. No one form is the default.",
        "- Sandbox Org ID is the JWT `iss` claim. Sandbox Key ID is the JWT `kid` claim. Do not invert those claims.",
        "- Sandbox Shared Secret signs the JWT. `request-method` is lowercase. Digest matches the exact request body.",
        "- A P12 file is not the PEM the app reads. This MCP does not read secret files.",
        "- Optional request and response MLE stays required ahead of March 1, 2027. A plain Sandbox 201 does not change that lock. Name the response MLE key id when encryption is used.",
        "- Create Sandbox keys on `https://cte.acceptance.visa.com/`. Create Production keys on `https://acceptance.visa.com/`.",
        "- VAS Sandbox host `https://apitest.visaacceptance.com`. VAS Production host `https://api.visaacceptance.com`. Credentials match the environment. Do not use an Authorize.Net host.",
        "- No Authorize.Net credential carries over.",
        "- Create or upload a REST-API Response MLE key. Treat Optional request and response MLE as required. Name `encryptedRequest` and `encryptedResponse`. RSA is RSA-OAEP-256.",
        "- Official MLE page: https://developer.visaacceptance.com/docs/vas/en-us/platform/developer/all/rest/rest-getting-started/restgs-jwt-message-intro/restgs-mle-intro.md",
        "- Official pages that still name HTTP Signature, a different portal, or a test card are not the auth, portal, or value source for this guide.",
        "- Payment Configuration > Key Management is the portal step. REST – Certificate, REST – Shared Secret, and REST – API Response MLE are the key types.",
        "- Do not copy crypto samples.",
    ]
    if view:
        lines.extend(
            [
                f"- This draft is {view['label']}. Host `{view['host']}`. Portal `{view['portal']}`.",
            ]
        )
    else:
        lines.append("- Environment is unanswered. Do not assume Sandbox. Ask before choosing a portal or host.")
    return "\n".join(lines)


def describe_jwt_plan() -> str:
    return """### JWT plan

- This guide uses JWT only. Three forms stay available: P12 certificate, shared secret key pair, and REST Client SDK. No one form is the only default.
- HTTP Signature is out of this guide. Do not offer it, and do not teach `v-c-date`.
- OAuth is excluded for now.
- Create JWT keys for the VAS SMB account on the locked SMB portals.
- Sandbox portal: `https://cte.acceptance.visa.com/`. Production portal: `https://acceptance.visa.com/`.
- P12 form uses `VAS_SMB_P12_PATH` and `VAS_SMB_P12_PASSWORD`.
- Shared-secret JWT uses `VAS_SMB_SECRET_KEY`. That secret signs the JWT. It is not an HTTP Signature secret.
- REST Client SDK constructs the JWT. The SDK still uses a P12 certificate or a shared secret key pair.
- Send `Authorization: Bearer <JWS>` plus `host` and `Content-Type: application/json`.
- JWT request headers do not include `signature`, `digest`, `v-c-date`, or `v-c-merchant-id`.
- Claims: `iat` and `exp` are Unix seconds. `exp` cannot exceed two minutes after `iat`. Also include `iss`, `jti`, `digest` and `digestAlgorithm` for bodies, `request-host`, `request-method`, `request-resource-path`, `v-c-merchant-id`, and `v-c-jwt-version` `2`.
- Sandbox Org ID is `iss`. Sandbox Key ID is `kid`. Do not invert those claims. `request-method` is lowercase. Digest matches the exact request body.
- A P12 file is not the PEM the app reads. This MCP does not read secret files.
- Optional MLE stays required ahead of March 1, 2027. A plain Sandbox 201 does not change that lock.
- Clock skew and an expired or future `exp` are common 401 causes. Sync NTP. Do not invent a signing-algorithm recipe to fix a 401.
- Digest is a JWT claim, not an HTTP header. Omit it on empty GET and DELETE.
- Finish the February 2026 JWT construction and MLE update by March 2027.
- Treat Optional request and response MLE as required. GET and DELETE request MLE stays N/A. Not Enabled stays Not Enabled.
- MLE request body shape is `encryptedRequest`. Response body shape is `encryptedResponse`. RSA is RSA-OAEP-256 only.
- The SJC public certificate encrypts the JSON. P12 or shared secret signs the JWT.
- Payment and Unified Checkout webhook events require a separate subscription certificate.
- Never log the P12 password, shared secret, or private key material.
""".strip()


def unanswered_form_overview() -> str:
    return "\n".join(
        [
            "## JWT form",
            "",
            JWT_FORM_ASK,
            "Do not emit setup config for one form until that form is answered or the code shows it.",
            "",
            shared_jwt_setup_facts(),
        ]
    )


def p12_setup_steps(environment: str = "") -> str:
    catalog = _setup_catalog()
    page = catalog.get("p12_page") or (
        "https://developer.visaacceptance.com/docs/vas/en-us/platform/developer/all/rest/"
        "rest-getting-started/restgs-jwt-message-intro.html"
    )
    view = _environment_view(environment)
    portal = view.get("portal") if view else "the matching SMB portal"
    lines = [
        "## P12 certificate setup",
        "",
        "- Requested form: P12 certificate JWT.",
        f"- Official page: {page}",
        f"- Create or submit the P12 on {portal}. Sandbox portal `https://cte.acceptance.visa.com/`. Production portal `https://acceptance.visa.com/`.",
        "- Portal steps: log in, open Payment Configuration > Key Management, click + Generate key, choose REST – Certificate, then Generate key.",
        "- Store the `.p12` outside the repo. Placeholders only: `VAS_SMB_MERCHANT_ID`, `VAS_SMB_API_KEY_ID`, `VAS_SMB_P12_PATH`, `VAS_SMB_P12_PASSWORD`.",
        "- The certificate key id is the JWT `kid`. Do not add certificate-signing steps here.",
        "- Create or upload a REST-API Response MLE key on the same portal. Keep that key separate from webhook subscription certificates.",
        "",
        shared_jwt_setup_facts(environment),
    ]
    return "\n".join(lines)


def shared_secret_setup_steps(environment: str = "") -> str:
    catalog = _setup_catalog()
    page = catalog.get("shared_secret_page") or (
        "https://developer.visaacceptance.com/docs/vas/en-us/platform/developer/all/rest/"
        "rest-getting-started/restgs-jwt-shared-secret-intro.html"
    )
    view = _environment_view(environment)
    portal = view.get("portal") if view else "the matching SMB portal"
    lines = [
        "## Shared secret key pair setup",
        "",
        "- Requested form: shared secret key pair JWT.",
        f"- Official page: {page}",
        f"- Create the shared secret key pair on {portal}. Sandbox portal `https://cte.acceptance.visa.com/`. Production portal `https://acceptance.visa.com/`.",
        "- Portal steps: log in, open Payment Configuration > Key Management, click + Generate key, choose REST – Shared Secret, then Generate key.",
        "- Placeholders only: `VAS_SMB_MERCHANT_ID`, `VAS_SMB_API_KEY_ID`, `VAS_SMB_SECRET_KEY`.",
        "- `VAS_SMB_SECRET_KEY` signs the JWT. It is not an HTTP Signature secret. Do not add shared-secret construction steps here.",
        "- Create or upload a REST-API Response MLE key on the same portal. Keep that key separate from webhook subscription certificates.",
        "",
        shared_jwt_setup_facts(environment),
    ]
    return "\n".join(lines)


def rest_sdk_setup_reply(
    language: str = "",
    environment: str = "",
    sdk_signing_key: str = "",
    allow_new_package: str = "",
    tls_proxy: str = "",
) -> str:
    catalog = _rest_sdk_catalog()
    confirmed = catalog.get("confirmed_on") or "2026-12-17"
    table_note = catalog.get("table_note") or ""
    lang = normalize_language(language)
    signing = normalize_signing_key(sdk_signing_key)
    view = _environment_view(environment)
    lines = [
        "## REST Client SDK setup",
        "",
        "- Requested form: REST Client SDK JWT.",
        "- This form uses the official REST Client SDK. The SDK constructs the JWT. This reply does not also teach a second hand-built signing path unless the user asks for that path.",
        "- Authentication still uses a P12 certificate or a shared secret key pair. The REST Client SDK is the client form. It does not replace those keys.",
        "- The official getting-started pages still walk a first transaction with a shared secret. This guide does not treat shared secret as the default.",
        f"- Version table confirmed on `{confirmed}`. {table_note}".strip(),
        "- The official install page points at GitHub for install steps. Quote the language README when that page was confirmed. Do not invent a package name.",
        "- SDK config uses the locked VAS hosts. Do not copy a host printed on a GitHub README.",
        "- This MCP does not download SDKs on tool call, vendor SDK binaries, or ship a live version index.",
        "",
        official_sdk_resources(language),
        "",
        shared_jwt_setup_facts(environment),
    ]
    if not lang:
        lines.extend(
            [
                "",
                "## Language",
                "",
                "The language is unanswered. Ask which language the REST Client SDK should use. Do not default to Python.",
                "Stop before install, version, and config help for one language.",
            ]
        )
        return "\n".join(lines).strip()

    languages = catalog.get("languages") or {}
    row = languages.get(lang) or {}
    if not row:
        lines.extend(
            [
                "",
                "## Language",
                "",
                f"Language `{mask_text(language)}` is not on the confirmed install table. Ask which official SDK language to use. Do not invent a package.",
            ]
        )
        return "\n".join(lines).strip()

    lines.extend(
        [
            "",
            "## Language install",
            "",
            f"- Language: {row.get('label')}",
            f"- Minimum SDK version: `{row.get('minimum_version')}` or a later version.",
            f"- Install: {row.get('install')}",
            f"- Language README: {row.get('readme')}",
            f"- MLE enablement: {row.get('mle_md')}",
            f"- Environment property confirmed on the language page: `{row.get('environment_property')}`",
        ]
    )
    if row.get("retired_note"):
        lines.append(f"- {row.get('retired_note')}")

    lines.extend(
        [
            "",
            "## Config skeleton (placeholders only)",
            "",
            f"- `{row.get('auth_property')}`: JWT",
            f"- `{row.get('merchant_id_property')}`: `<VAS_SMB_MERCHANT_ID>`",
            f"- `{row.get('environment_property')}`: "
            + (f"`{view['hostname']}`" if view else "`<VAS_SMB_HOSTNAME_FROM_ANSWER>`"),
            "- Do not fill a sample merchant id, a sample amount, or a test card.",
        ]
    )
    if not signing:
        lines.extend(
            [
                "",
                "## SDK signing key",
                "",
                "Which signing key should the REST Client SDK use: P12 certificate or shared secret key pair? "
                "Ask and wait. Do not pick one because a usual option or an official sample used it.",
                "Placeholder names if P12 is answered: `VAS_SMB_P12_PATH`, `VAS_SMB_P12_PASSWORD`.",
                "Placeholder names if shared secret is answered: `VAS_SMB_API_KEY_ID`, `VAS_SMB_SECRET_KEY`.",
            ]
        )
    elif signing == "p12":
        lines.extend(
            [
                "",
                "## SDK signing key: P12 certificate",
                "",
                f"- `{row.get('key_type_property')}`: P12, when that property is named on the language page.",
                f"- `{row.get('p12_path_property')}` and `{row.get('p12_password_property')}`: from `VAS_SMB_P12_PATH` and `VAS_SMB_P12_PASSWORD`.",
            ]
        )
    else:
        lines.extend(
            [
                "",
                "## SDK signing key: shared secret key pair",
                "",
                f"- `{row.get('key_type_property')}`: SHARED_SECRET",
                f"- `{row.get('key_id_property')}`: `<VAS_SMB_API_KEY_ID>`",
                f"- `{row.get('secret_property')}`: `<VAS_SMB_SECRET_KEY>`",
                "- Shared-secret request MLE needs the request MLE public certificate path named on the language MLE.md. Use the SMB portal. Do not copy a portal URL from that page.",
            ]
        )
    lines.extend(
        [
            "",
            "## MLE names",
            "",
            "- Treat Optional request and response MLE as required.",
            "- Names: `encryptedRequest`, `encryptedResponse`. RSA is RSA-OAEP-256.",
            f"- Language MLE page: {row.get('mle_md')}",
            "- Do not copy SDK sample PANs, crypto samples, or a flag that turns mandatory MLE off.",
            "",
            "## Environment constraints",
            "",
        ]
    )
    package_answer = (allow_new_package or "").strip().lower()
    proxy_answer = (tls_proxy or "").strip().lower()
    if package_answer not in {"yes", "no"}:
        lines.append(
            "- Does this environment ban a new package? Answer yes or no. Wait before the coding start assumes the SDK can be installed."
        )
    else:
        lines.append(f"- New package allowed: `{package_answer}`.")
    if proxy_answer not in {"yes", "no"}:
        lines.append(
            "- Does this environment use a TLS-inspecting proxy? Answer yes or no. Wait before the coding start assumes the SDK can reach the locked host."
        )
    else:
        lines.append(f"- TLS-inspecting proxy: `{proxy_answer}`.")
    return "\n".join(lines).strip()


def jwt_code_change_suggestions(language: str = "", jwt_form: str = "") -> str:
    form = normalize_jwt_form(jwt_form)
    lang = normalize_language(language)
    lang_label = "Node.js" if lang == "node" else (lang or "language unanswered")
    if not form:
        return (
            f"### Code-change suggestions — JWT ({lang_label})\n\n"
            f"{JWT_FORM_ASK}\n"
            "Do not add a required hand-built signing helper until the form is answered.\n"
            "Keep secrets server-side. Do not log JWT, PAN, or CVV."
        )
    if form == "rest_sdk":
        if not lang:
            return (
                "### Code-change suggestions — REST Client SDK\n\n"
                "Language is unanswered. Ask which language the official REST Client SDK should use. "
                "Do not default to Python.\n"
                "Call `get_auth_guidance` with mode=`rest_sdk` after the language is known.\n\n"
                + official_sdk_resources("")
            )
        return f"""### Code-change suggestions — REST Client SDK ({lang_label})

1. Replace ANET credential settings with the official REST Client SDK. The SDK constructs the JWT.
2. Keep this MCP's env names as placeholders: `VAS_SMB_MERCHANT_ID`, `VAS_SMB_API_KEY_ID`, and either `VAS_SMB_P12_PATH` plus `VAS_SMB_P12_PASSWORD` or `VAS_SMB_SECRET_KEY`.
3. Ask which signing key the SDK uses when the code and the answers have not said.
4. Point the SDK at the locked Sandbox host `https://apitest.visaacceptance.com` or Production host `https://api.visaacceptance.com`. Do not use an Authorize.Net host.
5. Treat Optional request and response MLE as required. Name `encryptedRequest` and `encryptedResponse`. RSA is RSA-OAEP-256. Do not copy crypto samples.
6. Do not require a hand-built auth-header helper as the coding path. Use the official client.
7. The developer may keep status and error text. Do not log the capture-context JWT, the complete-result JWT, a PAN, or a CVV. Prefer Unified Checkout when the current integration is hosted capture.
8. Ask whether this is a partner or technology-partner integration when the code and the answers do not show one. Do not add `clientReferenceInformation.partner.solutionId` because a usual partner option exists. OAuth stays out.

{official_sdk_resources(language)}
""".strip()

    header_helper = (
        "Add one server-side helper only if the answered form is a hand-built JWT. "
        "Do not add that helper as the required path for the REST Client SDK."
    )
    if form == "p12":
        env_lines = (
            "   - `VAS_SMB_MERCHANT_ID`, `VAS_SMB_API_KEY_ID`\n"
            "   - P12 form: `VAS_SMB_P12_PATH`, `VAS_SMB_P12_PASSWORD`"
        )
        form_line = "Requested form: P12 certificate."
    else:
        env_lines = (
            "   - `VAS_SMB_MERCHANT_ID`, `VAS_SMB_API_KEY_ID`\n"
            "   - Shared secret key pair form: `VAS_SMB_SECRET_KEY`"
        )
        form_line = "Requested form: shared secret key pair. `VAS_SMB_SECRET_KEY` signs the JWT."
    return f"""### Code-change suggestions — JWT ({lang_label})

{form_line}

1. Replace ANET credential settings with:
{env_lines}
2. {header_helper}
3. JWT claims include `request-method`, `request-resource-path`, and `v-c-jwt-version` `2`. `exp` is Unix seconds and cannot exceed two minutes after `iat`. Digest is a JWT claim.
4. Point the VAS base URL at Sandbox first (`VAS_SMB_RUN_ENVIRONMENT=https://apitest.visaacceptance.com`), then swap host and keys for Production `https://api.visaacceptance.com`. Do not use an Authorize.Net host for VAS JWT calls.
5. The developer may keep status and error text. Do not log the capture-context JWT, the complete-result JWT, a PAN, or a CVV. Prefer Unified Checkout when the current integration is hosted capture.
6. Treat Optional MLE endpoints as required. Name the shapes `encryptedRequest` and `encryptedResponse`. Do not copy crypto samples from this MCP.
7. Ask whether this is a partner or technology-partner integration when the code and the answers do not show one. Do not add `clientReferenceInformation.partner.solutionId` because a usual partner option exists. OAuth stays out.
""".strip()


def jwt_auth_template(language: str = "", jwt_form: str = "") -> str:
    form = normalize_jwt_form(jwt_form)
    lang = normalize_language(language)
    if not form:
        return "\n\n".join(
            [
                describe_jwt_plan(),
                unanswered_form_overview(),
                "Ask which JWT form to use before a coding start.",
            ]
        )
    if form == "rest_sdk":
        return "\n\n".join(
            [
                "### jwt_auth — REST Client SDK",
                rest_sdk_setup_reply(language=language),
                jwt_code_change_suggestions(language, "rest_sdk"),
            ]
        )
    sketch_lang = "Node.js" if lang == "node" else "the answered language"
    setup = p12_setup_steps() if form == "p12" else shared_secret_setup_steps()
    return "\n\n".join(
        [
            setup,
            describe_jwt_plan(),
            jwt_code_change_suggestions(language, form),
            f"### JWT form sketch ({sketch_lang}, placeholders only)\n\n"
            "Headers are `content-type`, `host`, and `Authorization: Bearer`. "
            "The merchant id is a JWT claim. Do not send `v-c-merchant-id` as an HTTP header. "
            "Do not use `v-c-date`.",
        ]
    )
