"""
main.py - Entry point for the Kaggriculture Agent.

Pipeline: GameState -> Market orders -> Planner (WorldAnalysis -> Opportunity
-> Evaluator) -> per-unit actions.

The market orders are decided independently of the farmer; each unit (farmer +
hired hands) gets exactly one action per turn.
"""

from typing import Dict, Any

from gamestate import GameState
from planner import planner
from market import market_manager


class KaggricultureAgent:
    """Main agent that orchestrates all components."""

    def __call__(self, obs: Dict[str, Any]) -> Dict[str, Any]:
        # Normalize the raw observation into a typed GameState.
        state = GameState.from_obs(obs, obs.get("step", 0))

        # Market orders (sell/hire/land/seeds) are independent of the units.
        market_orders = market_manager.get_orders(state)

        # One action per unit (farmer first, then hands in order).
        plan = planner.plan(state)

        return {
            "farmer": plan["farmer"],
            "hands": plan["hands"],
            "market": market_orders,
        }


# Create agent instance (module-level so state can persist across turns).
agent = KaggricultureAgent()


def agent_function(obs: Dict[str, Any]) -> Dict[str, Any]:
    """Wrapper function for the environment."""
    return agent(obs)
