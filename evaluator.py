"""
evaluator.py - Action evaluator: assigns every unit (farmer + hands) to the
highest-value task this turn.

Rules:
  1. A unit standing on an actionable tile acts immediately (zero movement).
  2. Remaining units are assigned to the nearest unclaimed task, walking
     priority order: water > harvest > plant > drop.
  3. Tiles are claimed per-turn so two units never chase the same target.
"""

from collections import deque
from typing import Any, Dict, List, Optional, Tuple

from gamestate import GameState, Position
from task import Task
from pathfinding import get_adjacent_positions, next_move_direction
from economy import economy

PRIORITY_ORDER = ("water", "harvest", "plant", "drop")


class ActionEvaluator:
    def assign(
        self,
        state: GameState,
        units: List[Position],
        tasks: Dict[str, Dict[Tuple[int, int], Task]],
        analyzer,
    ) -> List[Optional[List[Any]]]:
        actions: List[Optional[List[Any]]] = [None] * len(units)
        claimed = set()

        # 1. Standing actions (no movement needed).
        for i, pos in enumerate(units):
            if pos in claimed:
                continue
            action = self._standing_action(state, pos, analyzer)
            if action is not None:
                actions[i] = action
                claimed.add(pos)

        # 2. Assign the rest to the nearest unclaimed task, by priority.
        for key in PRIORITY_ORDER:
            task_map = tasks.get(key, {})
            if not task_map:
                continue
            for i, pos in enumerate(units):
                if actions[i] is not None:
                    continue
                target = self._nearest_unclaimed(state, pos, task_map, claimed)
                if target is None:
                    continue
                actions[i] = self._action_for(state, pos, target, task_map[target])
                claimed.add(target)

        # 3. Idle units PASS.
        for i in range(len(units)):
            if actions[i] is None:
                actions[i] = ["PASS"]

        return actions

    def _standing_action(self, state: GameState, pos: Position, analyzer) -> Optional[List[Any]]:
        tile = state.get_tile(*pos)
        if tile is None:
            return None
        if tile.is_plant:
            if economy.is_ready(state, tile):
                return ["HARVEST"]
            if not tile.watered_today:
                return ["WATER"]
            return None
        if tile.is_empty and analyzer.should_plant(state):
            crop = economy.plantable_crop(state)
            if crop is not None:
                return ["PLANT", crop]
        return None

    def _nearest_unclaimed(
        self,
        state: GameState,
        start: Position,
        task_map: Dict[Tuple[int, int], Task],
        claimed: set,
    ) -> Optional[Position]:
        width, height = state.width, state.height
        if not (0 <= start[0] < width and 0 <= start[1] < height):
            return None

        visited = {start}
        queue = deque([start])
        while queue:
            pos = queue.popleft()
            if pos in task_map and pos not in claimed:
                return pos
            for next_pos, _ in get_adjacent_positions(pos):
                if not (0 <= next_pos[0] < width and 0 <= next_pos[1] < height):
                    continue
                if next_pos in visited:
                    continue
                visited.add(next_pos)
                queue.append(next_pos)
        return None

    def _action_for(
        self,
        state: GameState,
        pos: Position,
        target: Position,
        task: Task,
    ) -> List[Any]:
        if pos == target:
            if task.action_type == "PLANT":
                return ["PLANT", task.crop]
            if task.action_type == "WATER":
                return ["WATER"]
            if task.action_type == "HARVEST":
                return ["HARVEST"]
            if task.action_type == "DROP":
                return ["DROP"]
            return ["PASS"]
        direction = next_move_direction(state, pos, target)
        return [direction] if direction else ["PASS"]


# Global instance
evaluator = ActionEvaluator()
