"""Shared masking for secrets and card numbers in user input echoed by tools and prompts.

One helper for every place this MCP repeats what the user typed: unknown-topic replies,
"path was not found" replies, prompt text, and gathered config excerpts. It masks:

- named secret assignments (``key=value``, ``key: value``, JSON ``"key": "value"``,
  XML ``<key>value</key>``, and setter calls such as ``setTransactionKey("value")``)
  for names like transactionKey, sharedSecret, apiKey, password, privateKey, token;
- long base64 (24+ chars) and hex (32+ chars) blobs outside URLs;
- 13-19 digit card-number-like values that pass the Luhn check.

Environment lookups (``process.env.X``, ``os.getenv(...)``) and placeholders
(``VAS_SMB_*``, ``<your-key>``) are not treated as secrets.
"""

from __future__ import annotations

import functools
import inspect
import json
import re
from typing import Any, Callable, Iterable

from anet_vas_smb_mcp.utils.constants import PortalUrls

REDACTED = "<redacted>"
KIND_KEY = "key"
KIND_BLOB = "blob"
KIND_PAN = "pan"

_NAME_CORE = (
    r"(?:transaction[_-]?key|trans[_-]?key|tran[_-]?key|shared[_-]?secret|secret(?:[_-]?key)?"
    r"|api[_-]?key|password|passwd|private[_-]?key|client[_-]?key|signature[_-]?key"
    r"|access[_-]?token|auth[_-]?token|token|p12[_-]?password|key[_-]?password)"
)
# Optional prefix such as ANET_, VAS_SMB_, merchant, set (setTransactionKey).
SECRET_NAME = r"(?<![A-Za-z0-9_])(?P<name>[A-Za-z0-9_]{0,24}?" + _NAME_CORE + r")(?![A-Za-z0-9_])"

_ASSIGN_RE = re.compile(
    SECRET_NAME
    + r"(?P<sep>[\"']?\s*(?:=>|:=|=|:)\s*)"
    + r"(?:(?P<q>[\"'])(?P<qval>[^\"'\r\n]{1,512})(?P=q)|(?P<val>[^\s\"'<>,;&)}\]]{1,512}))",
    re.IGNORECASE,
)
_CALL_RE = re.compile(
    SECRET_NAME + r"(?P<sep>\s*\(\s*)(?P<q>[\"'])(?P<qval>[^\"'\r\n]{1,512})(?P=q)",
    re.IGNORECASE,
)
_XML_RE = re.compile(
    r"<(?P<tag>[A-Za-z0-9_:]{0,24}?" + _NAME_CORE + r")>(?P<val>[^<\r\n]{1,512})</(?P=tag)>",
    re.IGNORECASE,
)
_URL_RE = re.compile(r"https?://[^\s`'\"<>]+", re.IGNORECASE)
_B64_RE = re.compile(r"(?<![A-Za-z0-9+/=_.-])[A-Za-z0-9+/]{24,}={0,2}(?![A-Za-z0-9+/=_-])")
_HEX_RE = re.compile(r"(?<![A-Za-z0-9_])[0-9a-fA-F]{32,}(?![A-Za-z0-9_])")
_PAN_RE = re.compile(r"(?<![0-9])(?:[0-9][ -]?){12,18}[0-9](?![0-9])")
_PEM_RE = re.compile(
    r"-----BEGIN [A-Z ]*(?:PRIVATE KEY|CERTIFICATE)-----[\s\S]*?-----END [A-Z ]*(?:PRIVATE KEY|CERTIFICATE)-----",
    re.IGNORECASE,
)

_LOOKUP_RE = re.compile(
    r"(?i)^(?:process\.env|import\.meta\.env|os\.environ|os\.getenv|getenv|system\.getenv|environment\."
    r"|env[\[(.]|\$env|\$\{|\$_(?:env|server)|%[A-Za-z_]+%|config[\[(.]|settings[\[.]|configuration[\[.])"
)
_PLACEHOLDER_RE = re.compile(
    r"(?i)^(?:<.*>|\{\{.*\}\}|\$\{.*\}|x{4,}|\*+|\.\.\.|changeme|replace[_-]?me.*|your[_-].*|todo|none|null"
    r"|true|false|undefined|redacted|example.*|placeholder.*)$"
)
_ENV_NAME_RE = re.compile(r"^[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+$")

