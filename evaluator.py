"""
evaluator.py - Action evaluator: assigns every unit (farmer + hands) to the
highest-value task this turn.

Rules:
  1. A unit standing on an actionable tile acts immediately (zero movement),
     resolving whatever is most urgent under it (plant care, animal care,
     structure placement, shed errands).
  2. Remaining units are assigned to the nearest unclaimed task in priority
     order: water > feed > harvest > harvest_animal > collect > care >
     fertilize > pickup > place > build > plant > drop.
  3. Constrained tasks only go to units that can perform them (FEED requires
     carrying wheat; PLACE requires holding the matching animal).
  4. Tiles are claimed per-turn so two units never chase the same target.
"""

from collections import deque
from typing import Any, Dict, List, Optional, Tuple

from constants import ANIMALS, ANIMAL_STRUCTURE, WHEAT, FERTILIZER
from gamestate import GameState, Position
from task import Task
from pathfinding import get_adjacent_positions, next_move_direction
from economy import economy
from livestock import livestock
from telemetry import log

PRIORITY_ORDER = (
    "water", "feed", "harvest", "harvest_animal", "collect",
    "care", "fertilize", "pickup", "place", "build", "dig", "plant", "drop",
)

# Loaded enough that a unit should bank produce before doing anything else.
DROP_INVENTORY_THRESHOLD = 25

