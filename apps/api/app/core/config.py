import os
from pathlib import Path

from pydantic import BaseModel


def _load_dotenv() -> None:
    env_file = os.getenv("ENV_FILE", ".env")
    path = Path(env_file)
    if not path.is_absolute():
        project_root = Path(__file__).resolve().parents[4]
        path = project_root / path
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("'").strip('"')
        if key and key not in os.environ:
            os.environ[key] = value


_load_dotenv()


class Settings(BaseModel):
    app_name: str = os.getenv("APP_NAME", "Operator_Hub API")
    app_env: str = os.getenv("APP_ENV", "dev")
    storage_backend: str = os.getenv("STORAGE_BACKEND", "auto")
    auth_enabled: bool = os.getenv("AUTH_ENABLED", "false").lower() in {"1", "true", "yes", "on"}
    auth_header: str = os.getenv("AUTH_HEADER", "X-API-Key")
    auth_api_keys: str = os.getenv("AUTH_API_KEYS", "")
    auth_allowlist_paths: str = os.getenv(
        "AUTH_ALLOWLIST_PATHS",
        "/healthz,/metrics,/docs,/openapi.json,/redoc,/console,/static/*",
    )
    auth_tenant_header: str = os.getenv("AUTH_TENANT_HEADER", "X-Tenant-Id")
    auth_tenant_keys: str = os.getenv("AUTH_TENANT_KEYS", "")
    auth_jwt_enabled: bool = os.getenv("AUTH_JWT_ENABLED", "false").lower() in {"1", "true", "yes", "on"}
    auth_jwt_secret: str = os.getenv("AUTH_JWT_SECRET", "")
    auth_jwt_alg: str = os.getenv("AUTH_JWT_ALG", "HS256")
    auth_jwt_issuer: str = os.getenv("AUTH_JWT_ISSUER", "")
    auth_jwt_audience: str = os.getenv("AUTH_JWT_AUDIENCE", "")
    auth_jwt_tenant_claim: str = os.getenv("AUTH_JWT_TENANT_CLAIM", "tenant_id")
    auth_jwt_subject_claim: str = os.getenv("AUTH_JWT_SUBJECT_CLAIM", "sub")
    metrics_enabled: bool = os.getenv("METRICS_ENABLED", "true").lower() in {"1", "true", "yes", "on"}
    metrics_path: str = os.getenv("METRICS_PATH", "/metrics")
    slow_request_ms: float = float(os.getenv("SLOW_REQUEST_MS", "800"))
    audit_log_enabled: bool = os.getenv("AUDIT_LOG_ENABLED", "true").lower() in {"1", "true", "yes", "on"}
    audit_log_path: str = os.getenv("AUDIT_LOG_PATH", "audit.log")
    audit_log_webhook_url: str = os.getenv("AUDIT_LOG_WEBHOOK_URL", "")
    audit_log_webhook_timeout: float = float(os.getenv("AUDIT_LOG_WEBHOOK_TIMEOUT", "2"))
    api_max_retries: int = int(os.getenv("API_MAX_RETRIES", "2"))
    api_retry_backoff: float = float(os.getenv("API_RETRY_BACKOFF", "0.5"))
    api_retry_backoff_max: float = float(os.getenv("API_RETRY_BACKOFF_MAX", "2"))
    api_retry_statuses: str = os.getenv("API_RETRY_STATUSES", "429,500,502,503,504")
    execution_max_concurrency: int = int(os.getenv("EXECUTION_MAX_CONCURRENCY", "1"))
    execution_max_retries: int = int(os.getenv("EXECUTION_MAX_RETRIES", "0"))
    execution_retry_backoff: float = float(os.getenv("EXECUTION_RETRY_BACKOFF", "0.5"))
    execution_retry_backoff_max: float = float(os.getenv("EXECUTION_RETRY_BACKOFF_MAX", "2"))
    execution_fail_fast: bool = os.getenv("EXECUTION_FAIL_FAST", "true").lower() in {"1", "true", "yes", "on"}
    execution_gateway_enabled: bool = os.getenv("EXECUTION_GATEWAY_ENABLED", "false").lower() in {"1", "true", "yes", "on"}
    execution_queue_backend: str = os.getenv("EXECUTION_QUEUE_BACKEND", "auto")
    execution_queue_max_attempts: int = int(os.getenv("EXECUTION_QUEUE_MAX_ATTEMPTS", "3"))
    execution_queue_lease_seconds: int = int(os.getenv("EXECUTION_QUEUE_LEASE_SECONDS", "30"))
    execution_queue_poll_interval: float = float(os.getenv("EXECUTION_QUEUE_POLL_INTERVAL", "1"))
    execution_worker_enabled: bool = os.getenv("EXECUTION_WORKER_ENABLED", "false").lower() in {"1", "true", "yes", "on"}
    execution_worker_id: str = os.getenv("EXECUTION_WORKER_ID", "")
    execution_worker_concurrency: int = int(os.getenv("EXECUTION_WORKER_CONCURRENCY", "4"))
    execution_compensation_enabled: bool = os.getenv("EXECUTION_COMPENSATION_ENABLED", "true").lower() in {"1", "true", "yes", "on"}
    execution_compensation_cancel_pending: bool = os.getenv("EXECUTION_COMPENSATION_CANCEL_PENDING", "true").lower() in {
        "1",
        "true",
        "yes",
        "on",
    }
    ecommerce_provider: str = os.getenv("ECOMMERCE_PROVIDER", "auto")
    ecommerce_api_base_url: str = os.getenv("ECOMMERCE_API_BASE_URL", "")
    ecommerce_api_token: str | None = os.getenv("ECOMMERCE_API_TOKEN")
    ecommerce_api_timeout: float = float(os.getenv("ECOMMERCE_API_TIMEOUT", "5"))
    ecommerce_api_verify_ssl: bool = os.getenv("ECOMMERCE_API_VERIFY_SSL", "true").lower() in {"1", "true", "yes", "on"}
    ecommerce_shop_snapshot_path: str = os.getenv("ECOMMERCE_SHOP_SNAPSHOT_PATH", "/shop/snapshot")
    ecommerce_product_metrics_path: str = os.getenv("ECOMMERCE_PRODUCT_METRICS_PATH", "/products/metrics")
    ecommerce_reviews_path: str = os.getenv("ECOMMERCE_REVIEWS_PATH", "/reviews")
    ecommerce_health_path: str = os.getenv("ECOMMERCE_HEALTH_PATH", "/healthz")
    ecommerce_signing_scheme: str = os.getenv("ECOMMERCE_SIGNING_SCHEME", "none")
    ecommerce_signing_key: str | None = os.getenv("ECOMMERCE_SIGNING_KEY")
    ecommerce_signing_secret: str | None = os.getenv("ECOMMERCE_SIGNING_SECRET")
    ecommerce_fakestore_base_url: str = os.getenv("ECOMMERCE_FAKESTORE_BASE_URL", "")
    ecommerce_fakestore_products_path: str = os.getenv("ECOMMERCE_FAKESTORE_PRODUCTS_PATH", "/products")
    ecommerce_fakestore_carts_path: str = os.getenv("ECOMMERCE_FAKESTORE_CARTS_PATH", "/carts")
    ecommerce_fakestore_users_path: str = os.getenv("ECOMMERCE_FAKESTORE_USERS_PATH", "/users")
    ecommerce_fakestore_auth_path: str = os.getenv("ECOMMERCE_FAKESTORE_AUTH_PATH", "/auth/login")
    ecommerce_fakestore_username: str = os.getenv("ECOMMERCE_FAKESTORE_USERNAME", "")
    ecommerce_fakestore_password: str = os.getenv("ECOMMERCE_FAKESTORE_PASSWORD", "")
    ads_provider: str = os.getenv("ADS_PROVIDER", "auto")
    ads_api_base_url: str = os.getenv("ADS_API_BASE_URL", "")
    ads_api_token: str | None = os.getenv("ADS_API_TOKEN")
    ads_api_timeout: float = float(os.getenv("ADS_API_TIMEOUT", "5"))
    ads_api_verify_ssl: bool = os.getenv("ADS_API_VERIFY_SSL", "true").lower() in {"1", "true", "yes", "on"}
    ads_snapshot_path: str = os.getenv("ADS_SNAPSHOT_PATH", "/ads/snapshot")
    ads_campaigns_path: str = os.getenv("ADS_CAMPAIGNS_PATH", "/ads/campaigns")
    ads_health_path: str = os.getenv("ADS_HEALTH_PATH", "/healthz")
    ads_signing_scheme: str = os.getenv("ADS_SIGNING_SCHEME", "none")
    ads_signing_key: str | None = os.getenv("ADS_SIGNING_KEY")
    ads_signing_secret: str | None = os.getenv("ADS_SIGNING_SECRET")
    customer_service_provider: str = os.getenv("CUSTOMER_SERVICE_PROVIDER", "auto")
    customer_service_api_base_url: str = os.getenv("CUSTOMER_SERVICE_API_BASE_URL", "")
    customer_service_api_token: str | None = os.getenv("CUSTOMER_SERVICE_API_TOKEN")
    customer_service_api_timeout: float = float(os.getenv("CUSTOMER_SERVICE_API_TIMEOUT", "5"))
    customer_service_api_verify_ssl: bool = os.getenv("CUSTOMER_SERVICE_API_VERIFY_SSL", "true").lower() in {"1", "true", "yes", "on"}
    customer_service_sessions_path: str = os.getenv("CUSTOMER_SERVICE_SESSIONS_PATH", "/customer/sessions")
    customer_service_after_sales_path: str = os.getenv("CUSTOMER_SERVICE_AFTER_SALES_PATH", "/customer/after_sales")
    customer_service_health_path: str = os.getenv("CUSTOMER_SERVICE_HEALTH_PATH", "/healthz")
    customer_service_signing_scheme: str = os.getenv("CUSTOMER_SERVICE_SIGNING_SCHEME", "none")
    customer_service_signing_key: str | None = os.getenv("CUSTOMER_SERVICE_SIGNING_KEY")
    customer_service_signing_secret: str | None = os.getenv("CUSTOMER_SERVICE_SIGNING_SECRET")
    knowledge_provider: str = os.getenv("KNOWLEDGE_PROVIDER", "auto")
    knowledge_api_base_url: str = os.getenv("KNOWLEDGE_API_BASE_URL", "")
    knowledge_api_token: str | None = os.getenv("KNOWLEDGE_API_TOKEN")
    knowledge_api_timeout: float = float(os.getenv("KNOWLEDGE_API_TIMEOUT", "5"))
    knowledge_api_verify_ssl: bool = os.getenv("KNOWLEDGE_API_VERIFY_SSL", "true").lower() in {"1", "true", "yes", "on"}
    knowledge_search_path: str = os.getenv("KNOWLEDGE_SEARCH_PATH", "/knowledge/search")
    knowledge_health_path: str = os.getenv("KNOWLEDGE_HEALTH_PATH", "/healthz")
    knowledge_signing_scheme: str = os.getenv("KNOWLEDGE_SIGNING_SCHEME", "none")
    knowledge_signing_key: str | None = os.getenv("KNOWLEDGE_SIGNING_KEY")
    knowledge_signing_secret: str | None = os.getenv("KNOWLEDGE_SIGNING_SECRET")
    knowledge_local_path: str = os.getenv("KNOWLEDGE_LOCAL_PATH", "knowledge_base")
    knowledge_local_glob: str = os.getenv("KNOWLEDGE_LOCAL_GLOB", "**/*.md")
    knowledge_local_max_chars: int = int(os.getenv("KNOWLEDGE_LOCAL_MAX_CHARS", "20000"))
    notify_provider: str = os.getenv("NOTIFY_PROVIDER", "auto")
    notify_api_base_url: str = os.getenv("NOTIFY_API_BASE_URL", "")
    notify_api_token: str | None = os.getenv("NOTIFY_API_TOKEN")
    notify_api_timeout: float = float(os.getenv("NOTIFY_API_TIMEOUT", "5"))
    notify_api_verify_ssl: bool = os.getenv("NOTIFY_API_VERIFY_SSL", "true").lower() in {"1", "true", "yes", "on"}
    notify_send_path: str = os.getenv("NOTIFY_SEND_PATH", "/notify/send")
    notify_health_path: str = os.getenv("NOTIFY_HEALTH_PATH", "/healthz")
    notify_signing_scheme: str = os.getenv("NOTIFY_SIGNING_SCHEME", "none")
    notify_signing_key: str | None = os.getenv("NOTIFY_SIGNING_KEY")
    notify_signing_secret: str | None = os.getenv("NOTIFY_SIGNING_SECRET")
    notify_email_path: str = os.getenv("NOTIFY_EMAIL_PATH", "")
    notify_feishu_path: str = os.getenv("NOTIFY_FEISHU_PATH", "")
    notify_wecom_path: str = os.getenv("NOTIFY_WECOM_PATH", "")
    notify_webhook_path: str = os.getenv("NOTIFY_WEBHOOK_PATH", "")
    notify_feishu_webhook_url: str = os.getenv("NOTIFY_FEISHU_WEBHOOK_URL", "")
    notify_feishu_webhook_secret: str = os.getenv("NOTIFY_FEISHU_WEBHOOK_SECRET", "")
    notify_default_channel: str = os.getenv("NOTIFY_DEFAULT_CHANNEL", "console")
    notify_fallback_channel: str = os.getenv("NOTIFY_FALLBACK_CHANNEL", "")
    notify_default_receivers: str = os.getenv("NOTIFY_DEFAULT_RECEIVERS", "")
    mysql_host: str = os.getenv("MYSQL_HOST", "127.0.0.1")
    mysql_port: int = int(os.getenv("MYSQL_PORT", "3306"))
    mysql_user: str = os.getenv("MYSQL_USER", "root")
    mysql_password: str = os.getenv("MYSQL_PASSWORD", "root")
    mysql_database: str = os.getenv("MYSQL_DATABASE", "operator_hub")
    mysql_connect_timeout: int = int(os.getenv("MYSQL_CONNECT_TIMEOUT", "2"))
    mysql_init_schema: bool = os.getenv("MYSQL_INIT_SCHEMA", "true").lower() in {"1", "true", "yes", "on"}
    mysql_init_sql_path: str = os.getenv(
        "MYSQL_INIT_SQL_PATH",
        os.path.join("infra", "mysql", "init", "001_operator_hub.sql"),
    )


settings = Settings()
