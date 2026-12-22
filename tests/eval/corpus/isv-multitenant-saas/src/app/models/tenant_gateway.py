from app.db import Base
from sqlalchemy import Column, LargeBinary, String


class TenantGatewayCredentials(Base):
    __tablename__ = "tenant_gateway_credentials"
    tenant_id = Column(String, primary_key=True)
    anet_api_login_id = Column(String, nullable=False)
    anet_transaction_key_encrypted = Column(LargeBinary, nullable=False)
    environment = Column(String, default="sandbox")
