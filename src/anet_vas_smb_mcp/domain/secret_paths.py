"""Secret-looking path names refused by gather and inventory.

Guidance only. This module does not send a payment or invent merchant values.
"""

from __future__ import annotations

import re

SECRET_PATH_NAMES = {
    ".dev.vars",
    ".env",
    ".p12",
    ".pem",
    ".key",
    ".pfx",
    "id_rsa",
    "id_dsa",
    ".npmrc",
    ".pypirc",
    ".netrc",
    "_netrc",
    ".git-credentials",
    ".htpasswd",
    ".pgpass",
}


SECRET_PATH_SUFFIXES = (
    ".p12",
    ".pem",
    ".key",
    ".pfx",
    ".env",
    ".crt",
    ".cer",
    ".der",
    ".p8",
    ".keystore",
    ".jks",
)


SECRET_PATH_PREFIXES = (".env", "id_rsa", "id_dsa", "id_ed25519", "id_ecdsa", "credentials", "secrets.")


SECRET_CONFIG_SUFFIXES = (
    "",
    ".yml",
    ".yaml",
    ".json",
    ".toml",
    ".ini",
    ".cfg",
    ".conf",
    ".xml",
    ".properties",
    ".txt",
    ".config",
    ".vars",
)


_ENV_VARIANT_RE = re.compile(r"^env\.(?:local|prod|production|dev|development|staging|stage|test|sandbox|live)(?:\.|$)")


def is_secret_path_name(path: str) -> bool:
    """True for files that hold secrets: env files, keys, certs, credential and secrets configs.

    ``appsettings*.json`` is not refused here: it usually holds non-secret config the scan
    needs, so gather reads it and masks secret-named values instead.
    """
    name = path.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1].lower()
    if not name:
        return False
    if name in SECRET_PATH_NAMES:
        return True
    if name.endswith(SECRET_PATH_SUFFIXES):
        return True
    if name.startswith(SECRET_PATH_PREFIXES):
        return True
    if _ENV_VARIANT_RE.match(name):
        return True
    if "secret" in name:
        suffix = name[name.rfind("."):] if "." in name.lstrip(".") else ""
        if suffix in SECRET_CONFIG_SUFFIXES:
            return True
    return False
