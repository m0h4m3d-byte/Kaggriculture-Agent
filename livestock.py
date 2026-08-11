"""
livestock.py - Animal economics and planning.

Animals are the highest-ROI use of farm tiles (cow ~11x, sheep ~10x, goose
~6.5x vs wheat) because CARE roughly doubles their steady-state production.
The catch: premium products (milk, wool) crash the market on gluts, so we cap
concurrent animals per type to roughly each product's market capacity T. Eggs
absorb gluts (log shape) and can be produced at higher volume; milk cannot.

CHAMP_26 ablation winner: sheep removed entirely (wool revenue never covers
sheep + feed + care/pickup labor + pasture tile; +9.5k reward with melon cap
26). Keep a small goose+cow portfolio funded only after the melon engine is
cash-positive.

Feeding is handled with bought wheat (BUY_PRODUCT WHEAT), which is roughly
equivalent in cost to growing it but far simpler to schedule and also drains
market inventory (supporting our own wheat sales).
"""

from typing import Dict, List, Optional

from constants import (
    ANIMAL_COST, ANIMAL_PRODUCT, ANIMAL_STRUCTURE,
    ANIMALS, COW, EGG, GOOSE, MILK, SHEEP, WOOL,
)
from gamestate import GameState

# Cap concurrent animals per type. The old caps were set from each product's
# market capacity T (milk T=122 -> 3 cows), but that reasoning is WRONG: milk
# starts at I0=10000 and town drains it steadily, so realized milk stays ~$270
# (1.7x base $160) even when both seats more than double production (~200
# milk/season total). The real binding constraint is feeding throughput, not
# market capacity - so the portfolio should favor the highest-ROI animal that
# feeding can sustain. Cows (~$270/2 + $67 fert per day) beat geese (~$57 egg)
# and are much less price-sensitive than eggs. G2C8 (2 geese + 8 cow cap)
# validated in self-play: +$8.3k/game vs the old G6C3 on 18 seeds, 18/18 wins.
#   egg   T=332 (linear, gentle slope) -> price ~stable, low ROI per animal
#   milk  T=122 but huge I0 headroom   -> ~$270 until ~9 cows/seat, best ROI
#   wool  T=105                        -> sheep excluded (negative ROI)
# EXPERIMENT (1.32.6 engine, 2026-08): top teams run 9 sheep + 8 cows and ZERO
# geese. Engine change: town center no longer scales demand x2/x4 late, so milk
# realized dropped to ~135% of base and shops (drawn WITH replacement, up to 8
# instances) carry most of the late demand. G0C8S6 measured on 32 seeds:
# $47,089 vs $48,782 baseline - small REGRESSION. Wool added +$4,600/seat but
# feeding gaps rose (93) and the extra cows milked more into a softer market
# (milk 118% of base). REVERTED - feeding throughput must be fixed first;
# sheep are re-testable once feeding is reliable.
ANIMAL_CAPS: Dict[str, int] = {GOOSE: 2, COW: 8, SHEEP: 0}

# Steady-state units per day WITH daily CARE (base 1 + banked care bonus on
# the next production tick). Egg 2/day, cow 3 per 2 days, sheep 4 per 3 days.
ANIMAL_YIELD_PER_DAY: Dict[str, float] = {GOOSE: 2.0, COW: 1.5, SHEEP: 4.0 / 3.0}

# Day the first scheduled production lands for an animal placed on day 0.
ANIMAL_FIRST_YIELD_DAY: Dict[str, int] = {GOOSE: 4, COW: 8, SHEEP: 6}

# Buy order: geese are cheapest and pay fastest; cows follow (sheep removed).
BUY_ORDER: List[str] = [GOOSE, COW]

# Stop buying animals late in the season when they cannot pay back.
LIVESTOCK_CUTOFF_DAY = 18


