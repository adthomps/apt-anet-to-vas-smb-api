"""Process flags for stdio vs read-only streamable HTTP.

Guidance only. This module does not send a payment.
"""

from __future__ import annotations

read_only_http = False


def set_read_only_http(value: bool) -> None:
    global read_only_http
    read_only_http = bool(value)


def github_https_source(source: str) -> bool:
    text = (source or "").strip().lower()
    return text.startswith("https://github.com/") or text.startswith("https://raw.githubusercontent.com/")
