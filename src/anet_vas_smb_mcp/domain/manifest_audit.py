"""Audit dependency manifests gathered with the merchant excerpts.

Reports Authorize.Net SDK packages, coexisting payment gateways, and
language runtimes against the official REST Client SDK editions page.
Does not invent merchant values and does not send a payment.
"""

from __future__ import annotations

import json
import re
from typing import Any

from anet_vas_smb_mcp.domain.scan_rank import is_manifest_path
from anet_vas_smb_mcp.utils.untrusted import quote_untrusted

# Official editions: https://developer.visaacceptance.com/resources/rest-api-sdks.html
# Product Editions lists Node.js 14.21.3+. The Node Getting Started block on the
# same page still lists 6.17.1+. Comparisons use Product Editions and name the page.
SDK_RUNTIME_PAGE = "https://developer.visaacceptance.com/resources/rest-api-sdks.html"

_ANET_PACKAGES = (
    (re.compile(r'"authorizenet"\s*:', re.I), "authorizenet"),
    (re.compile(r"authorizenet/authorizenet", re.I), "authorizenet/authorizenet"),
    (re.compile(r"AuthorizeNet(?:\.Api)?", re.I), "AuthorizeNet"),
    (re.compile(r"net\.authorize", re.I), "net.authorize"),
    (re.compile(r"(?m)^authorizenet(?:[=<>!~]|$)"), "authorizenet"),
    (re.compile(r"github.com/authorizenet/authorizenet", re.I), "authorizenet"),
)

_GATEWAYS = (
    ("Stripe", re.compile(r"\bstripe\b", re.I)),
    ("Braintree", re.compile(r"\bbraintree\b", re.I)),
    ("PayPal", re.compile(r"\bpaypal(?:-rest-sdk|sdk-core|-checkout)?\b", re.I)),
    ("Adyen", re.compile(r"\badyen\b", re.I)),
)

_PY_REQUIRES = re.compile(r'requires-python\s*=\s*["\']([^"\']+)["\']', re.I)
_NODE_ENGINES = re.compile(r'"engines"\s*:\s*\{[^}]*"node"\s*:\s*"([^"]+)"', re.I | re.S)
_PHP_REQUIRE = re.compile(r'"php"\s*:\s*"([^"]+)"', re.I)
_DOTNET_TFM = re.compile(r"<TargetFramework(?:s)?>([^<]+)</TargetFramework", re.I)
_JAVA_RELEASE = re.compile(
    r"(?:maven\.compiler\.(?:release|source)|JavaVersion\.VERSION_|sourceCompatibility\s*=\s*['\"]?)(\d+)",
    re.I,
)
_RUBY_VERSION = re.compile(r'required_ruby_version\s*=\s*["\']([^"\']+)["\']', re.I)
_GO_VERSION = re.compile(r"(?m)^go\s+(\d+\.\d+)")


def _version_tuple(text: str) -> tuple[int, ...]:
    nums = [int(part) for part in re.findall(r"\d+", text)[:3]]
    return tuple(nums) if nums else ()


def _below(found: str, minimum: str) -> bool:
    left = _version_tuple(found)
    right = _version_tuple(minimum)
    if not left or not right:
        return False
    width = max(len(left), len(right))
    left = left + (0,) * (width - len(left))
    right = right + (0,) * (width - len(right))
    return left < right


def audit_manifests(items: list[dict[str, Any]]) -> dict[str, Any]:
    """Return SDK packages, gateway coexistence, and runtime notes from excerpts."""
    packages: list[dict[str, str]] = []
    gateways: list[str] = []
    runtimes: list[dict[str, str]] = []
    seen_pkg: set[str] = set()
    seen_gw: set[str] = set()
    for item in items:
        if item.get("refused"):
            continue
        path = str(item.get("path") or "")
        excerpt = str(item.get("excerpt") or "")
        if not path or not excerpt:
            continue
        blob = excerpt
        manifest = is_manifest_path(path)
        if manifest or path.lower().endswith((".csproj", ".json", ".txt", ".toml", ".xml", ".mod")):
            for pattern, label in _ANET_PACKAGES:
                if pattern.search(blob) and label not in seen_pkg:
                    packages.append({"package": label, "path": path})
                    seen_pkg.add(label)
            for name, pattern in _GATEWAYS:
                if pattern.search(blob) and name not in seen_gw:
                    gateways.append(name)
                    seen_gw.add(name)
        if manifest:
            runtimes.extend(_runtime_rows(path, excerpt))
    coexistence = bool(gateways) and bool(packages or _anet_in_items(items))
    return {
        "anet_packages": packages,
        "other_gateways": gateways,
        "coexistence_warning": coexistence,
        "runtimes": runtimes,
        "sdk_runtime_page": SDK_RUNTIME_PAGE,
    }


def _anet_in_items(items: list[dict[str, Any]]) -> bool:
    for item in items:
        excerpt = str(item.get("excerpt") or "")
        if re.search(r"authorize\.net|authorizenet|x_fp_hash|createTransactionRequest", excerpt, re.I):
            return True
    return False


