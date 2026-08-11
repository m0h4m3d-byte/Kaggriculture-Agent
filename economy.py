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

# Hard cap on concurrent plants per risky crop (glut control). Wheat uncapped.
# CHAMP_26 ablation winner: melon cap 3 -> 26 (price decays gently at scale),
# strawberry 4 -> 8, tomato 6 -> 8.
# self-play optimum (G2C8 portfolio): melon cap 26 -> 8 wins over 26/10/6/5
# (5=44.7k, 6=50.3k, 8=53.7k peak, 10=48.4k, 26=49.0k on seeds 0-5).
# EXPERIMENT (1.32.6 engine, 2026-08): melon cap 6 REGRESSED 32-seed self-play
# to $45,602 vs $49,419 (cap 8 + feeder fix). Melon price rose to 83% of base
# and watering gaps fell (105->82), but melon units halved and the freed
# water/labor shifted to strawberry, whose extra 400+ units crashed strawberry
# price; milk units also dropped. Cap 8 restored.
# EXPERIMENT (1.32.6 engine, 2026-08): strawberry cap 24 alone: -$396 (watering
# gaps 122 - 8 hands can't serve 24 plants); with hands 12: -$4,502 (cash
# starvation). Cap 8 restored as best measured with the 8-hand system.
CAPS: Dict[str, int] = {
    CARROT: 12,
    TOMATO: 8,
    STRAWBERRY: 8,
    MELON: 8,
}

# A non-wheat crop must beat wheat's expected profit/tile-day by this margin.
WHEAT_BEAT_MARGIN = 1.15


class EconomyEngine:
    """Economic decision engine: crop ROI, readiness, planting choice."""

    def peak_yield(self, crop: str) -> int:
        """Expected total units a well-watered plant produces."""
        config = CROP_CONFIGS[crop]
        if config.is_ongoing:
            return config.total_yields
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
        if counts.get(crop, 0) >= CAPS.get(crop, 10 ** 9):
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

    def best_crop(self, state) -> Optional[str]:
        """Best crop to buy seeds for (ignores current seed stock)."""
        ranked = self._ranked(state)
        if not ranked:
            return None
        best = ranked[0][1]
        if best != WHEAT and self.is_viable(WHEAT, state.day):
            wheat_score = self._score(WHEAT, state, self._plant_counts(state))
            if ranked[0][0] < wheat_score * WHEAT_BEAT_MARGIN:
                best = WHEAT
        return best

    def plantable_crop(self, state) -> Optional[str]:
        """Best crop to plant right now that we already hold seeds for."""
        ranked = self._ranked(state)
        if not ranked:
            return None
        best = None
        for score, crop in ranked:
            if state.seeds.get(crop, 0) > 0:
                best = crop
                break
        if best is None:
            return None
        if best != WHEAT and state.seeds.get(WHEAT, 0) > 0:
            counts = self._plant_counts(state)
            wheat_score = self._score(WHEAT, state, counts)
            if ranked[0][0] < wheat_score * WHEAT_BEAT_MARGIN and best == ranked[0][1]:
                best = WHEAT
        return best

    def _plant_counts(self, state) -> Dict[str, int]:
        counts: Dict[str, int] = {}
        for _, _, tile in state.iter_plants():
            counts[tile.crop] = counts.get(tile.crop, 0) + 1
        return counts

    def fertilize_eligible(self, state, tile) -> bool:
        """True when FERTILIZE on this plant doubles the next watered
        production (+1 unit). Only strawberry/tomato (ongoing) benefit:
        one fertilize covers 3 days, i.e. 2 strawberry productions or 3
        tomato productions, so fertilizing on production days keeps the
        bonus covering the whole yield schedule (2 fertilizes per plant).
        """
        if tile.crop not in (TOMATO, STRAWBERRY):
            return False
        if tile.yield_units > 0:
            return False  # harvest first
        if tile.fertilized_until_day >= state.day:
            return False
        config = CROP_CONFIGS[tile.crop]
        if not (config.first_yield_day <= state.day <= config.max_yield_day):
            return False
        interval = 2 if tile.crop == STRAWBERRY else 1
        return (state.day - config.first_yield_day) % interval == 0

    def fertilizer_demand(self, state) -> int:
        """Fertilizer units to hold back from sale for FERTILIZE: 2 per
        strawberry/tomato plant that can still produce. Steady across days
        (not gated on the production-day alignment) so we never sell the
        reserve mid-window and have to buy it back.
        """
        demand = 0
        for _, _, tile in state.iter_plants():
            if tile.crop not in (TOMATO, STRAWBERRY):
                continue
            if tile.yield_units > 0:
                continue
            if tile.fertilized_until_day >= state.day:
                continue
            config = CROP_CONFIGS[tile.crop]
            if state.day <= config.max_yield_day:
                demand += 2
        return demand

    def is_ready(self, state, tile) -> bool:
        """True if this plant should be harvested now.

        One-time crops are harvested at peak yield (max_yield_day) rather than
        ASAP - that maximizes units per tile while using fewer actions. Ongoing
        crops are harvested whenever a scheduled yield is waiting.
        """
        if tile.yield_units <= 0:
            return False
        config = CROP_CONFIGS[tile.crop]
        age = state.day - tile.planted_day
        if config.is_ongoing:
            return age >= config.first_yield_day
        return age >= config.max_yield_day


# Global instance
economy = EconomyEngine()
