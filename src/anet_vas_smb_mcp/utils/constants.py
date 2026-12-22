"""Path and app constants."""


class PathConstants:
    APP_HOME_DIR_NAME = ".anet_vas_smb_mcp"
    LOGS_DIR_NAME = "logs"
    CACHE_DIR_NAME = "cache"
    LOG_FILE_NAME = "mcp_server.log"


class AuthMode:
    HTTP_SIGNATURE = "http_signature"
    JWT = "jwt"
    P12 = "p12"
    SHARED_SECRET = "shared_secret"
    REST_SDK = "rest_sdk"


class ApiHosts:
    """Canonical ANET XML and VAS SMB API hosts. Keep the two systems separate."""

    ANET_PRODUCTION = "https://api.authorize.net/xml/v1/request.api"
    ANET_SANDBOX = "https://apitest.authorize.net/xml/v1/request.api"
    VAS_CAS = "https://apitest.visaacceptance.com"
    VAS_PRODUCTION = "https://api.visaacceptance.com"
    VAS_CAS_HOSTNAME = "apitest.visaacceptance.com"
    VAS_PRODUCTION_HOSTNAME = "api.visaacceptance.com"
    ANET_PRODUCTION_HOSTNAME = "api.authorize.net"
    ANET_SANDBOX_HOSTNAME = "apitest.authorize.net"


class PortalUrls:
    """VAS SMB merchant portals. Distinct from the API hosts."""

    SANDBOX = "https://cte.acceptance.visa.com/"
    PRODUCTION = "https://acceptance.visa.com/"


DATA_TRANSFER = "official PCI-compliant data transfer"


class EnvNames:
    MERCHANT_ID = "VAS_SMB_MERCHANT_ID"
    API_KEY_ID = "VAS_SMB_API_KEY_ID"
    SECRET_KEY = "VAS_SMB_SECRET_KEY"
    RUN_ENVIRONMENT = "VAS_SMB_RUN_ENVIRONMENT"
    AUTH_MODE = "VAS_SMB_AUTH_MODE"
    P12_PATH = "VAS_SMB_P12_PATH"
    P12_PASSWORD = "VAS_SMB_P12_PASSWORD"
    SOLUTION_ID = "VAS_SMB_SOLUTION_ID"
    ENABLE_LOGGING = "ANET_VAS_SMB_MCP_ENABLE_LOGGING"
    GITHUB_TOKEN = "ANET_VAS_SMB_GITHUB_TOKEN"
    HTTP_ALLOW_GITHUB_TOKEN = "ANET_VAS_SMB_HTTP_ALLOW_GITHUB_TOKEN"
    DEV_SKILL = "ANET_VAS_SMB_DEV_SKILL"