class LivestockEngine:
    """Plans animal purchases, structures, and feeding demand."""

    def target_counts(self) -> Dict[str, int]:
        return dict(ANIMAL_CAPS)

    def owned_on_farm(self, state: GameState) -> Dict[str, int]:
        """Animals currently placed on structures."""
        counts: Dict[str, int] = {a: 0 for a in ANIMALS}
        for _, _, tile in state.iter_animals():
            if tile.animal:
                counts[tile.animal] = counts.get(tile.animal, 0) + 1
        return counts

    def owned_in_shed(self, state: GameState) -> Dict[str, int]:
        return {a: state.get_shed_count(a) for a in ANIMALS}

    def owned_carried(self, state: GameState) -> Dict[str, int]:
        """Animals currently held in unit inventories (picked up, not placed)."""
        counts: Dict[str, int] = {a: 0 for a in ANIMALS}
        for inv in state.inventories:
            for a in ANIMALS:
                counts[a] = counts.get(a, 0) + inv.get(a, 0)
        return counts

    def total_owned(self, state: GameState) -> Dict[str, int]:
        """All animals we own: on structures, in the shed, or carried."""
        o = self.owned_on_farm(state)
        s = self.owned_in_shed(state)
        c = self.owned_carried(state)
        return {a: o.get(a, 0) + s.get(a, 0) + c.get(a, 0) for a in ANIMALS}

    def empty_structures(self, state: GameState) -> Dict[str, int]:
        counts: Dict[str, str] = {"COOP": 0, "PASTURE": 0}
        for _, _, tile in state.iter_tiles():
            if tile.is_structure and tile.animal is None:
                counts[tile.kind] = counts.get(tile.kind, 0) + 1
        return counts

    def next_to_buy(self, state: GameState, money: float) -> Optional[str]:
        """Cheapest affordable animal we still need, in BUY_ORDER preference."""
        if state.day >= LIVESTOCK_CUTOFF_DAY:
            return None
        owned = self.total_owned(state)
        for animal in BUY_ORDER:
            if owned.get(animal, 0) >= ANIMAL_CAPS[animal]:
                continue
            if money >= ANIMAL_COST[animal]:
                return animal
        return None

    def needed_structure(self, state: GameState) -> Optional[str]:
        """Structure type to build next (a home for an owned, unplaced animal)."""
        placed = self.owned_on_farm(state)
        empty = self.empty_structures(state)
        owned = self.total_owned(state)
        for animal in BUY_ORDER:
            structure = ANIMAL_STRUCTURE[animal]
            if empty.get(structure, 0) + placed.get(animal, 0) < owned.get(animal, 0):
                return structure
        return None

    def pending_placements(self, state: GameState) -> Dict[str, int]:
        """Animals in shed whose structure already exists (ready to place)."""
        empty = self.empty_structures(state)
        result: Dict[str, int] = {}
        for animal in ANIMALS:
            structure = ANIMAL_STRUCTURE[animal]
            if empty.get(structure, 0) > 0 and state.get_shed_count(animal) > 0:
                result[animal] = state.get_shed_count(animal)
        return result

    def available_to_place(self, state: GameState) -> Dict[str, int]:
        """Animals ready for a structure right now: in the shed or carried."""
        s = self.owned_in_shed(state)
        c = self.owned_carried(state)
        return {a: s.get(a, 0) + c.get(a, 0) for a in ANIMALS}

    def feed_demand(self, state: GameState) -> int:
        """Number of animals that still need feeding today."""
        return sum(1 for _, _, t in state.iter_animals() if not t.fed_today)

    def care_demand(self, state: GameState) -> int:
        return sum(1 for _, _, t in state.iter_animals() if not t.cared_today)

    def harvest_demand(self, state: GameState) -> int:
        return sum(1 for _, _, t in state.iter_animals() if t.yield_units > 0)

    def fertilizer_demand(self, state: GameState) -> int:
        return sum(1 for _, _, t in state.iter_animals() if t.fertilizer_available)


# Global instance
livestock = LivestockEngine()
