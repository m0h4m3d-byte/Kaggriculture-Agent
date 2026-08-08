"""
opportunity.py - Opportunity engine: enumerate every profitable task available
this turn, grouped by priority:

  water   -> plants that must be watered today (survival-critical)
  harvest -> plants with ready yield
  plant   -> empty unlocked tiles to seed (if under capacity and affordable)
  drop    -> shed trips when a unit is overloaded
"""

from typing import Dict, Tuple

from gamestate import GameState
from task import Task, TaskPriority
from economy import economy

# How many plant targets to advertise in one turn (bounded by seeds on hand).
PLANT_TASK_LIMIT = 8
# A unit this loaded should head to the shed to bank its produce.
DROP_INVENTORY_THRESHOLD = 25


class OpportunityEngine:
    def build_tasks(self, state: GameState, analyzer) -> Dict[str, Dict[Tuple[int, int], Task]]:
        tasks = {"water": {}, "harvest": {}, "plant": {}, "drop": {}}

        # 1. Harvest: ready plants first (they disappear once picked).
        ready = set()
        for x, y, tile in state.iter_plants():
            if economy.is_ready(state, tile):
                tasks["harvest"][(x, y)] = Task(
                    "HARVEST", target=(x, y), priority=TaskPriority.HIGH)
                ready.add((x, y))

        # 2. Water: every unwatered plant. Skip ones we are about to harvest.
        for x, y, tile in state.iter_plants():
            if (x, y) in ready:
                continue
            if not tile.watered_today:
                tasks["water"][(x, y)] = Task(
                    "WATER", target=(x, y), priority=TaskPriority.CRITICAL)

        # 3. Plant: if the farm still has capacity and we hold seeds.
        if analyzer.should_plant(state):
            crop = economy.plantable_crop(state)
            if crop is not None:
                limit = min(state.seeds.get(crop, 0), PLANT_TASK_LIMIT)
                for x, y, tile in state.iter_empty():
                    if len(tasks["plant"]) >= limit:
                        break
                    tasks["plant"][(x, y)] = Task(
                        "PLANT", target=(x, y), crop=crop, priority=TaskPriority.NORMAL)

        # 4. Drop: overloaded units should bank produce at the shed.
        for inv in state.inventories:
            if sum(inv.values()) > DROP_INVENTORY_THRESHOLD:
                for st in state.shed_tiles:
                    tasks["drop"][st] = Task(
                        "DROP", target=st, priority=TaskPriority.LOW)

        return tasks


# Global instance
opportunity = OpportunityEngine()