ROTATE_KEY_ADVICE = (
    "- A secret-looking value in your input was masked. Treat it as exposed and rotate that key: "
    f"VAS SMB keys in the VAS SMB portal (Sandbox {PortalUrls.SANDBOX} or Production "
    f"{PortalUrls.PRODUCTION}); Authorize.Net keys in the Authorize.Net Merchant Interface. "
    "Keep keys in the secret store, not in chat."
)
PAN_ADVICE = (
    "- A card-number-like value in your input was masked. Do not paste real card numbers into chat or code."
)


def _luhn_ok(digits: str) -> bool:
    total = 0
    for index, char in enumerate(reversed(digits)):
        value = ord(char) - 48
        if index % 2 == 1:
            value *= 2
            if value > 9:
                value -= 9
        total += value
    return total % 10 == 0


def is_luhn_pan(text: str) -> bool:
    digits = re.sub(r"[ -]", "", text)
    return digits.isdigit() and 13 <= len(digits) <= 19 and _luhn_ok(digits)


def find_pans(text: str) -> list[str]:
    """Return Luhn-valid 13-19 digit card-number-like values in ``text``."""
    return [m.group(0) for m in _PAN_RE.finditer(text or "") if is_luhn_pan(m.group(0))]


def is_secret_literal(value: str) -> bool:
    """True when ``value`` looks like a literal secret rather than a lookup or placeholder."""
    raw = (value or "").strip()
    if len(raw) < 6 or REDACTED in raw:
        return False
    if _LOOKUP_RE.match(raw) or _PLACEHOLDER_RE.match(raw):
        return False
    if raw.upper().startswith("VAS_SMB_") or _ENV_NAME_RE.match(raw):
        return False
    return True


def _unquoted_literal(value: str) -> bool:
    # Unquoted values that look like code expressions (a.b, f(x)) are not literals,
    # except JWT-shaped tokens.
    if value.startswith("eyJ"):
        return True
    return not re.search(r"[.()\[\]]", value)


def _blob_ok(candidate: str, kind: str) -> bool:
    body = candidate.rstrip("=")
    if kind == "hex":
        return bool(re.search(r"[0-9]", body) and re.search(r"[A-Fa-f]", body))
    if not (re.search(r"[0-9]", body) and re.search(r"[a-z]", body) and re.search(r"[A-Z]", body)):
        return False
    if "/" in body and not (candidate.endswith("=") or "+" in body):
        return False  # likely a path
    return True


def find_secret_values(text: str) -> list[tuple[str, str]]:
    """Return ``(value, kind)`` pairs for every secret-looking value in ``text``."""
    found: list[tuple[str, str]] = []
    if not text:
        return found
    for regex in (_ASSIGN_RE, _CALL_RE):
        for match in regex.finditer(text):
            quoted = match.group("qval")
            value = quoted if quoted is not None else match.group("val")
            if not value:
                continue
            if quoted is None and not _unquoted_literal(value):
                continue
            if is_secret_literal(value):
                found.append((value, KIND_KEY))
    for match in _XML_RE.finditer(text):
        value = match.group("val").strip()
        if is_secret_literal(value):
            found.append((value, KIND_KEY))
    url_spans = [m.span() for m in _URL_RE.finditer(text)]

    def in_url(pos: int) -> bool:
        return any(start <= pos < end for start, end in url_spans)

    for match in _B64_RE.finditer(text):
        if not in_url(match.start()) and _blob_ok(match.group(0), "b64"):
            found.append((match.group(0), KIND_BLOB))
    for match in _HEX_RE.finditer(text):
        if not in_url(match.start()) and _blob_ok(match.group(0), "hex"):
            found.append((match.group(0), KIND_BLOB))
    for pan in find_pans(text):
        found.append((pan, KIND_PAN))
    for match in _PEM_RE.finditer(text):
        found.append((match.group(0), KIND_KEY))
    return found


