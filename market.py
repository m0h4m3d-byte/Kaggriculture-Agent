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
    WHEAT, STRAWBERRY, FERTILIZER, DEFAULT_SEASON_DAYS, PRODUCT_BASE,
    ANIMAL_STRUCTURE, ANIMAL_COST,
)
from crop_lifecycle import CROP_CONFIGS
from economy import economy, CAPS
from livestock import livestock
import evaluator
from telemetry import log

# Maximum farm hands at any time. Champion hits 14 by day 11.
MAX_HANDS = 14
# Max seeds bought per turn (market orders are limited).
SEED_ORDER_LIMIT = 10
# Cash we never spend below so we can always fund seeds/hands.
MIN_CASH_RESERVE = 200
# Operating buffer we keep above before buying another animal, so crops and
# feeding never starve on cash (animals must pay back before we expand).
ANIMAL_CASH_BUFFER = 600
# Don't buy animals before day 0 so crops get established first.
ANIMAL_START_DAY = 0
# Hire target schedule: ramp to 14 by day 11 (champion pace).
# Index = day, value = target hands. Missing days interpolate/hold.
HIRE_TARGET_BY_DAY = {
    0: 4,
    3: 5,
    7: 7,
    10: 10,
    11: 14,
}
# Land costs: NE, SW, SE (NW is free at start).
LAND_COSTS = [1000, 2000, 4000]
# Hands stay profitable through the final days: existing late crops (strawberry
# sells at $280-310, wheat at $50) and animals still need daily watering and
# collecting, while hand #14 costs only $21/day. Hire through end of season.
HIRE_CUTOFF_DAY = DEFAULT_SEASON_DAYS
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

        # 1. Sell decisions (reserve wheat needed to feed animals today).
        carried_wheat = sum(inv.get(WHEAT, 0) for inv in state.inventories)
        orders.extend(self._sell_orders(state, shed_total, carried_wheat))

        # 2. Feed wheat (animals must eat daily).
        feed = self._feed_wheat_order(state)
        if feed is not None:
            orders.append(feed)

        # 3. Buy animals up to the planned portfolio.
        animal = self._animal_order(state)
        if animal is not None:
            orders.append(animal)

        # 4. Hire.
        if self._should_hire(state):
            orders.append(["HIRE"])

        # 5. Buy land.
        if self._should_buy_land(state):
            orders.append(["BUY_LAND"])

        # 6. Buy seeds for the best viable crop.
        orders.extend(self._seed_orders(state))

        log({
            "evt": "orders",
            "player": state.player,
            "step": state.step, "day": state.day, "hour": state.hour,
            "orders": [list(o) for o in orders],
            "prices": dict(state.prices),
            "money": state.money,
            "shed": dict(state.shed),
        })

        return orders

    def _sell_orders(self, state, shed_total, carried_wheat) -> List[List[Any]]:
        """Build SELL orders (champion behavior: one full-count order per item
        whenever the _should_sell gate passes). Factored out of get_orders so
        sell experiments can monkeypatch a single method."""
        orders: List[List[Any]] = []
        for item, count in state.shed.items():
            if count <= 0:
                continue
            # Animals in the shed are awaiting placement on a structure; they
            # are never sold (BUY_ANIMAL price is high, they produce far more
            # long-term, and selling them would also skip the manure stream).
            if item in ANIMAL_STRUCTURE:
                continue
            sell_count = count
            if item == WHEAT:
                reserve = max(0, livestock.feed_demand(state) - carried_wheat)
                sell_count = max(0, count - reserve)
            if item == FERTILIZER:
                # Hold back what fertilizing the strawberry/tomato beds needs;
                # sell the surplus (FERTILIZE doubles the next watered
                # production - worth far more than the fertilizer's sale price).
                reserve = economy.fertilizer_demand(state) if evaluator.FERTILIZE_ENABLED else 0
                sell_count = max(0, count - reserve)
            if sell_count <= 0:
                continue
            if self._should_sell(state, item, sell_count, shed_total):
                orders.append(["SELL", item, sell_count])
        return orders

    def _base_price(self, item: str) -> Any:
        config = CROP_CONFIGS.get(item)
        if config is not None:
            return config.base_price
        return PRODUCT_BASE.get(item)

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
        # Hire target schedule: ramp to 14 by day 11 (champion pace).
        target = MAX_HANDS
        for day in sorted(HIRE_TARGET_BY_DAY.keys()):
            if state.day >= day:
                target = HIRE_TARGET_BY_DAY[day]
            else:
                break
        if len(state.hands) >= target:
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
        if state.get_empty_count() > 14:
            return False
        land_cost = LAND_COSTS[unlocked - 1]
        # Keep a comfortable buffer after the purchase so seed/hire spending is
        # never starved (delays the buy until the first melon payout typically).
        return state.money >= land_cost + 600

    def _feed_wheat_order(self, state) -> List[List[Any]]:
        """Buy wheat to cover today's remaining animal feeding, if short."""
        demand = livestock.feed_demand(state)
        if demand <= 0:
            return None
        shed_wheat = state.get_shed_count(WHEAT)
        carried = sum(inv.get(WHEAT, 0) for inv in state.inventories)
        if shed_wheat + carried >= demand:
            return None
        amount = min(demand - shed_wheat, 20)
        price = state.get_price(WHEAT) or 1
        cost = amount * price
        if state.money < cost + MIN_CASH_RESERVE:
            return None
        return ["BUY_PRODUCT", WHEAT, amount]

    def _animal_order(self, state) -> List[List[Any]]:
        """Buy the next planned animal, if we can afford it and it has a home."""
        if state.day < ANIMAL_START_DAY:
            return None
        animal = livestock.next_to_buy(state, state.money - MIN_CASH_RESERVE)
        if animal is None:
            return None
        # Keep a comfortable operating buffer so crops/feeding never starve.
        if state.money < ANIMAL_COST[animal] + ANIMAL_CASH_BUFFER:
            return None
        # Only buy if a structure exists or can be built (empty tile available).
        empty_structs = livestock.empty_structures(state)
        structure = ANIMAL_STRUCTURE[animal]
        if empty_structs.get(structure, 0) <= 0 and state.get_empty_count() <= 0:
            return None
        return ["BUY_ANIMAL", animal, 1]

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
        # Seed buys are bound by the static CAPS (cash-discipline guard) rather
        # than the aspirational demand caps: buying the full 36-plant strawberry
        # wave up-front bankrupts the cash cycle and starves the melon/cattle
        # ramp (measured regression). CAPS rows stay low for premium crops.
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
        # Premium seeds (strawberry @ $100) need a fatter operating buffer than
        # cheap seeds: buying them while cash is thin starves the melon/cattle
        # ramp that funds the mid-game (measured regression when unbounded).
        reserve = 500 if crop == STRAWBERRY else MIN_CASH_RESERVE
        if state.money < cost + reserve:
            return []
        return [["BUY_SEED", crop, amount]]


# Global instance
market_manager = MarketManager()
