"""Paid open-source opportunities: curated catalog + live project feeds + ranking."""
from .catalog import curated_catalog
from .enrich import (
    build_proposal_draft,
    make_dedupe_key,
    merge_duplicate_opportunities,
    to_usd,
    usd_to_inr,
)
from .feeds import (
    fetch_opire_bounties,
    load_algora_legacy_imports,
    load_live_cache,
    load_source_cache,
    save_live_cache,
    save_source_cache,
)
from .rank import (
    build_oss_results,
    compact_inventory_item,
    compact_oss_item,
    load_oss_results,
    rank_oss,
    write_oss_results,
)
from .state import (
    list_tracked,
    load_state,
    mark_picks_notified,
    save_state,
    select_digest_picks,
    set_user_status,
    state_counts,
)

__all__ = [
    "curated_catalog",
    "fetch_opire_bounties",
    "load_algora_legacy_imports",
    "load_live_cache",
    "load_source_cache",
    "save_live_cache",
    "save_source_cache",
    "build_oss_results",
    "compact_inventory_item",
    "compact_oss_item",
    "load_oss_results",
    "rank_oss",
    "write_oss_results",
    "build_proposal_draft",
    "make_dedupe_key",
    "merge_duplicate_opportunities",
    "to_usd",
    "usd_to_inr",
    "list_tracked",
    "load_state",
    "mark_picks_notified",
    "save_state",
    "select_digest_picks",
    "set_user_status",
    "state_counts",
]
