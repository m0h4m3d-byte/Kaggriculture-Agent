"""
economy.py - Economic analysis and dynamic crop selection.

Every crop decision is scored by expected profit per tile-day at the CURRENT
market price, weighted by each crop's price-stability under the dynamic market
(premium goods crash hardest on gluts), and gated by season length and per-crop
plant caps. Wheat is the safe compounding baseline; other crops must clearly
beat it before the agent invests in them.
"""

from typing import Dict, List, Optional, Tuple

from constants import (
    WHEAT, CARROT, TOMATO, STRAWBERRY, MELON, CROPS,
    DEFAULT_SEASON_DAYS,
)
from crop_lifecycle import CROP_CONFIGS
import demand


# Share of the base price a seller realistically realizes per unit, given how
# quickly the market crashes on gluts. Staples absorb oversupply (wheat 1.0);
# premium goods (melon, strawberry) collapse toward the $1 floor.
STABILITY: Dict[str, float] = {
    WHEAT: 1.00,
    CARROT: 0.90,
    TOMATO: 0.85,
    STRAWBERRY: 0.85,
    MELON: 0.60,
}

# Hard caps on concurrent plants per risky crop. Dynamic via demand.py where
# shop demand drives scale (strawberry, melon), and zero for crops the
# champion-farm measurements exclude (tomato, carrot - the ladder winners ran
# none). Wheat uncapped. See demand.py for the target rationale.
def crop_cap(state, crop: str) -> int:
    if crop == STRAWBERRY:
        return demand.strawberry_cap(state)
    if crop == MELON:
        return demand.MELON_CAP
    if crop == CARROT:
        return demand.carrot_cap(state)
    if crop == TOMATO:
        return demand.tomato_cap(state)
    return 10 ** 9

# A non-wheat crop must beat wheat's expected profit/tile-day by this margin.
WHEAT_BEAT_MARGIN = 1.15


