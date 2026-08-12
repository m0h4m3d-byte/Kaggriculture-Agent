"""
demand.py - Town shop demand analysis and adaptive portfolio targeting.

Shops are drawn WITH replacement every 3 days (up to 8 instances total). Each
instance consumes 1 unit of every product it demands every 4 turns (6/day),
doubled to 2 units (12/day) for single-product shops (YARN_STORE, PET_CAFE).
The town center drains 2/day of every non-fertilizer product.

Verified against the installed engine (1.32.6, matches the live ladder):
  BAKERY         -> EGG, WHEAT
  PIZZA_SHOP     -> MILK, TOMATO, WHEAT
  BRUNCH_SPOT    -> EGG, WHEAT, STRAWBERRY
  YARN_STORE     -> WOOL (x2)
  ICE_CREAM_SHOP -> STRAWBERRY, MILK, WHEAT
  PET_CAFE       -> CARROT (x2)
  SMOOTHIE_SHOP  -> STRAWBERRY, MILK
  FARMERS_MARKET -> WHEAT, CARROT, TOMATO, STRAWBERRY

The adaptation layer maps the CURRENT unlocked shop instances to portfolio
targets (crop caps and animal caps). The targets mirror the measured
champion-farm compositions from ladder replays:
  - strawberry: ~34 plants at 5 demand instances (sold 286 units @ $202,
    ~$57.6k revenue - the single biggest lever in the ladder)
  - sheep:      ~7-9 when YARN instances are high (wool holds ~$217+);
    ZERO when no yarn shop (wool crashes to the $1 floor without demand)
  - cows:       ~9-10 always (milk floors out, but fertilizer pays ~$11k+)
  - melon:      14 always (no shop demand; town center drains 2/day and the
    sq-shaped glut curve keeps ~14 melons profitable at ~$208)
"""

from typing import Dict

from constants import (
    WHEAT, CARROT, TOMATO, STRAWBERRY, MELON,
    EGG, MILK, WOOL, COW, SHEEP, GOOSE,
)

# Single source of truth for shop demand (mirrors the engine SHOPS table).
SHOP_PRODUCTS: Dict[str, Dict[str, int]] = {
    "BAKERY":         {EGG: 1, WHEAT: 1},
    "PIZZA_SHOP":     {MILK: 1, TOMATO: 1, WHEAT: 1},
    "BRUNCH_SPOT":    {EGG: 1, WHEAT: 1, STRAWBERRY: 1},
    "YARN_STORE":     {WOOL: 2},
    "ICE_CREAM_SHOP": {STRAWBERRY: 1, MILK: 1, WHEAT: 1},
    "PET_CAFE":       {CARROT: 2},
    "SMOOTHIE_SHOP":  {STRAWBERRY: 1, MILK: 1},
    "FARMERS_MARKET": {WHEAT: 1, CARROT: 1, TOMATO: 1, STRAWBERRY: 1},
}

# Units per day per demand instance (6/day per product; x2 for single-product
# shops whose per-tick consumption is doubled).
UNITS_PER_INSTANCE_PER_DAY = 6.0


def shop_instance_counts(state) -> Dict[str, int]:
    """Number of unlocked shop instances (with replacement) per shop name."""
    counts: Dict[str, int] = {}
    for shop in state.unlocked_shops or []:
        counts[shop] = counts.get(shop, 0) + 1
    return counts


def product_instance_counts(state) -> Dict[str, int]:
    """Number of shop instances demanding each product."""
    counts: Dict[str, int] = {}
    for shop, n in shop_instance_counts(state).items():
        for product, mult in SHOP_PRODUCTS.get(shop, {}).items():
            counts[product] = counts.get(product, 0) + n * mult
    return counts


def demand_per_day(state) -> Dict[str, float]:
    """Shop demand in units/day per product (town center excluded)."""
    rate: Dict[str, float] = {}
    for product, n in product_instance_counts(state).items():
        rate[product] = rate.get(product, 0) + n * UNITS_PER_INSTANCE_PER_DAY
    return rate


# ============================================================
# Portfolio targets (adaptive)
# ============================================================

# Strawberry concurrent-plant cap. Over-planting premium crops is profitable
# because the strawberry price curve is sqrt-flat (T=100, amp 8.4): the price
# only collapses when total supply approaches demand. The ladder winner ran 36
# plants at 5 instances (supply 288 vs demand 900 - a 68% deficit that held
# the price at $202-280). +12 plants per instance doubles the old formula so
# we always sit on the steep side of the curve; floor 16 even with no shop.
def strawberry_cap(state) -> int:
    inst = product_instance_counts(state).get(STRAWBERRY, 0)
    return max(16, min(36, 4 + 12 * inst))


# Melon is planted once (day 0-11) and harvested early (age 10) for the
# day-10 cash cycle; the winner ran exactly 14.
MELON_CAP = 14


def sheep_cap(state) -> int:
    """Wool only pays when yarn demand exists: without a YARN_STORE the wool
    market gluts to the $1 floor. With demand, scale 4 + 3 per extra instance
    (7 at 2 instances, matching the ladder winner's wool play)."""
    yarn = product_instance_counts(state).get(WOOL, 0)
    if yarn <= 0:
        return 0
    return max(4, min(10, 4 + 3 * (yarn - 1)))


def cow_cap(state) -> int:
    """Cows pay through fertilizer even when milk floors out; scale with milk
    shop demand (PIZZA_SHOP / ICE_CREAM_SHOP / SMOOTHIE_SHOP)."""
    milk = product_instance_counts(state).get(MILK, 0)
    return min(10, 8 + milk)


def carrot_cap(state) -> int:
    """Carrot is fast revenue (3-4 units per ~3-day cycle) but one-time and
    gluts hard (sqrt, above 0.70). Only profitable when shops drain demand:
    PET_CAFE (x2, 12/day) or FARMERS_MARKET. Scale to demand; 0 with none."""
    count = product_instance_counts(state).get(CARROT, 0)
    if count <= 0:
        return 0
    return max(6, min(20, 8 * count))


def tomato_cap(state) -> int:
    """Tomato is ongoing (up to 8 fertilized units over days 8-11) and gluts
    hard (sqrt, above 0.60). Only profitable when PIZZA_SHOP or FARMERS_MARKET
    drains it. Scale to demand; 0 with none."""
    count = product_instance_counts(state).get(TOMATO, 0)
    if count <= 0:
        return 0
    return max(4, min(16, 8 * count))
