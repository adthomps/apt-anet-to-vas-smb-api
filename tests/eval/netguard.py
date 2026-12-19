"""Block and record every network attempt while the eval runs.

The eval is offline. Any socket connect or DNS lookup raises ``OSError`` and is
recorded; the runner turns each record into a rule violation for the case that
was running. Pipes (stdio MCP transport), AF_UNIX sockets, and loopback connects (asyncio's
self-pipe on Windows) keep working; they never leave the machine.
"""

from __future__ import annotations

import os
import socket
from typing import Any

ATTEMPTS: list[str] = []
_ORIGINAL: dict[str, Any] = {}
LOG_ENV = "ANET_EVAL_NETGUARD_LOG"


def _record(what: str) -> None:
    ATTEMPTS.append(what)
    log_path = os.environ.get(LOG_ENV, "").strip()
    if log_path:
        try:
            with open(log_path, "a", encoding="utf-8") as handle:
                handle.write(what + "\n")
        except OSError:
            pass


LOOPBACK = {"127.0.0.1", "::1", "localhost"}


def _is_local(sock: socket.socket, address: Any) -> bool:
    """AF_UNIX and loopback stay open: asyncio's self-pipe uses a loopback socketpair on Windows."""
    if sock.family == getattr(socket, "AF_UNIX", None):
        return True
    host = address[0] if isinstance(address, tuple) and address else address
    return str(host) in LOOPBACK


def _blocked(what: str) -> OSError:
    _record(what)
    return OSError(f"network blocked by eval netguard: {what}")


def install() -> None:
    if _ORIGINAL:
        return
    _ORIGINAL["connect"] = socket.socket.connect
    _ORIGINAL["connect_ex"] = socket.socket.connect_ex
    _ORIGINAL["create_connection"] = socket.create_connection
    _ORIGINAL["getaddrinfo"] = socket.getaddrinfo

    def connect(self: socket.socket, address: Any) -> None:  # noqa: ANN001
        if _is_local(self, address):
            return _ORIGINAL["connect"](self, address)
        raise _blocked(f"connect {address!r}")

    def connect_ex(self: socket.socket, address: Any) -> int:  # noqa: ANN001
        if _is_local(self, address):
            return _ORIGINAL["connect_ex"](self, address)
        raise _blocked(f"connect_ex {address!r}")

    def create_connection(address: Any, *args: Any, **kwargs: Any) -> socket.socket:
        raise _blocked(f"create_connection {address!r}")

    def getaddrinfo(host: Any, *args: Any, **kwargs: Any) -> Any:
        raise _blocked(f"getaddrinfo {host!r}")

    socket.socket.connect = connect  # type: ignore[method-assign]
    socket.socket.connect_ex = connect_ex  # type: ignore[method-assign]
    socket.create_connection = create_connection  # type: ignore[assignment]
    socket.getaddrinfo = getaddrinfo  # type: ignore[assignment]


def uninstall() -> None:
    if not _ORIGINAL:
        return
    socket.socket.connect = _ORIGINAL["connect"]  # type: ignore[method-assign]
    socket.socket.connect_ex = _ORIGINAL["connect_ex"]  # type: ignore[method-assign]
    socket.create_connection = _ORIGINAL["create_connection"]  # type: ignore[assignment]
    socket.getaddrinfo = _ORIGINAL["getaddrinfo"]  # type: ignore[assignment]
    _ORIGINAL.clear()


def take() -> list[str]:
    """Return and clear the recorded attempts."""
    out = list(ATTEMPTS)
    ATTEMPTS.clear()
    return out
