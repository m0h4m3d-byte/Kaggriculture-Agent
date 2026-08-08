"""
market.py - Market order management.

Every turn the agent submits, in order:
  1. SELL  harvested produce (smart timing: sell at/above base, hold gluts,
           but always liquidate late-game or when the shed is near full)
  2. HIRE  farm hands while they still pay for themselves
  3. BUY_LAND when the current quadrant is saturated
  4. BUY_SEED for the best viable crop

Orders are capped at maxMarketOrdersPerTurn by the environment; extras are
silently dropped, so sells come first.
"""

from typing import Any, List

from constants import (
    WHEAT, DEFAULT_SEASON_DAYS,
)
from crop_lifecycle import CROP_CONFIGS
from economy import economy, CAPS

# Maximum farm hands at any time. Fib(6)=8, so hand #7 costs $8/day - still a
# bargain, but beyond this the farm is usually land- or cash-limited anyway.
MAX_HANDS = 6
# Max seeds bought per turn (market orders are limited).
SEED_ORDER_LIMIT = 10
# Cash we never spend below so we can always fund seeds/hands.
MIN_CASH_RESERVE = 200
# Land costs: NE, SW, SE (NW is free at start).
LAND_COSTS = [1000, 2000, 4000]
# Don't bother hiring or buying land this close to the end.
HIRE_CUTOFF_DAY = DEFAULT_SEASON_DAYS - 5
LAND_CUTOFF_DAY = DEFAULT_SEASON_DAYS - 10


def fib(n: int) -> int:
    """fib(1)=1, fib(2)=1, fib(3)=2, ... (cost of the n-th hire today)."""
    a, b = 0, 1
    for _ in range(n):
        a, b = b, a + b
    return a


class MarketManager:
    def get_orders(self, state) -> List[List[Any]]:
        orders: List[List[Any]] = []
        shed_total = sum(state.shed.values())

        # 1. Sell decisions.
        for item, count in state.shed.items():
            if count <= 0:
                continue
            if self._should_sell(state, item, count, shed_total):
                orders.append(["SELL", item, count])

        # 2. Hire.
        if self._should_hire(state):
            orders.append(["HIRE"])

        # 3. Buy land.
        if self._should_buy_land(state):
            orders.append(["BUY_LAND"])

        # 4. Buy seeds for the best viable crop.
        orders.extend(self._seed_orders(state))

        return orders

    def _base_price(self, item: str) -> Any:
        config = CROP_CONFIGS.get(item)
        return config.base_price if config else None

    def _should_sell(self, state, item: str, count: int, shed_total: int) -> bool:
        price = state.get_price(item)
        if price is None:
            return False
        day = state.day

        # Late season: turn everything into cash.
        if day >= DEFAULT_SEASON_DAYS - 2:
            return True

        # Shed is nearly full: sell to avoid discarding overflow.
        if shed_total >= 85:
            return True

        base = self._base_price(item)
        if base is not None:
            # Sell at or above base; hold cheap goods (town demand tends to
            # push prices up) unless it is late enough to take a discount.
            if price >= base:
                return True
            if day >= 15 and price >= base * 0.8:
                return True
        else:
            # Non-crop goods: sell if not at the floor.
            if price >= 5:
                return True
        return False

    def _should_hire(self, state) -> bool:
        if len(state.hands) >= MAX_HANDS:
            return False
        if state.day >= HIRE_CUTOFF_DAY:
            return False
        # No point hiring if there is almost nothing to do.
        empty = state.get_empty_count()
        if empty <= 2 and state.get_plant_count() < 10:
            return False
        cost = fib(state.hires_today + 1)
        return state.money >= cost + MIN_CASH_RESERVE + 200

    def _should_buy_land(self, state) -> bool:
        unlocked = len(state.unlocked_quadrants)
        if unlocked >= 4:
            return False
        if state.day >= LAND_CUTOFF_DAY:
            return False
        # Still plenty of room in the current quadrant.
        if state.get_empty_count() > 8:
            return False
        land_cost = LAND_COSTS[unlocked - 1]
        # Keep a comfortable buffer after the purchase so seed/hire spending is
        # never starved (delays the buy until the first melon payout typically).
        return state.money >= land_cost + 1000

    def _seed_orders(self, state) -> List[List[Any]]:
        crop = economy.best_crop(state)
        if crop is None:
            return []
        if state.get_empty_count() <= 0:
            return []

        # Only buy as many seeds as we can actually plant soon: bounded by the
        # real number of empty tiles, not the theoretical capacity of all hands.
        empty = state.get_empty_count()
        if empty <= 0:
            return []
        capacity = int((1 + len(state.hands)) * state.turns_per_day / 1.4)
        overall_left = max(0, min(capacity, empty) - state.get_plant_count())
        crop_cap = CAPS.get(crop, 10 ** 9)
        crop_plants = sum(1 for _, _, t in state.iter_plants() if t.crop == crop)
        crop_left = max(0, min(overall_left, crop_cap - crop_plants))
        seeds_on_hand = state.seeds.get(crop, 0)
        need = crop_left - seeds_on_hand
        if need <= 0:
            return []

        config = CROP_CONFIGS[crop]
        amount = min(need, SEED_ORDER_LIMIT)
        cost = amount * config.seed_cost
        if state.money < cost + MIN_CASH_RESERVE:
            return []
        return [["BUY_SEED", crop, amount]]


# Global instance
market_manager = MarketManager()
