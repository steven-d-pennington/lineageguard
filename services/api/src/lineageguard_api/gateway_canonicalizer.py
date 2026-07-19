"""Deterministic normalization for evidence returned at a gateway boundary."""

from collections.abc import Iterable

from lineageguard_api.domain import AssetCandidate, AssetRef
from lineageguard_api.errors import IntegrationUnavailableError


def canonicalize_affected_assets(assets: Iterable[AssetRef]) -> list[AssetRef]:
    """Coalesce repeated lineage assets into one stable, internally consistent record."""
    by_urn: dict[str, AssetRef] = {}
    for asset in assets:
        existing = by_urn.get(asset.urn)
        if existing is None:
            by_urn[asset.urn] = asset
            continue
        by_urn[asset.urn] = _merge_asset(existing, asset)
    return sorted(by_urn.values(), key=lambda asset: asset.urn)


def sort_asset_candidates(candidates: Iterable[AssetCandidate]) -> list[AssetCandidate]:
    """Give callers a stable choice list even when the backing API reorders results."""
    return sorted(
        candidates,
        key=lambda candidate: (
            candidate.qualified_name.casefold(),
            candidate.qualified_name,
            candidate.urn,
        ),
    )


def _merge_asset(existing: AssetRef, incoming: AssetRef) -> AssetRef:
    _require_same_identity(existing, incoming)
    matched_field = _coalesce_matched_field(existing, incoming)
    return existing.model_copy(
        update={
            "name": _canonical_text(existing.name, incoming.name),
            "hop": min(existing.hop, incoming.hop),
            "owner_names": _sorted_unique([*existing.owner_names, *incoming.owner_names]),
            "quality_checks": _sorted_unique([*existing.quality_checks, *incoming.quality_checks]),
            "critical": existing.critical or incoming.critical,
            "matched_field": matched_field,
        }
    )


def _require_same_identity(existing: AssetRef, incoming: AssetRef) -> None:
    if existing.name.casefold() != incoming.name.casefold():
        raise IntegrationUnavailableError(
            f"Conflicting identity for affected asset {existing.urn}: name differs."
        )
    if existing.entity_type != incoming.entity_type:
        raise IntegrationUnavailableError(
            f"Conflicting identity for affected asset {existing.urn}: entity type differs."
        )


def _coalesce_matched_field(existing: AssetRef, incoming: AssetRef) -> str | None:
    if existing.matched_field is None:
        return incoming.matched_field
    if incoming.matched_field is None:
        return existing.matched_field
    if existing.matched_field.casefold() != incoming.matched_field.casefold():
        raise IntegrationUnavailableError(
            f"Conflicting field lineage for affected asset {existing.urn}: matched field differs."
        )
    return _canonical_text(existing.matched_field, incoming.matched_field)


def _canonical_text(left: str, right: str) -> str:
    return min(left, right, key=lambda value: (value.casefold(), value))


def _sorted_unique(values: Iterable[str]) -> list[str]:
    return sorted(set(values), key=lambda value: (value.casefold(), value))