class EconomyEngine:
    """Economic decision engine: crop ROI, readiness, planting choice."""

    def peak_yield(self, crop: str) -> int:
        """Expected total units a well-watered plant produces. Ongoing crops
        are harvested each scheduled yield and fertilized (x2) - the champion
        farm's strawberry ran ~8 units/plant (36 plants -> 286 sold)."""
        config = CROP_CONFIGS[crop]
        if config.is_ongoing:
            return 2 * config.total_yields
        return config.max_yield_without_fertilizer

    def tile_days(self, crop: str) -> int:
        """Days a tile is occupied from planting through peak yield."""
        config = CROP_CONFIGS[crop]
        if config.is_ongoing:
            if crop == STRAWBERRY:  # yields every other day
                last = config.first_yield_day + 2 * (config.total_yields - 1)
            else:  # TOMATO: daily yields
                last = config.first_yield_day + config.total_yields - 1
            return last + 1
        return config.max_yield_day + 1

    def profit_per_tile_day(self, crop: str, price: int) -> float:
        config = CROP_CONFIGS[crop]
        profit = self.peak_yield(crop) * price - config.seed_cost
        return profit / max(1, self.tile_days(crop))

    def is_viable(self, crop: str, day: int) -> bool:
        """Can this crop mature (first yield) before the season ends?"""
        config = CROP_CONFIGS[crop]
        return day + config.first_yield_day <= DEFAULT_SEASON_DAYS - 1

    def _score(self, crop: str, state, counts: Dict[str, int]) -> float:
        config = CROP_CONFIGS[crop]
        if counts.get(crop, 0) >= crop_cap(state, crop):
            return -1.0
        price = state.get_price(crop) or config.base_price
        return self.profit_per_tile_day(crop, price) * STABILITY[crop]

    def _ranked(self, state) -> List[Tuple[float, str]]:
        day = state.day
        counts: Dict[str, int] = {}
        for _, _, tile in state.iter_plants():
            counts[tile.crop] = counts.get(tile.crop, 0) + 1

        ranked = []
        for crop in CROPS:
            if not self.is_viable(crop, day):
                continue
            score = self._score(crop, state, counts)
            if score > 0:
                ranked.append((score, crop))
        ranked.sort(reverse=True)
        return ranked

    def plant_target(self, state, crop: str) -> int:
        """Target plant count for a crop today. Reproduces the ladder winners'
        exact planting schedule (waves in parallel, one crop leading at a time):
          day 0:   wheat ->5 AND melon ->5 (melon pays day 10, wheat day 5)
          day 1:   melon ->10 (wave 1 finishes; the winner sold 48-66 melon
                   units on day 10-11 = ~10 plants)
          day 2-9: strawberry ONLY -> ramps to the demand cap as shop
                   instances unlock (winner: 1,3,8,15,20 by days 3..9)
          day 10-11: strawberry + melon ->14 (harvest pays the ramp; new
                   melon matures day 20-21 for the late game)
          day 12-18: strawberry + wheat ->13 to top up tiles
          day 19+: wheat wave-2 unlimited (strawberry/melon waves are over;
                   freed tiles all go to wheat)
        """
        day = state.day
        if crop == WHEAT:
            if day <= 11:
                return 5
            if day <= 18:
                return 13
            return 10 ** 9
        if crop == MELON:
            if day <= 9:
                return 10
            if day <= 11:
                return demand.MELON_CAP
            return 0
        if crop == STRAWBERRY:
            if 3 <= day <= 18:
                return demand.strawberry_cap(state)
            return 0
        if crop == CARROT:
            # Fast turnaround crop (yields day 2-3): plant continuously while
            # a shop drains demand. First wave overlaps the melon cash cycle
            # without delaying it (cheap seeds, 3-day occupancy).
            if 0 <= day <= 24:
                return demand.carrot_cap(state)
            return 0
        if crop == TOMATO:
            # Slow ongoing crop: plant mid-season so the day-8 first yield
            # lands while demand is strong; stop new beds after day 18.
            if 4 <= day <= 18:
                return demand.tomato_cap(state)
            return 0
        return 0

    def plant_queue(self, state) -> List[str]:
        """Crops to plant this turn, in urgency order (strawberry > melon >
        wheat). Each crop's target comes from plant_target()."""
        counts = self._plant_counts(state)
        return [
            crop for crop in (STRAWBERRY, MELON, CARROT, TOMATO, WHEAT)
            if counts.get(crop, 0) < self.plant_target(state, crop)
        ]

    def best_crop(self, state) -> Optional[str]:
        """Best crop to buy seeds for (ignores current seed stock)."""
        queue = self.plant_queue(state)
        return queue[0] if queue else None

    def plantable_crop(self, state) -> Optional[str]:
        """Best crop to plant right now that we already hold seeds for."""
        for crop in self.plant_queue(state):
            if state.seeds.get(crop, 0) > 0:
                return crop
        return None

    def _plant_counts(self, state) -> Dict[str, int]:
        counts: Dict[str, int] = {}
        for _, _, tile in state.iter_plants():
            counts[tile.crop] = counts.get(tile.crop, 0) + 1
        return counts

    def fertilize_eligible(self, state, tile) -> bool:
        """True when FERTILIZE on this plant doubles the next watered
        production (+1 unit per day -> +2). One-time crops (wheat) pay it
        once, anytime inside the bonus window: fertilized wheat reaches 6
        units instead of 3, and the winners' day-5 wheat cash was all
        fertilized. Ongoing crops need the fertilized window to cover the
        END-of-day production refresh, so fertilize must land the day BEFORE
        a scheduled production. Strawberry (interval 2): fertilize on days 9
        and 13 for a day-0 planting (covers productions 10+12 and 14+16).
        Tomato (interval 1): fertilize day 7-8 then 9-10 (covers 8+9 and
        10+11).
        """
        config = CROP_CONFIGS[tile.crop]
        age = state.day - tile.planted_day
        if tile.crop == WHEAT:
            # One-time crop: fertilize ANY time in the bonus window. Unlike
            # strawberry/tomato, wheat already holds yield units from watering
            # (yield accumulates day 1+) so it must NOT be gated on empty.
            return config.bonus_window_start <= age <= config.max_yield_day
        if tile.yield_units > 0:
            return False  # harvest first
        if tile.fertilized_until_day >= state.day:
            return False
        if tile.crop not in (TOMATO, STRAWBERRY):
            return False
        interval = config.interval or 1
        if not (config.first_yield_day - 1 <= state.day <= config.last_yield_day):
            return False
        return (state.day - tile.planted_day - config.first_yield_day + 1) \
            % interval == 0

    def fertilizer_demand(self, state) -> int:
        """Fertilizer units to hold back from sale for FERTILIZE: 2 per
        strawberry/tomato plant that can still produce, 1 per wheat plant in
        its bonus window. Steady across days (not gated on the
        production-day alignment) so we never sell the reserve mid-window
        and have to buy it back.
        """
        demand = 0
        for _, _, tile in state.iter_plants():
            config = CROP_CONFIGS[tile.crop]
            if tile.crop == WHEAT:
                # Wheat already holds yield from watering; don't skip on yield.
                if tile.fertilized_until_day >= state.day:
                    continue
                age = state.day - tile.planted_day
                if config.bonus_window_start <= age <= config.max_yield_day:
                    demand += 1
                continue
            if tile.yield_units > 0:
                continue
            if tile.fertilized_until_day >= state.day:
                continue
            if tile.crop not in (TOMATO, STRAWBERRY):
                continue
            if state.day <= config.last_yield_day:
                demand += 2
        return demand

    def is_ready(self, state, tile) -> bool:
        """True if this plant should be harvested now.

        One-time crops are harvested at peak yield (max_yield_day) rather than
        ASAP - that maximizes units per tile while using fewer actions. Melon
        is the exception: it is harvested at FIRST yield (age 10, ~5 units
        instead of 6) because the day-10 melon payout is the cash engine that
        funds the 14-hand ramp, the strawberry wave, and the third quadrant -
        the ladder winners all harvested early. Ongoing crops are harvested
        whenever a scheduled yield is waiting.
        """
        if tile.yield_units <= 0:
            return False
        config = CROP_CONFIGS[tile.crop]
        age = state.day - tile.planted_day
        if config.is_ongoing:
            return age >= config.first_yield_day
        if tile.crop == MELON:
            return age >= config.first_yield_day
        return age >= config.max_yield_day


# Legacy CAPS for market.py compatibility (static caps from CHAMP_29;
# dynamic caps via demand.py are used by crop_cap function)
# MELON=10 matches champion's 10 melon (5 day 0 + 5 day 1)
# STRAWBERRY=14: raising 8->14 buys a fuller day-3..18 ramp when cash allows
# (cash-guarded in market.py), while still protecting the melon/cattle cycle.
CAPS = {WHEAT: 10**9, CARROT: 12, TOMATO: 8, STRAWBERRY: 14, MELON: 10}


# Global instance
economy = EconomyEngine()
