"""Excerpt helpers shared by inventory, plan, and workstream detection.

Pure functions over the ``[{"path", "excerpt"}]`` list the client passes. No
disk, no network. They answer four questions the rest of the tools need:

- Is a path documentation or prose (README, ``*.md``, ``*.txt``)? Docs are
  "mentioned in docs", never a code signal for product or companions.
- What does the code look like with comments removed? Comments and prose never
  become checkout facts (a comment saying "set currency to EUR" is not a
  currency).
- Where (path and line) was a signal found?
- What language, environment, and secret store does the code show?
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any, Iterable

DOC_SUFFIXES = (".md", ".markdown", ".txt", ".rst", ".adoc")
DOC_NAMES = {"readme", "license", "licence", "changelog", "notice", "authors", "contributing"}
# Scoring and expectation files name products that must be absent. They are not merchant code.
EXPECTATION_FILE_NAMES = {
    "expected-findings.json",
    "expect.json",
    "expected.json",
    "expectations.json",
}
_TEST_DIR = re.compile(r"(?:^|/)(?:tests?|__tests__|specs?)/", re.I)
_TEST_FILE = re.compile(
    r"^(?:test[-_].+|.*[-_.](?:test|spec))\.(?:[cm]?js|tsx?|jsx|py|php|rb|java|cs|go)$",
    re.I,
)
_ABSENCE_ASSERTION = re.compile(
    r"""(?i)(?:includes|contains)\(\s*['"][^'"]+['"]\s*\)\s*,\s*false"""
)
_NOT_PRESENT_KEY = re.compile(r"""['"]not_present['"]\s*:""", re.I)

# Server-side languages by file suffix. Browser-only files are handled apart.
SERVER_SUFFIX_LANGUAGE = {
    ".php": "php",
    ".phtml": "php",
    ".py": "python",
    ".rb": "ruby",
    ".java": "java",
    ".kt": "java",
    ".cs": "csharp",
    ".go": "go",
    ".ts": "typescript",
    ".mts": "typescript",
    ".cts": "typescript",
    ".js": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".jsx": "javascript",
    ".tsx": "typescript",
}
# Templates and project files that name a server language without being code.
TEMPLATE_SUFFIX_LANGUAGE = {
    ".cshtml": "csharp",
    ".razor": "csharp",
    ".csproj": "csharp",
    ".twig": "php",
    ".tpl": "php",
    ".gradle": "java",
}
MANIFEST_LANGUAGE = {
    "composer.json": "php",
    "package.json": "javascript",
    "requirements.txt": "python",
    "pyproject.toml": "python",
    "setup.py": "python",
    "pipfile": "python",
    "pom.xml": "java",
    "build.gradle": "java",
    "build.gradle.kts": "java",
    "gemfile": "ruby",
    "go.mod": "go",
    "tsconfig.json": "typescript",
}
BROWSER_SUFFIXES = (".html", ".htm", ".vue", ".liquid", ".cshtml", ".razor", ".phtml", ".twig", ".tpl")
_BROWSER_DIR = re.compile(r"(?:^|/)(?:public|static|wwwroot|assets|www|js|frontend|client)/", re.I)
_NODE_SERVER = re.compile(
    r"require\(\s*['\"](?:express|authorizenet|http|https|fs|dotenv|koa|fastify)['\"]\s*\)"
    r"|module\.exports|process\.env|from\s+['\"](?:express|authorizenet|node:)"
    r"|export\s+(?:async\s+)?function|export\s+const\s+(?:action|loader)\b",
)


def norm_path(path: str) -> str:
    return str(path or "").replace("\\", "/")


def base_name(path: str) -> str:
    return norm_path(path).rsplit("/", 1)[-1]


def is_doc_path(path: str) -> bool:
    """README, Markdown, plain-text, and other prose files."""
    name = base_name(path).lower()
    if name.endswith(DOC_SUFFIXES):
        # requirements.txt is a manifest, not prose.
        return name not in {"requirements.txt", "requirements-dev.txt", "constraints.txt"}
    stem = name.split(".", 1)[0]
    return stem in DOC_NAMES and "." not in name


def is_expectation_path(path: str) -> bool:
    """True for scoring or expectation files, which are not merchant code."""
    name = base_name(path).lower()
    if name in EXPECTATION_FILE_NAMES:
        return True
    return name.endswith(".expect.json") or name.endswith("-expect.json")


def is_test_path(path: str) -> bool:
    """True for test and spec files. Their fixture hosts are not merchant URLs."""
    lowered = "/" + norm_path(path).lower().lstrip("/")
    if _TEST_DIR.search(lowered):
        return True
    return bool(_TEST_FILE.match(base_name(path)))


