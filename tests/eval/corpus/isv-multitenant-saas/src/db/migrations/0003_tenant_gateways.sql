CREATE TABLE tenant_gateway_credentials (
  tenant_id UUID PRIMARY KEY REFERENCES tenants(id),
  anet_api_login_id TEXT NOT NULL,
  anet_transaction_key_encrypted BYTEA NOT NULL,
  anet_signature_key_encrypted BYTEA,
  environment TEXT NOT NULL DEFAULT 'sandbox'
);
