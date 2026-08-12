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
import demand

# Cap concurrent animals per type - now DYNAMIC via demand.py (shop demand
# adapts the portfolio). Rationale from ladder replay analysis (1.32.6):
#   goose   0  - never seen in champion farms; egg ROI (~$57/day/animal) is
#               dwarfed by cow/sheep fertilizer+milk/wool economics
#   cow    8-10 - milk floors out without milk shops, but each cow still
#               yields ~33 milk + ~28 fertilizer/season; fertilizer alone pays
#               the $400 + ~$550 feed investment many times over
#   sheep 0-10  - wool CRASHES to the $1 floor with no yarn demand (sq-shaped
#               glut curve); with YARN instances it holds $217+, so scale
#               4 + 3 per extra instance (7 at 2 instances, the winner's play)
#   (goose removed: CHAMP_26 ablation; wool re-enabled now that feeding
#    throughput scales with 14 hands - the blocker in the 1.32.6 G0C8S6 test)
def animal_cap(state, animal: str) -> int:
    if animal == GOOSE:
        return 0
    if animal == COW:
        return demand.cow_cap(state)
    if animal == SHEEP:
        return demand.sheep_cap(state)
    return 0

# Steady-state units per day WITH daily CARE (base 1 + banked care bonus on
# the next production tick). Egg 2/day, cow 3 per 2 days, sheep 4 per 3 days.
ANIMAL_YIELD_PER_DAY: Dict[str, float] = {GOOSE: 2.0, COW: 1.5, SHEEP: 4.0 / 3.0}

# Day the first scheduled production lands for an animal placed on day 0.
ANIMAL_FIRST_YIELD_DAY: Dict[str, int] = {GOOSE: 4, COW: 8, SHEEP: 6}

# Buy order: cows are the fertilizer+milk backbone; sheep follow when yarn
# demand pays for wool.
BUY_ORDER: List[str] = [COW, SHEEP]

# Stop buying animals late in the season when they cannot pay back.
LIVESTOCK_CUTOFF_DAY = 18


class LivestockEngine:
    """Plans animal purchases, structures, and feeding demand."""

    def target_counts(self, state=None) -> Dict[str, int]:
        return {a: animal_cap(state, a) for a in ANIMALS}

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
            if owned.get(animal, 0) >= animal_cap(state, animal):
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
