"""Pydantic models for the four bundled JSON catalogs."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class CatalogModel(BaseModel):
    model_config = ConfigDict(extra="allow")


RETIRED_PATHS = (
    "/pts/v2/captures/{id}/refunds",
    "/pts/v2/captures/{captureId}/refunds",
    "/pts/v2/captures/{id}/voids",
    "/tms/v1/paymentinstruments",
)


def _retired_path(path: str) -> bool:
    text = (path or "").strip()
    return any(text == item or text.endswith(item) for item in RETIRED_PATHS)


class ProductMapping(CatalogModel):
    id: str
    anet: list[str]
    vas: list[str]
    style: str = ""
    destination_id: str = ""


class ApiSurface(CatalogModel):
    id: str
    name: str
    base_path: str = ""
    key_endpoints: list[str] = Field(default_factory=list)


class CompanionMapping(CatalogModel):
    anet: str
    vas: str
    notes: str = ""


class ApiCatalog(CatalogModel):
    product: str
    product_scope: str
    docs: dict[str, Any]
    source_stamp: dict[str, Any]
    refund_path: dict[str, Any]
    hosts: dict[str, Any]
    product_mappings: list[ProductMapping]
    apis: list[ApiSurface]
    templates: dict[str, Any]
    companion_mappings: list[CompanionMapping] = Field(default_factory=list)

    @model_validator(mode="after")
    def reject_retired_api_paths(self) -> ApiCatalog:
        for api in self.apis:
            for endpoint in api.key_endpoints:
                if _retired_path(endpoint.split()[-1] if endpoint else ""):
                    raise ValueError(f"retired path in api catalog: {endpoint}")
        refund = str((self.refund_path or {}).get("path") or "")
        if _retired_path(refund):
            raise ValueError(f"retired refund path: {refund}")
        return self


class EndpointField(CatalogModel):
    name: str
    requirement: str = ""
    merchant: bool = False
    confirmed: bool = False


class CatalogEndpoint(CatalogModel):
    id: str
    title: str
    method: str
    path: str
    aliases: list[str] = Field(default_factory=list)
    required: list[EndpointField] = Field(default_factory=list)
    optional: list[EndpointField] = Field(default_factory=list)

    @field_validator("path")
    @classmethod
    def path_not_retired(cls, value: str) -> str:
        if _retired_path(value):
            raise ValueError(f"retired catalog path: {value}")
        return value


class CatalogEndpointsFile(CatalogModel):
    official_hubs: dict[str, Any]
    confirmed_on: str
    endpoints: list[CatalogEndpoint]


class FieldMapRow(CatalogModel):
    anet: str
    vas: str
    notes: str = ""


class FieldMap(CatalogModel):
    id: str
    aliases: list[str] = Field(default_factory=list)
    rows: list[FieldMapRow] = Field(default_factory=list)
    destination_id: str = ""


class Flow(CatalogModel):
    id: str
    title: str
    aliases: list[str] = Field(default_factory=list)
    steps: list[str] = Field(default_factory=list)
    destination_id: str = ""


class Sample(CatalogModel):
    id: str
    title: str
    method: str = ""
    path: str = ""
    aliases: list[str] = Field(default_factory=list)

    @field_validator("path")
    @classmethod
    def path_not_retired(cls, value: str) -> str:
        if _retired_path(value):
            raise ValueError(f"retired sample path: {value}")
        return value


class TroubleshootingTopic(CatalogModel):
    id: str
    title: str
    aliases: list[str] = Field(default_factory=list)
    symptoms: list[str] = Field(default_factory=list)
    checks: list[str] = Field(default_factory=list)


class GuidanceCatalog(CatalogModel):
    scope: str
    hosts: dict[str, Any]
    workflow: list[str]
    field_maps: list[FieldMap]
    flows: list[Flow]
    samples: list[Sample]
    troubleshooting: list[TroubleshootingTopic]
    mle: dict[str, Any]


class PlatformRow(CatalogModel):
    id: str
    name: str
    replacement: str = ""
    status: str = ""


class PlatformsBlock(CatalogModel):
    rule: str = ""
    rows: list[PlatformRow] = Field(default_factory=list)


class EnhancementRow(CatalogModel):
    id: str
    title: str = ""
    capability: str = ""
    effort: str = ""


class EnhancementsBlock(CatalogModel):
    rule: str = ""
    rows: list[EnhancementRow] = Field(default_factory=list)


class MoveCatalog(CatalogModel):
    version: str
    wording: str
    vas_smb_package: dict[str, Any]
    platforms: PlatformsBlock
    enhancements: EnhancementsBlock
    audiences: dict[str, Any]


CATALOG_MODELS: dict[str, type[CatalogModel]] = {
    "api_catalog.json": ApiCatalog,
    "catalog_endpoints.json": CatalogEndpointsFile,
    "guidance_catalog.json": GuidanceCatalog,
    "move_catalog.json": MoveCatalog,
}