def _mask_pan(value: str) -> str:
    digits = re.sub(r"[ -]", "", value)
    return f"<redacted card ending {digits[-4:]}>"


def _replacement(value: str, kind: str) -> str:
    return _mask_pan(value) if kind == KIND_PAN else REDACTED


def mask_secrets(text: str) -> tuple[str, set[str]]:
    """Mask secret-looking values in ``text``. Returns (masked text, kinds masked)."""
    if not text:
        return text or "", set()
    values = find_secret_values(text)
    return _replace_values(text, values)


def _replace_values(text: str, values: Iterable[tuple[str, str]]) -> tuple[str, set[str]]:
    kinds: set[str] = set()
    # Longest first so a value that contains another is replaced whole.
    for value, kind in sorted(set(values), key=lambda row: len(row[0]), reverse=True):
        replacement = _replacement(value, kind)
        variants = {value, json.dumps(value)[1:-1]}
        for variant in variants:
            if variant and variant in text:
                text = text.replace(variant, replacement)
                kinds.add(kind)
    return text, kinds


def mask_text(text: str) -> str:
    """Mask and return text only."""
    return mask_secrets(text)[0]


def advice_lines(kinds: Iterable[str]) -> list[str]:
    kinds = set(kinds)
    lines: list[str] = []
    if kinds & {KIND_KEY, KIND_BLOB}:
        lines.append(ROTATE_KEY_ADVICE)
    if KIND_PAN in kinds:
        lines.append(PAN_ADVICE)
    return lines


def mask_named_values(text: str) -> tuple[str, bool]:
    """Mask only named secret assignments (not blobs or card numbers). For config excerpts."""
    if not text:
        return text or "", False
    values = [row for row in find_secret_values(text) if row[1] == KIND_KEY]
    if not values:
        return text, False
    out = text
    changed = False
    for regex in (_ASSIGN_RE, _CALL_RE):

        def repl(match: re.Match[str]) -> str:
            nonlocal changed
            quoted = match.group("qval")
            value = quoted if quoted is not None else match.group("val")
            if quoted is None and not _unquoted_literal(value):
                return match.group(0)
            if not is_secret_literal(value):
                return match.group(0)
            changed = True
            q = match.group("q") or ""
            return f"{match.group('name')}{match.group('sep')}{q}{REDACTED}{q}"

        out = regex.sub(repl, out)

    def xml_repl(match: re.Match[str]) -> str:
        nonlocal changed
        if not is_secret_literal(match.group("val").strip()):
            return match.group(0)
        changed = True
        return f"<{match.group('tag')}>{REDACTED}</{match.group('tag')}>"

    out = _XML_RE.sub(xml_repl, out)
    return out, changed


def _string_inputs(args: tuple[Any, ...], kwargs: dict[str, Any]) -> list[str]:
    found: list[str] = []
    for value in list(args) + list(kwargs.values()):
        if isinstance(value, str) and value:
            found.append(value)
            continue
        if isinstance(value, (dict, list)):
            try:
                found.append(json.dumps(value, ensure_ascii=True))
            except (TypeError, ValueError):
                found.extend(str(item) for item in _nested_strings(value) if item)
            continue
        dump = getattr(value, "model_dump", None)
        if callable(dump):
            try:
                found.append(json.dumps(dump(exclude_none=True), ensure_ascii=True))
            except (TypeError, ValueError):
                continue
    return found


def _nested_strings(data: Any) -> Iterable[str]:
    if isinstance(data, str):
        yield data
    elif isinstance(data, dict):
        for key, value in data.items():
            yield from _nested_strings(key)
            yield from _nested_strings(value)
    elif isinstance(data, list):
        for value in data:
            yield from _nested_strings(value)


