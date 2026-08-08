"""
actions.py - Action builder for the environment.
"""

from typing import Any, Dict, List, Optional

from task import Task
from constants import WHEAT


class ActionBuilder:
    """Builds environment actions from tasks."""

    @staticmethod
    def build(task: Task, market_actions: Optional[List] = None) -> Dict[str, Any]:
        """Build a full action dict (used by tests / non-movement callers)."""
        market_actions = market_actions or []
        return {
            "farmer": ActionBuilder.build_farmer_action(task),
            "hands": [],
            "market": market_actions,
        }

    @staticmethod
    def build_farmer_action(task: Task) -> List[str]:
        """Convert a task into the farmer action list."""
        action_type = task.action_type
        if action_type == "PLANT":
            return ["PLANT", task.crop or WHEAT]
        if action_type == "WATER":
            return ["WATER"]
        if action_type == "HARVEST":
            return ["HARVEST"]
        if action_type == "FERTILIZE":
            return ["FERTILIZE"]
        if action_type == "DROP":
            return ["DROP"]
        if action_type == "DIG":
            return ["DIG"]
        if action_type == "FEED":
            return ["FEED"]
        if action_type == "CARE":
            return ["CARE"]
        if action_type == "COLLECT_FERTILIZER":
            return ["COLLECT_FERTILIZER"]
        if action_type == "PICKUP":
            return ["PICKUP", task.item] if task.item else ["PICKUP"]
        if action_type == "PLACE":
            return ["PLACE", task.item] if task.item else ["PLACE"]
        if action_type == "BUILD_COOP":
            return ["BUILD_COOP"]
        if action_type == "BUILD_PASTURE":
            return ["BUILD_PASTURE"]
        # "MOVE_TO" is resolved to an actual direction by main.py; any
        # unresolved task degrades to PASS rather than a broken action.
        return ["PASS"]
