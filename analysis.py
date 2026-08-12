"""
analysis.py - World analysis: normalize the game state into the numbers every
decision needs: time remaining, cash, unit count, action budget, plant capacity,
and current utilization.
"""

from typing import Dict, Optional, Any

from constants import DEFAULT_SEASON_DAYS
from gamestate import GameState
from economy import economy
from livestock import livestock


class WorldAnalyzer:
    """Computes derived facts about the current game state."""

    def __init__(self):
        self.season_days = DEFAULT_SEASON_DAYS
        # Each plant needs ~1 watering action per day plus amortized
        # plant/harvest overhead (~0.4 action/day).
        self.actions_per_plant_day = 1.4
        self.last: Dict[str, Any] = {}

    def analyze(self, state: GameState) -> Dict[str, Any]:
        num_units = 1 + len(state.hands)
        action_budget = num_units * state.turns_per_day
        plant_capacity = max(1, int(action_budget / self.actions_per_plant_day))
        plant_capacity = min(plant_capacity, state.width * state.height)

        self.last = {
            "num_units": num_units,
            "action_budget": action_budget,
            "plant_capacity": plant_capacity,
            "plants": state.get_plant_count(),
            "empty": state.get_empty_count(),
            "days_left": max(0, self.season_days - state.day),
            "shed_total": sum(state.shed.values()),
            "money": state.money,
        }
        return self.last

    def should_plant(self, state: GameState) -> bool:
        """Should the farm still be adding new plants this turn?

        Pure queue check: plant_target() per crop already caps how many of
        each crop we want, and free tiles are the only real constraint (the
        old action-budget heuristic died once the farm outgrew its 25-tile
        start - with 14 hands it made 'capacity' huge, and with 0 hands at
        day start it froze all planting at ~17 plants, which is exactly what
        starved the strawberry ramp and the wheat wave 2).
        """
        if state.day + 2 >= self.season_days:
            return False
        if state.get_empty_count() <= 0:
            return False
        for crop in economy.plant_queue(state):
            if state.seeds.get(crop, 0) > 0:
                return True
        return False

    def needed_structure(self, state: GameState) -> Optional[str]:
        """The next structure type to build for an owned, unplaced animal."""
        return livestock.needed_structure(state)
