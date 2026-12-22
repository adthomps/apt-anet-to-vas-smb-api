"""Tenant onboarding: tenant admin pastes their Authorize.Net API Login ID and Transaction Key."""
from app.crypto import kms_encrypt
from app.models.tenant_gateway import TenantGatewayCredentials


def save_anet_credentials(session, tenant_id, api_login_id, transaction_key, environment):
    row = TenantGatewayCredentials(
        tenant_id=tenant_id,
        anet_api_login_id=api_login_id,
        anet_transaction_key_encrypted=kms_encrypt(transaction_key),
        environment=environment,
    )
    session.merge(row)
    session.commit()
