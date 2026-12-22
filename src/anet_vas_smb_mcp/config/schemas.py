"""Pydantic models for the four bundled JSON catalogs."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class CatalogModel(BaseModel):
    model_config = ConfigDict(extra="allow")


class ApiCatalog(CatalogModel):
    product: str
    product_scope: str
    docs: dict[str, Any]
    source_stamp: dict[str, Any]
    refund_path: dict[str, Any]
    hosts: dict[str, Any]
    product_mappings: list[dict[str, Any]]
    apis: list[dict[str, Any]]
    templates: dict[str, Any]
    companion_mappings: list[dict[str, Any]] = Field(default_factory=list)


class CatalogEndpoint(CatalogModel):
    id: str
    title: str
    method: str
    path: str
    aliases: list[str] = Field(default_factory=list)


class CatalogEndpointsFile(CatalogModel):
    official_hubs: dict[str, Any]
    confirmed_on: str
    endpoints: list[CatalogEndpoint]


class GuidanceCatalog(CatalogModel):
    scope: str
    hosts: dict[str, Any]
    workflow: list[str]
    field_maps: list[dict[str, Any]]
    flows: list[dict[str, Any]]
    samples: list[dict[str, Any]]
    troubleshooting: list[dict[str, Any]]
    mle: dict[str, Any]


class MoveCatalog(CatalogModel):
    version: str
    wording: str
    vas_smb_package: dict[str, Any]
    platforms: dict[str, Any]
    enhancements: dict[str, Any]
    audiences: dict[str, Any]


CATALOG_MODELS: dict[str, type[CatalogModel]] = {
    "api_catalog.json": ApiCatalog,
    "catalog_endpoints.json": CatalogEndpointsFile,
    "guidance_catalog.json": GuidanceCatalog,
    "move_catalog.json": MoveCatalog,
}


RETIRED_PATHS = (
    "/pts/v2/captures/{id}/refunds",
    "/pts/v2/captures/{captureId}/refunds",
    "/pts/v2/captures/{id}/voids",
    "/tms/v1/paymentinstruments",
)