def _runtime_rows(path: str, excerpt: str) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    name = path.replace("\\", "/").rsplit("/", 1)[-1].lower()
    if name == "pyproject.toml" or name == "requirements.txt":
        match = _PY_REQUIRES.search(excerpt)
        if match:
            rows.append(_compare_runtime("Python", match.group(1), "3.6", path))
        elif re.search(r"python_requires\s*=", excerpt, re.I):
            found = re.search(r'python_requires\s*=\s*["\']([^"\']+)["\']', excerpt, re.I)
            if found:
                rows.append(_compare_runtime("Python", found.group(1), "3.6", path))
    if name == "package.json":
        match = _NODE_ENGINES.search(excerpt)
        if match:
            rows.append(_compare_runtime("Node.js", match.group(1), "14.21.3", path))
        else:
            try:
                payload = json.loads(excerpt)
            except json.JSONDecodeError:
                payload = {}
            engines = payload.get("engines") if isinstance(payload, dict) else None
            if isinstance(engines, dict) and engines.get("node"):
                rows.append(_compare_runtime("Node.js", str(engines["node"]), "14.21.3", path))
    if name == "composer.json":
        match = _PHP_REQUIRE.search(excerpt)
        if match:
            rows.append(_compare_runtime("PHP", match.group(1), "8.0.0", path))
    if name.endswith(".csproj"):
        match = _DOTNET_TFM.search(excerpt)
        if match:
            rows.append(_compare_dotnet(match.group(1).strip(), path))
    if name == "pom.xml" or name.startswith("build.gradle"):
        match = _JAVA_RELEASE.search(excerpt)
        if match:
            rows.append(_compare_java(match.group(1), path))
    if name == "gemfile":
        match = _RUBY_VERSION.search(excerpt)
        if match:
            rows.append(_compare_runtime("Ruby", match.group(1), "2.5.0", path))
    return rows


def _compare_runtime(language: str, found: str, minimum: str, path: str) -> dict[str, str]:
    status = "meets"
    if _below(found, minimum):
        status = "below"
    return {
        "language": language,
        "found": found,
        "minimum": minimum,
        "status": status,
        "path": path,
    }


def _compare_java(found: str, path: str) -> dict[str, str]:
    status = "meets"
    try:
        version = int(found)
    except ValueError:
        version = 0
    if version and version > 19:
        status = "above_listed"
    return {
        "language": "Java",
        "found": found,
        "minimum": "up to Java 19",
        "status": status,
        "path": path,
    }


def _compare_dotnet(found: str, path: str) -> dict[str, str]:
    lowered = found.lower()
    status = "confirm"
    listed = (
        "net461",
        "net472",
        "net48",
        "net481",
        "netcoreapp3.1",
        "net5",
        "net6",
        "net7",
        "netstandard2.1",
    )
    token = lowered.split(";")[0].strip()
    if any(token.startswith(item) or item in token for item in listed):
        status = "meets"
    elif token.startswith("net8") or token.startswith("net9") or token.startswith("net10"):
        status = "above_listed"
    return {
        "language": ".NET",
        "found": found,
        "minimum": ".NET Framework 4.6.1–4.8.1, .NET Core 3.1, .NET 5–7, .NET Standard 2.1",
        "status": status,
        "path": path,
    }


def render_manifest_audit(audit: dict[str, Any]) -> str:
    """Markdown block for gather and inventory. Empty when nothing was found."""
    packages = audit.get("anet_packages") or []
    gateways = audit.get("other_gateways") or []
    runtimes = audit.get("runtimes") or []
    if not packages and not gateways and not runtimes:
        return ""
    lines = ["## Manifest audit", ""]
    if packages:
        lines.append("Authorize.Net SDK packages shown in manifests:")
        for row in packages:
            lines.append(
                f"- {quote_untrusted(row.get('package'))} in {quote_untrusted(row.get('path'))}"
            )
        lines.append("")
    if gateways:
        named = ", ".join(gateways)
        if audit.get("coexistence_warning"):
            lines.append(
                f"Coexistence warning: {named} also appears beside Authorize.Net. "
                "Do not treat the other gateway as the VAS SMB destination."
            )
        else:
            lines.append(f"Other payment gateways shown in manifests: {named}.")
        lines.append("")
    if runtimes:
        lines.append(
            "Language runtimes compared with the official REST Client SDK editions page "
            f"({SDK_RUNTIME_PAGE}):"
        )
        for row in runtimes:
            status = row.get("status")
            found = quote_untrusted(row.get("found"))
            language = row.get("language")
            minimum = row.get("minimum")
            path = quote_untrusted(row.get("path"))
            if status == "below":
                lines.append(
                    f"- {language} {found} in {path} is below the listed {minimum}."
                )
            elif status == "above_listed":
                lines.append(
                    f"- {language} {found} in {path} is outside the versions listed on that page "
                    f"({minimum}). Confirm the current SDK support before coding."
                )
            elif status == "confirm":
                lines.append(
                    f"- {language} {found} in {path} is not one of the versions listed on that page "
                    f"({minimum}). Confirm support before coding."
                )
            else:
                lines.append(
                    f"- {language} {found} in {path} meets the listed {minimum}."
                )
        lines.append("")
    lines.append("This audit does not install an SDK and does not send a payment.")
    return "\n".join(lines).rstrip() + "\n"
