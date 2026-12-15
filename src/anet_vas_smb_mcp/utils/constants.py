"""Path and app constants."""


class PathConstants:
    APP_HOME_DIR_NAME = ".anet_vas_smb_mcp"
    LOGS_DIR_NAME = "logs"
    CACHE_DIR_NAME = "cache"
    LOG_FILE_NAME = "mcp_server.log"


class AuthMode:
    HTTP_SIGNATURE = "http_signature"
    JWT = "jwt"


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