def is_code_signal_path(path: str) -> bool:
    """Docs and scorecard files are not code signals."""
    return not is_doc_path(path) and not is_expectation_path(path)


def code_items(items: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    return [item for item in items if is_code_signal_path(str(item.get("path") or ""))]


def doc_items(items: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    return [item for item in items if is_doc_path(str(item.get("path") or ""))]


def live_items(items: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Merchant code and config. Docs, scorecards, and test files are left out."""
    return [item for item in code_items(items) if not is_test_path(str(item.get("path") or ""))]


def live_fact_blob(items: Iterable[dict[str, Any]]) -> str:
    """Comments stripped from live merchant code. Used for origin and return URLs."""
    return "\n".join(
        strip_comments(str(item.get("excerpt") or ""), str(item.get("path") or ""))
        for item in live_items(items)
    )


def strip_absence_assertions(text: str) -> str:
    """Remove a test assertion that a field is absent. Keep the rest of the line."""
    return _ABSENCE_ASSERTION.sub(" ", str(text or ""))


def inside_not_present_list(text: str, start: int) -> bool:
    """True when ``start`` sits inside a JSON ``not_present`` array."""
    before = text[:start]
    key = None
    for match in _NOT_PRESENT_KEY.finditer(before):
        key = match
    if key is None:
        return False
    rest = text[key.end() :]
    stripped = rest.lstrip()
    if not stripped.startswith("["):
        return False
    offset = key.end() + (len(rest) - len(stripped))
    depth = 0
    for index, char in enumerate(stripped):
        if char == "[":
            depth += 1
        elif char == "]":
            depth -= 1
            if depth == 0:
                return start <= offset + index
    return False


# --------------------------------------------------------------------------- comments

_BLOCK_COMMENT = re.compile(r"/\*.*?\*/", re.S)
_HTML_COMMENT = re.compile(r"<!--.*?-->", re.S)
_TWIG_COMMENT = re.compile(r"\{#.*?#\}", re.S)
_RAZOR_COMMENT = re.compile(r"@\*.*?\*@", re.S)
_PY_DOCSTRING = re.compile(r'^[ \t]*("""|\'\'\')[\s\S]*?\1', re.M)
# `//` comment that is not part of a URL (`https://`) or a string protocol-relative URL.
_LINE_SLASH = re.compile(r"(?<![:\"'\\/])//(?!/?[A-Za-z0-9.-]+\.[A-Za-z]{2,}/).*$", re.M)
_LINE_HASH = re.compile(r"(?:^|(?<=\s))#(?![!{\[]).*$", re.M)
_SLASH_LANGS = (".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx", ".mts", ".cts", ".java", ".kt", ".cs", ".go",
                ".php", ".phtml", ".gradle", ".css", ".scss", ".swift", ".c", ".cpp", ".h", ".vue",
                ".jsonc", ".razor", ".cshtml")
_HASH_LANGS = (".py", ".rb", ".php", ".phtml", ".yml", ".yaml", ".toml", ".ini", ".cfg", ".conf", ".sh",
               ".env.example", ".properties")
_HTML_LANGS = (".html", ".htm", ".xml", ".config", ".csproj", ".cshtml", ".razor", ".vue", ".liquid",
               ".phtml", ".twig", ".tpl")


def strip_comments(text: str, path: str = "") -> str:
    """Remove comments so prose inside code never becomes a fact. Keeps line count stable."""
    name = base_name(path).lower()

    def blank(match: re.Match[str]) -> str:
        return "\n" * match.group(0).count("\n")

    out = str(text or "")
    if name.endswith(_HTML_LANGS) or not name:
        out = _HTML_COMMENT.sub(blank, out)
    if name.endswith((".twig",)):
        out = _TWIG_COMMENT.sub(blank, out)
    if name.endswith((".cshtml", ".razor")):
        out = _RAZOR_COMMENT.sub(blank, out)
    if name.endswith(_SLASH_LANGS) or name.endswith(_HTML_LANGS) or not name:
        out = _BLOCK_COMMENT.sub(blank, out)
        out = _LINE_SLASH.sub("", out)
    if name.endswith(".py"):
        out = _PY_DOCSTRING.sub(blank, out)
    if name.endswith(_HASH_LANGS) or name in {"gemfile", "dockerfile", "makefile"}:
        out = _LINE_HASH.sub("", out)
    if name.endswith(".sql"):
        out = re.sub(r"--.*$", "", out, flags=re.M)
    return out


def fact_blob(items: Iterable[dict[str, Any]]) -> str:
    """Code with comments removed, docs left out: the only source for checkout facts."""
    return "\n".join(
        strip_comments(str(item.get("excerpt") or ""), str(item.get("path") or ""))
        for item in code_items(items)
    )


def code_blob(items: Iterable[dict[str, Any]]) -> str:
    return "\n".join(str(item.get("excerpt") or "") for item in code_items(items))


# --------------------------------------------------------------------------- locations


def locate(
    items: Iterable[dict[str, Any]],
    pattern: str | re.Pattern[str],
    flags: int = re.I,
    limit: int = 6,
    include_docs: bool = False,
    code_only: bool = True,
) -> list[dict[str, Any]]:
    """Return ``[{"path", "line", "signal"}]`` for each match (first match per line)."""
    regex = pattern if isinstance(pattern, re.Pattern) else re.compile(pattern, flags)
    found: list[dict[str, Any]] = []
    for item in items:
        path = norm_path(str(item.get("path") or ""))
        if is_expectation_path(path):
            continue
        if not include_docs and is_doc_path(path):
            continue
        text = str(item.get("excerpt") or "")
        if code_only:
            text = strip_absence_assertions(strip_comments(text, path))
        else:
            text = strip_absence_assertions(text)
        offset = 0
        for number, raw_line in enumerate(text.splitlines(keepends=True), start=1):
            line = raw_line.rstrip("\r\n")
            match = regex.search(line)
            if not match:
                offset += len(raw_line)
                continue
            if inside_not_present_list(text, offset + match.start()):
                offset += len(raw_line)
                continue
            offset += len(raw_line)
            tail = re.match(r"[\w.$>\-\[\]]*", line[match.end():])
            signal = (match.group(0) + (tail.group(0) if tail else "")).strip().strip("([{").strip()
            found.append({"path": path, "line": number, "signal": signal[:60]})
            if len(found) >= limit:
                return found
    return found


def format_locations(locations: list[dict[str, Any]], limit: int = 6) -> str:
    from anet_vas_smb_mcp.utils.untrusted import sanitize_untrusted

    seen: list[str] = []
    for loc in locations:
        text = f"`{sanitize_untrusted(loc['path'])}:{sanitize_untrusted(loc['line'])}` ({sanitize_untrusted(loc['signal'])})"
        if text not in seen:
            seen.append(text)
        if len(seen) >= limit:
            break
    return ", ".join(seen)


# --------------------------------------------------------------------------- language


def _is_browser_js(path: str, text: str) -> bool:
    lowered = norm_path(path).lower()
    if not lowered.endswith((".js", ".mjs", ".jsx", ".ts", ".tsx")):
        return False
    if _NODE_SERVER.search(text):
        return False
    if _BROWSER_DIR.search("/" + lowered):
        return True
    return bool(re.search(r"\bdocument\.|\bwindow\.|addEventListener\(", text))


def detect_languages(items: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Server language (majority of server code plus manifests) and browser language.

    Never substring-matches `.js` inside `.json` or the word javascript in a script tag.
    """
    server: Counter[str] = Counter()
    browser = ""
    manifests: list[str] = []
    for item in items:
        path = norm_path(str(item.get("path") or ""))
        if is_doc_path(path):
            continue
        name = base_name(path).lower()
        text = str(item.get("excerpt") or "")
        suffix = "." + name.rsplit(".", 1)[-1] if "." in name else ""
        if name in MANIFEST_LANGUAGE:
            server[MANIFEST_LANGUAGE[name]] += 2
            manifests.append(name)
            continue
        if name.endswith(".csproj"):
            server["csharp"] += 2
            manifests.append(name)
            continue
        if name.endswith(".gradle.kts"):
            server["java"] += 2
            continue
        if suffix in SERVER_SUFFIX_LANGUAGE:
            lang = SERVER_SUFFIX_LANGUAGE[suffix]
            if lang in {"javascript", "typescript"} and _is_browser_js(path, text):
                browser = browser or lang
                continue
            server[lang] += 3
            if suffix in {".php", ".phtml"} and re.search(r"<script\b", text, re.I):
                browser = browser or "javascript"
            continue
        if suffix in TEMPLATE_SUFFIX_LANGUAGE:
            server[TEMPLATE_SUFFIX_LANGUAGE[suffix]] += 1
        if name.endswith(BROWSER_SUFFIXES) and re.search(r"<script\b", text, re.I):
            browser = browser or "javascript"
    # package.json alone says Node; TypeScript sources turn it into TypeScript.
    if server.get("typescript") and server.get("javascript"):
        js_files = server["javascript"] - (2 if "package.json" in manifests else 0)
        if js_files <= 0:
            server["typescript"] += server.pop("javascript")
    language = ""
    if server:
        ranked = server.most_common()
        top, count = ranked[0]
        if len(ranked) == 1 or count > ranked[1][1]:
            language = top
        else:
            # Tie: prefer the language with real source files over a manifest.
            source_langs = {
                lang
                for lang, votes in server.items()
                if votes >= 3
            }
            tied = [lang for lang, votes in ranked if votes == count]
            sourced = [lang for lang in tied if lang in source_langs]
            language = sourced[0] if sourced else top
    if browser and browser == language:
        browser = ""
    return {"language": language, "browser_language": browser, "language_votes": dict(server)}


# --------------------------------------------------------------------------- environment

_SANDBOX_SIGNALS = re.compile(
    r"ANetEnvironment::SANDBOX|SDKConstants\.endpoint\.sandbox|Constants\.endpoint\.sandbox"
    r"|endpoint\.sandbox\b|AuthorizeNet\.Environment\.SANDBOX|Environment\.SANDBOX\b"
    r"|constants\.SANDBOX\b|gateway:\s*:sandbox|:gateway\s*=>\s*:sandbox|\bapitest\.authorize\.net"
    r"|\btest\.authorize\.net|\bjstest\.authorize\.net|\bscotest\.authorize\.net",
)
_PRODUCTION_SIGNALS = re.compile(
    r"ANetEnvironment::PRODUCTION|SDKConstants\.endpoint\.production|Constants\.endpoint\.production"
    r"|endpoint\.production\b|AuthorizeNet\.Environment\.PRODUCTION|Environment\.PRODUCTION\b"
    r"|constants\.PRODUCTION\b|gateway:\s*:production|:gateway\s*=>\s*:production"
    r"|(?<![.\w])api\.authorize\.net|\bsecure\.authorize\.net|(?<![.\w])js\.authorize\.net"
    r"|(?<![.\w])accept\.authorize\.net|\bsimplecheckout\.authorize\.net",
)


def detect_environment(fact_text: str) -> dict[str, str]:
    """Environment the code shows, from SDK constants or Authorize.Net hosts."""
    sandbox = bool(_SANDBOX_SIGNALS.search(fact_text))
    production = bool(_PRODUCTION_SIGNALS.search(fact_text))
    if sandbox and production:
        return {"environment": "sandbox", "environment_source": "SDK constants or hosts show both; the code switches by config"}
    if sandbox:
        return {"environment": "sandbox", "environment_source": "SDK constant or Authorize.Net test host"}
    if production:
        return {"environment": "production", "environment_source": "SDK constant or Authorize.Net production host"}
    return {"environment": "", "environment_source": ""}


# --------------------------------------------------------------------------- secret stores

ENV_VAR_LABEL = "process environment variables"
SECRET_STORE_SIGNALS: tuple[tuple[str, str], ...] = (
    ("Cloudflare Worker env bindings", r"async\s+fetch\s*\(\s*request\s*,\s*env\b|(?<![.\w$])env\.(?:ANET_|VAS_|DEMO_)"),
    (".dev.vars", r"(?i)(?<![.\w])\.dev\.vars(?!\.example)\b"),
    ("Worker secrets", r"(?i)worker secrets"),
    (".env", r"(?i)(?:load_dotenv|python-dotenv|dotenv\.config|require\(\s*['\"]dotenv['\"]\s*\)|(?<![.\w])\.env\b(?!\.example))"),
    (
        ENV_VAR_LABEL,
        r"process\.env\b|os\.environ\b|os\.getenv\b|System\.getenv\b|Environment\.GetEnvironmentVariable"
        r"|\bgetenv\s*\(|\$_ENV\s*\[|\$_SERVER\s*\[\s*['\"]ANET|\bENV\s*\[|\bENV\.fetch\b",
    ),
    ("appsettings.json / IConfiguration", r"\bIConfiguration\b|appsettings(?:\.\w+)?\.json|ConfigurationManager\.AppSettings"),
    ("Kubernetes secrets", r"secretKeyRef|valueFrom:\s*secret"),
    ("AWS Secrets Manager", r"(?i)secretsmanager|secrets manager"),
    ("Azure Key Vault", r"(?i)key vault|DefaultAzureCredential"),
    ("KMS-encrypted database column", r"(?i)\bkms_(?:encrypt|decrypt)\b"),
)


def detect_secret_stores(fact_text: str, paths: Iterable[str] = ()) -> list[str]:
    """Secret stores the code shows. Cloudflare bindings only when Worker code or wrangler config exists."""
    found: list[str] = []
    names = [base_name(p).lower() for p in paths]
    worker_present = any(n.startswith("wrangler.") for n in names) or bool(
        re.search(r"async\s+fetch\s*\(\s*request\s*,\s*env\b", fact_text)
    )
    if any(n == "appsettings.json" or n.startswith("appsettings.") for n in names):
        found.append("appsettings.json / IConfiguration")
    for label, pattern in SECRET_STORE_SIGNALS:
        if label == "Cloudflare Worker env bindings" and not worker_present:
            continue
        if re.search(pattern, fact_text) and label not in found:
            found.append(label)
    return found
