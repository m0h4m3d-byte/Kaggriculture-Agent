"""
opportunity.py - Opportunity engine: enumerate every profitable task available
this turn, grouped by priority:

  water/feed        -> plants/animals that need daily care (survival-critical)
  harvest           -> ready plants
  harvest_animal    -> animals with banked product
  collect           -> animal fertilizer
  care              -> animals to CARE (banks the next-yield bonus)
  fertilize         -> productive strawberry/tomato plants (doubles the
                       next watered production)
  pickup            -> shed trips to fetch wheat, fertilizer, or animals
  place             -> put a held animal into an empty structure
  build             -> build coops/pastures for owned animals
  plant             -> seed empty unlocked tiles (if under capacity)
  drop              -> shed trips when a unit is overloaded
"""

from typing import Dict, List, Tuple

from constants import COW, GOOSE, SHEEP, WHEAT, FERTILIZER, TOMATO, STRAWBERRY
from gamestate import GameState, Position
from task import Task, TaskPriority
from economy import economy
from livestock import livestock
import evaluator
from telemetry import log

# How many plant targets to advertise in one turn (bounded by seeds on hand).
PLANT_TASK_LIMIT = 8
# A unit this loaded should head to the shed to bank its produce.
DROP_INVENTORY_THRESHOLD = 25
# How many build targets to advertise in one turn.
BUILD_TASK_LIMIT = 2


