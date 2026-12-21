from __future__ import annotations

from dataclasses import dataclass

DEFAULT_DISCOUNT_LIMIT_PCT = 5
DISCOUNT_LIMITS_BY_TIER: dict[str, int] = {
    "gold": 10,
    "standard": 5,
}
CUSTOMER_TIERS = frozenset(DISCOUNT_LIMITS_BY_TIER)


@dataclass(frozen=True, slots=True)
class Customer:
    id: int
    name: str
    branch: str
    tier: str
    
    def max_discount_pct(self) -> int:
        return DISCOUNT_LIMITS_BY_TIER.get(self.tier, DEFAULT_DISCOUNT_LIMIT_PCT)


@dataclass(frozen=True, slots=True)
class Service:
    id: int
    name: str
    unit: str
    price_rial: int
    active: bool


def calculate_net_amount_rial(
    quantity: int,
    unit_rial: int,
    discount_pct: int,
) -> int:
    """Calculate a line net amount using the same truncation as reporting SQL."""
    return quantity * unit_rial * (100 - discount_pct) // 100