# A/B ablation switch: set False to reproduce pre-FERTILIZE CHAMP_28 behavior
# (no fertilize tasks, no standing FERTILIZE, no fertilizer reserve).
FERTILIZE_ENABLED = True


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

        log({
            "evt": "turn",
            "player": state.player,
            "day": state.day, "hour": state.hour, "step": state.step,
            "analyzer": dict(getattr(analyzer, "last", {}) or {}),
        })

        # 1. Standing actions (no movement needed).
        for i, pos in enumerate(units):
            if pos in claimed:
                continue
            action = self._standing_action(state, i, pos, analyzer)
            if action is not None:
                actions[i] = action
                claimed.add(pos)
                log({"evt": "stand", "player": state.player, "unit": i, "pos": list(pos), "action": action})

        # 2. Assign the rest to the nearest unclaimed task, by priority.
        for key in PRIORITY_ORDER:
            task_map = tasks.get(key, {})
            if not task_map:
                continue
            for i, pos in enumerate(units):
                if actions[i] is not None:
                    continue
                if key == "place":
                    target = self._nearest_placeable(
                        state, pos, task_map, claimed, self._held(state, i))
                else:
                    if not self._can_take(state, i, key):
                        log({"evt": "blocked", "player": state.player, "unit": i, "pos": list(pos),
                             "key": key, "reason": "cannot_take"})
                        continue
                    target = self._nearest_unclaimed(state, pos, task_map, claimed)
                if target is None:
                    continue
                actions[i] = self._action_for(state, pos, target, task_map[target])
                claimed.add(target)
                dist = abs(target[0] - pos[0]) + abs(target[1] - pos[1])
                log({"evt": "task", "player": state.player, "unit": i, "pos": list(pos), "key": key,
                     "target": list(target), "dist": dist, "action": actions[i],
                     "priority": task_map[target].priority.name})

        # 3. Idle units PASS.
        for i in range(len(units)):
            if actions[i] is None:
                pos = units[i]
                actions[i] = ["PASS"]
                log({"evt": "pass", "player": state.player, "unit": i, "pos": list(pos),
                     "reason": self._pass_reason(state, i, pos),
                     "task_counts": {k: len(v) for k, v in tasks.items()}})

        return actions

    def _pass_reason(self, state: GameState, i: int, pos: Position) -> str:
        """Why a unit produced PASS this turn (analysis only, never used in
        decision-making)."""
        held = self._held(state, i)
        tile = state.get_tile(*pos)
        if self._holding_animal(held):
            return "carrier_no_place_target"
        if tile is None:
            return "off_board"
        if tile.is_locked:
            return "on_locked_tile"
        if tile.is_plant:
            return "plant_no_need"
        if tile.is_structure and tile.animal is None:
            return "empty_structure_no_animal_held"
        if tile.is_structure:
            return "structure_no_need"
        if tile.is_weed:
            return "on_weed_no_dig_task"
        if state.is_shed_adjacent(pos):
            return "shed_nothing_to_fetch"
        if tile.is_empty:
            return "empty_tile_no_task"
        return "no_task_reachable"

    def _held(self, state: GameState, i: int) -> Dict[str, int]:
        if i < len(state.inventories):
            return state.inventories[i]
        return {}

    def _can_take(self, state: GameState, i: int, key: str) -> bool:
        held = self._held(state, i)
        # A unit carrying an animal must deliver it to its structure first.
        if self._holding_animal(held):
            return key == "place"
        if key == "feed":
            return held.get(WHEAT, 0) > 0
        # Dedicated feeder: while animals still need feeding today, a unit that
        # holds feed wheat is reserved for feeding (and delivering animals) -
        # otherwise higher-priority water tasks steal the wheat carriers and
        # the herd goes unfed (feeding gaps were the #1 herd leak).
        if held.get(WHEAT, 0) > 0 and livestock.feed_demand(state) > 0:
            return key == "place"
        if key == "fertilize":
            return held.get(FERTILIZER, 0) > 0
        # Dedicated fertilizer-carrier: while plants need fertilizing, a unit
        # that picked up fertilizer is reserved for FERTILIZE - otherwise
        # higher-priority water tasks keep the carrier watering and the
        # fertilize window slips by (this was silently dropping all early
        # wheat fertilization).
        if held.get(FERTILIZER, 0) > 0 and economy.fertilizer_demand(state) > 0:
            return key == "fertilize"
        return True

    @staticmethod
    def _holding_animal(held: Dict[str, int]) -> bool:
        return any(held.get(a, 0) > 0 for a in ANIMALS)

    def _standing_action(self, state: GameState, i: int, pos: Position, analyzer) -> Optional[List[Any]]:
        tile = state.get_tile(*pos)
        if tile is None:
            return None
        # Locked tiles (unbought quadrants) no-op every tile operation.
        if tile.is_locked:
            return None
        held = self._held(state, i)
        carrying = self._holding_animal(held)

        # ---- Plants ----
        if tile.is_plant:
            # A carrier must not gather more load; deliver the animal first.
            if carrying:
                return None
            if economy.is_ready(state, tile):
                return ["HARVEST"]
            if FERTILIZE_ENABLED and held.get(FERTILIZER, 0) > 0 \
                    and economy.fertilize_eligible(state, tile):
                return ["FERTILIZE"]
            if not tile.watered_today:
                return ["WATER"]
            return None

        # ---- Animal structures ----
        if tile.is_structure:
            if tile.animal is None:
                # Empty structure: place a held matching animal.
                for a in ANIMALS:
                    if ANIMAL_STRUCTURE[a] == tile.kind and held.get(a, 0) > 0:
                        return ["PLACE", a]
                return None
            if tile.yield_units > 0:
                if carrying:
                    return None  # deliver the held animal before banking more
                return ["HARVEST"]
            if tile.fertilizer_available:
                # Collect before feed: fertilizer has a one-per-day window
                # (miss it and it is lost), feeding has a full-day window.
                if carrying:
                    return None
                return ["COLLECT_FERTILIZER"]
            if not tile.fed_today and held.get(WHEAT, 0) > 0:
                if carrying:
                    return None
                return ["FEED"]
            if not tile.cared_today:
                if carrying:
                    return None
                return ["CARE"]
            return None

        # ---- Shed tile: fetch animals / wheat, bank overloaded produce. ----
        if state.is_shed_adjacent(pos):
            # Never DROP a carried animal; deliver it to its structure first.
            if sum(held.values()) > DROP_INVENTORY_THRESHOLD and not carrying:
                return ["DROP"]
            if carrying:
                return None
            pending = livestock.pending_placements(state)
            for a in ANIMALS:
                if held.get(a, 0) == 0 and pending.get(a, 0) > 0:
                    # Only fetch an animal if a home already exists for it and
                    # there aren't more carriers than homes for this type.
                    empty_home = livestock.empty_structures(state).get(
                        ANIMAL_STRUCTURE[a], 0)
                    already_carried = livestock.owned_carried(state).get(a, 0)
                    if empty_home > already_carried:
                        return ["PICKUP", a]
            if held.get(FERTILIZER, 0) == 0 \
                    and economy.fertilizer_demand(state) > 0 \
                    and state.get_shed_count(FERTILIZER) > 0:
                return ["PICKUP", FERTILIZER, 4]
            if held.get(WHEAT, 0) == 0 and livestock.feed_demand(state) > 0 \
                    and state.get_shed_count(WHEAT) > 0:
                return ["PICKUP", WHEAT]
            return None

        # ---- Weed: clear it so the tile can be planted again. ----
        if tile.is_weed:
            if carrying:
                return None
            return ["DIG"]

        # ---- Empty unlocked tile ----
        # Build / plant are handled as tasks so units can be pulled toward
        # higher-value animal work (pickup/place) before seeding tiles.
        if tile.is_empty:
            return None

        return None

    def _nearest_placeable(
        self,
        state: GameState,
        start: Position,
        task_map: Dict[Tuple[int, int], Task],
        claimed: set,
        held: Dict[str, int],
    ) -> Optional[Position]:
        """Nearest unclaimed place target the unit can actually place."""
        width, height = state.width, state.height
        if not (0 <= start[0] < width and 0 <= start[1] < height):
            return None
        visited = {start}
        queue = deque([start])
        while queue:
            pos = queue.popleft()
            if pos in task_map and pos not in claimed:
                item = task_map[pos].item
                if item is not None and held.get(item, 0) > 0:
                    return pos
            for next_pos, _ in get_adjacent_positions(pos):
                if not (0 <= next_pos[0] < width and 0 <= next_pos[1] < height):
                    continue
                if next_pos in visited:
                    continue
                visited.add(next_pos)
                queue.append(next_pos)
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
            t = task.action_type
            if t == "PLANT":
                return ["PLANT", task.crop]
            if t == "WATER":
                return ["WATER"]
            if t == "HARVEST":
                return ["HARVEST"]
            if t == "FEED":
                return ["FEED"]
            if t == "CARE":
                return ["CARE"]
            if t == "COLLECT_FERTILIZER":
                return ["COLLECT_FERTILIZER"]
            if t == "FERTILIZE":
                return ["FERTILIZE"]
            if t == "PICKUP":
                return ["PICKUP", task.item] if task.item else ["PASS"]
            if t == "PLACE":
                return ["PLACE", task.item] if task.item else ["PLACE"]
            if t == "BUILD_COOP":
                return ["BUILD_COOP"]
            if t == "BUILD_PASTURE":
                return ["BUILD_PASTURE"]
            if t == "DIG":
                return ["DIG"]
            if t == "DROP":
                return ["DROP"]
            return ["PASS"]
        direction = next_move_direction(state, pos, target)
        return [direction] if direction else ["PASS"]


# Global instance
evaluator = ActionEvaluator()