def _input_secret_values(text: str) -> list[tuple[str, str]]:
    """Secret values in one tool argument.

    Free text gets full detection. Structured JSON (excerpts, answers) gets named-key
    detection only, so integrity hashes and demo card numbers in source excerpts are left
    to the inventory's own redaction and sample-value rules.
    """
    stripped = text.strip()
    if stripped[:1] in {"[", "{"}:
        try:
            data = json.loads(stripped)
        except (ValueError, RecursionError):
            data = None
        if isinstance(data, (dict, list)):
            values = [row for row in find_secret_values(text) if row[0] and row[1] == KIND_KEY]
            for nested in _nested_strings(data):
                values.extend(row for row in find_secret_values(nested) if row[1] == KIND_KEY)
            if isinstance(data, dict):
                for key, value in data.items():
                    if isinstance(value, str) and re.fullmatch(SECRET_NAME, str(key), re.IGNORECASE):
                        if is_secret_literal(value):
                            values.append((value, KIND_KEY))
            return values
    return find_secret_values(text)


def _secret_values(inputs: Iterable[str]) -> tuple[list[tuple[str, str]], set[str]]:
    values: list[tuple[str, str]] = []
    pasted_kinds: set[str] = set()
    for text in inputs:
        found = _input_secret_values(text)
        values.extend(found)
        if found and text.strip()[:1] not in {"[", "{"}:
            pasted_kinds |= {kind for _value, kind in found}
    return values, pasted_kinds


def _mask_tree(data: Any, values: list[tuple[str, str]]) -> Any:
    if isinstance(data, str):
        masked, _kinds = _replace_values(data, values)
        return masked
    if isinstance(data, dict):
        return {key: _mask_tree(value, values) for key, value in data.items()}
    if isinstance(data, list):
        return [_mask_tree(value, values) for value in data]
    return data


def redact_echo(output: Any, inputs: Iterable[str]) -> Any:
    """Replace any secret value found in ``inputs`` wherever it appears in ``output``.

    Adds the rotate/do-not-paste advice when the input held a secret-looking value.
    CallToolResult content and structuredContent are both masked.
    """
    values, pasted_kinds = _secret_values(inputs)
    if not isinstance(output, str):
        content = getattr(output, "content", None)
        if content:
            for block in content:
                text = getattr(block, "text", None)
                if isinstance(text, str):
                    masked = redact_echo(text, inputs)
                    if masked != text:
                        try:
                            block.text = masked
                        except Exception:  # noqa: BLE001
                            pass
        structured = getattr(output, "structuredContent", None)
        if values and isinstance(structured, (dict, list)):
            try:
                output.structuredContent = _mask_tree(structured, values)
            except Exception:  # noqa: BLE001
                pass
        return output
    if not values:
        return output
    masked, kinds = _replace_values(output, values)
    if REDACTED in masked or "<redacted card ending" in masked:
        kinds |= {kind for _value, kind in values}
    kinds |= pasted_kinds
    lines = [line for line in advice_lines(kinds) if line not in masked]
    if lines:
        masked = masked.rstrip("\n") + "\n\n" + "\n".join(lines)
    return masked


def echo_safe(fn: Callable[..., Any]) -> Callable[..., Any]:
    """Decorate a tool or prompt so no secret from its string arguments is echoed back."""
    if inspect.iscoroutinefunction(fn):

        @functools.wraps(fn)
        async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
            result = await fn(*args, **kwargs)
            return redact_echo(result, _string_inputs(args, kwargs))

        return async_wrapper

    @functools.wraps(fn)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        result = fn(*args, **kwargs)
        return redact_echo(result, _string_inputs(args, kwargs))

    return wrapper


def find_pems(text: str) -> list[str]:
    """Return PEM private-key or certificate blocks found in ``text``."""
    if not text:
        return []
    return [match.group(0) for match in _PEM_RE.finditer(text)]


def find_named_secrets(text: str) -> list[tuple[str, str]]:
    """Return ``(name, value)`` for named secret assignments whose value is a literal."""
    found: list[tuple[str, str]] = []
    if not text:
        return found
    for regex in (_ASSIGN_RE, _CALL_RE):
        for match in regex.finditer(text):
            quoted = match.group("qval")
            value = quoted if quoted is not None else match.group("val")
            if not value or (quoted is None and not _unquoted_literal(value)):
                continue
            if is_secret_literal(value):
                found.append((match.group("name"), value))
    for match in _XML_RE.finditer(text):
        value = match.group("val").strip()
        if is_secret_literal(value):
            found.append((match.group("tag"), value))
    return found
