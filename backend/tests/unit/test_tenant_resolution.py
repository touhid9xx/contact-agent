"""TenantId.resolve: UUID passthrough + organization-name derivation (§8.31)."""

from uuid import UUID

from backend.domain.value_objects import TenantId

SEEDED_NOXBD = UUID("aec48d9e-81b2-5948-9322-8b64f06d5f47")


def test_resolve_accepts_uuid_string() -> None:
    assert TenantId.resolve(str(SEEDED_NOXBD)) == TenantId(SEEDED_NOXBD)


def test_resolve_org_name_matches_seeded_dev_tenant() -> None:
    assert TenantId.resolve("noxbd") == TenantId(SEEDED_NOXBD)


def test_resolve_strips_surrounding_whitespace() -> None:
    assert TenantId.resolve("  noxbd  ") == TenantId(SEEDED_NOXBD)