class OpportunityEngine:
    def build_tasks(self, state: GameState, analyzer) -> Dict[str, Dict[Tuple[int, int], Task]]:
        tasks = {
            "water": {}, "feed": {}, "harvest": {}, "harvest_animal": {},
            "collect": {}, "care": {}, "fertilize": {}, "pickup": {}, "place": {},
            "build": {}, "plant": {}, "drop": {},
        }

        # 1. Plants: harvest ready ones first (they disappear once picked).
        ready = set()
        for x, y, tile in state.iter_plants():
            if economy.is_ready(state, tile):
                tasks["harvest"][(x, y)] = Task(
                    "HARVEST", target=(x, y), priority=TaskPriority.HIGH)
                ready.add((x, y))

        # 2. Water: every unwatered plant (skip ones about to be harvested).
        for x, y, tile in state.iter_plants():
            if (x, y) in ready:
                continue
            if not tile.watered_today:
                tasks["water"][(x, y)] = Task(
                    "WATER", target=(x, y), priority=TaskPriority.CRITICAL)

        # 3. Animals: harvest banked product, collect fertilizer, feed, care.
        for x, y, tile in state.iter_animals():
            if tile.yield_units > 0:
                tasks["harvest_animal"][(x, y)] = Task(
                    "HARVEST", target=(x, y), priority=TaskPriority.HIGH)
            elif tile.fertilizer_available:
                tasks["collect"][(x, y)] = Task(
                    "COLLECT_FERTILIZER", target=(x, y), priority=TaskPriority.NORMAL)
            if not tile.fed_today:
                tasks["feed"][(x, y)] = Task(
                    "FEED", target=(x, y), priority=TaskPriority.CRITICAL)
            if not tile.cared_today:
                tasks["care"][(x, y)] = Task(
                    "CARE", target=(x, y), priority=TaskPriority.NORMAL)

        # 4. Fertilize: productive strawberry/tomato plants (doubles the next
        #    watered production). Only advertised while fertilizer is actually
        #    held somewhere (shed or carried), so units never wander fruitless.
        fert_held = (state.get_shed_count(FERTILIZER) > 0 or any(
            inv.get(FERTILIZER, 0) > 0 for inv in state.inventories))
        if evaluator.FERTILIZE_ENABLED and fert_held:
            for x, y, tile in state.iter_plants():
                if economy.fertilize_eligible(state, tile):
                    tasks["fertilize"][(x, y)] = Task(
                        "FERTILIZE", target=(x, y), priority=TaskPriority.NORMAL)

        # 5. Place: every empty structure advertises a slot so any unit
        #    carrying the matching animal (or one still in the shed) can
        #    deliver it. The item must not depend on shed-only state, or a
        #    carrier whose animal left the shed would be stranded forever.
        avail = livestock.available_to_place(state)
        for x, y, tile in state.iter_tiles():
            if tile.is_structure and tile.animal is None:
                item = self._structure_item(tile.kind, avail)
                if item is not None:
                    tasks["place"][(x, y)] = Task(
                        "PLACE", target=(x, y), item=item,
                        priority=TaskPriority.NORMAL)

        # 6. Pickup: shed trips when something must be fetched. Animal pickups
        #    are capped by the number of empty homes so units never wander to
        #    the shed and get stranded holding an animal with nowhere to put it.
        empty_homes = sum(livestock.empty_structures(state).values())
        need_feed_wheat = (livestock.feed_demand(state) > 0
                           and state.get_shed_count(WHEAT) > 0)
        need_fert = (fert_held and economy.fertilizer_demand(state) > 0)
        need_pickup = bool(avail) or need_feed_wheat or need_fert
        if need_pickup:
            pickup_budget = empty_homes + (1 if need_feed_wheat else 0) \
                + (1 if need_fert else 0)
            for st in self._unlocked_shed_tiles(state):
                if len(tasks["pickup"]) >= pickup_budget:
                    break
                tasks["pickup"][st] = Task(
                    "PICKUP", target=st, priority=TaskPriority.HIGH)

        # 7. Build: empty tiles for the next needed structure.
        structure = analyzer.needed_structure(state)
        if structure is not None:
            for x, y, tile in state.iter_empty():
                if len(tasks["build"]) >= BUILD_TASK_LIMIT:
                    break
                tasks["build"][(x, y)] = Task(
                    "BUILD_" + structure, target=(x, y),
                    priority=TaskPriority.NORMAL)

        # 8. Plant: if the farm still has capacity and we hold seeds.
        if analyzer.should_plant(state):
            crop = economy.plantable_crop(state)
            if crop is not None:
                limit = min(state.seeds.get(crop, 0), PLANT_TASK_LIMIT)
                for x, y, tile in state.iter_empty():
                    if len(tasks["plant"]) >= limit:
                        break
                    tasks["plant"][(x, y)] = Task(
                        "PLANT", target=(x, y), crop=crop, priority=TaskPriority.NORMAL)

        # 9. Drop: overloaded units should bank produce at the shed.
        for inv in state.inventories:
            if sum(inv.values()) > DROP_INVENTORY_THRESHOLD:
                for st in self._unlocked_shed_tiles(state):
                    tasks["drop"][st] = Task(
                        "DROP", target=st, priority=TaskPriority.LOW)

        log({
            "evt": "opportunities",
            "player": state.player,
            "day": state.day, "hour": state.hour, "step": state.step,
            "groups": {
                key: {
                    "count": len(ts),
                    "targets": [[x, y] for (x, y) in ts.keys()],
                    "items": list({(t.action_type, t.item, t.crop, t.priority.name)
                                   for t in ts.values()}),
                }
                for key, ts in tasks.items()
            },
        })

        return tasks

    def _unlocked_shed_tiles(self, state) -> List[Position]:
        """Only shed-adjacent tiles in unlocked quadrants accept PICKUP/DROP."""
        return [st for st in state.shed_tiles
                if not state.get_tile(*st).is_locked]

    def _structure_item(self, kind: str, pending: Dict[str, int]) -> str:
        """Which animal to place into this empty structure."""
        if kind == "COOP":
            return GOOSE if pending.get(GOOSE, 0) > 0 else None
        if kind == "PASTURE":
            for animal in (COW, SHEEP):
                if pending.get(animal, 0) > 0:
                    return animal
        return None


# Global instance
opportunity = OpportunityEngine()
