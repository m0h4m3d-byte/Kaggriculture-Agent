"""
planner.py - Strategic planner: orchestrates the per-turn decision pipeline.

  GameState -> WorldAnalysis -> Opportunity(enum) -> Evaluator(score/assign)
  -> per-unit actions (farmer + hands).

The planner returns the full action plan for every unit this turn.
"""

from typing import Dict, Any, List

from gamestate import GameState
from analysis import WorldAnalyzer
from opportunity import opportunity
from evaluator import evaluator


class Planner:
    def __init__(self):
        self.analyzer = WorldAnalyzer()

    def plan(self, state: GameState) -> Dict[str, List[Any]]:
        self.analyzer.analyze(state)

        tasks = opportunity.build_tasks(state, self.analyzer)

        units = [state.farmer_pos] + [tuple(h) for h in state.hands]
        actions = evaluator.assign(state, units, tasks, self.analyzer)

        return {
            "farmer": actions[0],
            "hands": actions[1:],
        }


# Global instance
planner = Planner()
