"""Compatibility re-exports for locked destinations.

The destination lock lives in ``domain.destination``. ``files_lock`` lives in
``domain.inventory_context``.
"""

from anet_vas_smb_mcp.domain.destination import (  # noqa: F401
    FLEX_FALLBACK_TEXT,
    FLEX_ID,
    FLEX_LABEL,
    HOSTED_UC_PRODUCTS,
    REPORTING_ID,
    REPORTING_LOCK_TEXT,
    TMS_ID,
    TMS_LOCK_TEXT,
    UC_CANNOT_ANSWER_ID,
    UC_ID,
    UC_LABEL,
    UC_LOCK_TEXT,
    conflict_reply,
    destination_conflict,
    destination_id,
    destination_id_from_text,
    destination_lines,
    destination_surfaces,
    is_hosted_uc_product,
    locked_destination,
    re_search_arb,
    re_search_cim,
    rewrite_flex_text,
    soap_destination,
    uc_cannot_reason,
)
from anet_vas_smb_mcp.domain.inventory_context import files_lock  # noqa: F401
