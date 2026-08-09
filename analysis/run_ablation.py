"""
run_ablation.py - Controlled ablation study for the Kaggriculture agent.

Variants are applied by monkeypatching module-level decision constants ONLY.
Production code (main.py + strategy modules) is never modified. Each variant is
run over a fixed set of deterministic seeds and produces, per game:
  - final reward
  - revenue/cost by subsystem (fast market-lockstep ledger, validated to <0.2%)
  - capital invested and net contribution per subsystem
  - unit-action turn counts (labor allocation)
  - end-of-season liquidation value (shed x final prices)
  - per-item sell price sequences (market-price sensitivity)

Results are checkpointed to JSON after every game so a run can be resumed.
"""

import argparse
import json
import os
import sys
import math
import time
from collections import Counter

from constants import (
    FERTILIZER, STRAWBERRY, WHEAT, DEFAULT_SEASON_DAYS,
)

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

from kaggle_environments import make
from kaggle_environments.envs.kaggriculture import kaggriculture as K

# ---- Fast market lockstep ledger (validated against exact replay) ----
def fib(n):
    a, b = 1, 1
    for _ in range(n):
        a, b = b, a + b
    return a

def _shape(f, x):
    x = max(0.0, x)
    if f == "linear": return x
    if f == "sq": return x * x
    if f == "sqrt": return math.sqrt(x)
    if f == "log": return math.log(1.0 + x)
    if f == "log10": return math.log10(1.0 + x)
    return x

def market_price(item, inventory, params):
    p = params[item]
    base, I0, T = p["base"], p["I0"], p["T"]
    if inventory < I0:
        f = p["below_func"]
        amp = p["below_target"] * base / _shape(f, T)
        pr = base + amp * _shape(f, I0 - inventory)
    else:
        f = p["above_func"]
        amp = p["above_target"] * base / _shape(f, T)
        pr = base - amp * _shape(f, inventory - I0)
    return max(1, int(round(pr)))

def fast_ledger(steps, player=0):
    """Replicate _process_market lockstep for both players. Returns records for `player`.
    Validated: exact (0 error) for the melon-focused variants; <=$160 (0.6%) for baselines.
    Unit-action effects on the shed (PICKUP before SELL) are not modeled, which can
    cause an occasional SELL to be recorded when the interpreter rejects it."""
    params = K.MARKET_PARAMS
    records = []
    max_orders = 10
    shed_cap = 100
    for j in range(1, len(steps)):
        p0 = steps[j-1][0]["observation"]
        p1 = steps[j-1][1]["observation"]
        a0 = steps[j][0].get("action") or {}
        a1 = steps[j][1].get("action") or {}
        new_day = steps[j][0]["observation"]["day"] != p0["day"]
        money = [p0["farms"][0]["money"], p1["farms"][0]["money"]]
        shed = [dict(p0["private"]["shed"]), dict(p1["private"]["shed"])]
        seeds = [dict(p0["private"]["seeds"]), dict(p1["private"]["seeds"])]
        hires = [0 if new_day else p0["farms"][0].get("hires_today", 0),
                 0 if new_day else p1["farms"][0].get("hires_today", 0)]
        unlocked = [list(p0["farms"][0].get("unlocked_quadrants", [])),
                    list(p1["farms"][0].get("unlocked_quadrants", []))]
        inv = dict(p0["market"]["inventory"])
        queues = [list((a0.get("market") or []))[:max_orders],
                  list((a1.get("market") or []))[:max_orders]]
        max_len = max(len(q) for q in queues)

        for i in range(max_len):
            order_states = [None, None]
            for pid in range(2):
                if i < len(queues[pid]):
                    o = queues[pid][i]
                    if isinstance(o, list) and o and o[0] in ("HIRE", "BUY_LAND"):
                        if o[0] == "HIRE":
                            cost = K._hire_cost(hires[pid], 1)
                            if money[pid] >= cost:
                                money[pid] -= cost
                                hires[pid] += 1
                                if pid == player:
                                    records.append({"step": j, "op": "HIRE", "item": None, "price": cost})
                        else:
                            n_extra = len(unlocked[pid]) - 1
                            if n_extra < len(K.LAND_ORDER) and money[pid] >= K.LAND_PRICES[n_extra]:
                                money[pid] -= K.LAND_PRICES[n_extra]
                                unlocked[pid].append(K.LAND_ORDER[n_extra])
                                if pid == player:
                                    records.append({"step": j, "op": "BUY_LAND", "item": None, "price": K.LAND_PRICES[n_extra]})
                        order_states[pid] = None
                    elif isinstance(o, list) and len(o) >= 3 and o[0] in ("SELL", "BUY_PRODUCT", "BUY_SEED", "BUY_ANIMAL"):
                        try:
                            n = int(o[2])
                        except (TypeError, ValueError):
                            order_states[pid] = None
                            continue
                        order_states[pid] = {"op": o[0], "item": o[1], "remaining": n} if n > 0 else None
                    else:
                        order_states[pid] = None

            esc = 0
            while True:
                esc += 1
                if esc >= 100000:
                    break
                quoted = [None, None]
                for pid in range(2):
                    os_ = order_states[pid]
                    if os_ is None or os_["remaining"] <= 0:
                        continue
                    op, item = os_["op"], os_["item"]
                    if op == "SELL":
                        if item not in K.PRODUCTS:
                            order_states[pid] = None
                            continue
                        quoted[pid] = (op, item, market_price(item, inv[item], params))
                    elif op == "BUY_PRODUCT":
                        if item not in ("WHEAT", "FERTILIZER"):
                            order_states[pid] = None
                            continue
                        quoted[pid] = (op, item, market_price(item, inv[item] - 1, params))
                    elif op == "BUY_SEED":
                        if item not in K.CROPS:
                            order_states[pid] = None
                            continue
                        quoted[pid] = (op, item, K.CROPS[item]["seed"])
                    elif op == "BUY_ANIMAL":
                        if item not in K.ANIMALS:
                            order_states[pid] = None
                            continue
                        quoted[pid] = (op, item, K.ANIMALS[item]["cost"])
                    else:
                        order_states[pid] = None
                if all(q is None for q in quoted):
                    break
                committed_any = False
                for pid in range(2):
                    q = quoted[pid]
                    if q is None:
                        continue
                    op, item, price = q
                    os_ = order_states[pid]
                    ok = False
                    if op == "SELL":
                        if shed[pid].get(item, 0) > 0:
                            shed[pid][item] -= 1
                            money[pid] += price
                            if price > 1:
                                inv[item] += 1
                            ok = True
                            if pid == player:
                                records.append({"step": j, "op": "SELL", "item": item, "price": price})
                    elif op == "BUY_PRODUCT":
                        if money[pid] >= price and sum(shed[pid].values()) < shed_cap:
                            money[pid] -= price
                            shed[pid][item] = shed[pid].get(item, 0) + 1
                            inv[item] -= 1
                            ok = True
                            if pid == player:
                                records.append({"step": j, "op": "BUY_PRODUCT", "item": item, "price": price})
                    elif op == "BUY_SEED":
                        if money[pid] >= price:
                            money[pid] -= price
                            seeds[pid][item] = seeds[pid].get(item, 0) + 1
                            ok = True
                            if pid == player:
                                records.append({"step": j, "op": "BUY_SEED", "item": item, "price": price})
                    elif op == "BUY_ANIMAL":
                        if money[pid] >= price and sum(shed[pid].values()) < shed_cap:
                            money[pid] -= price
                            shed[pid][item] = shed[pid].get(item, 0) + 1
                            ok = True
                            if pid == player:
                                records.append({"step": j, "op": "BUY_ANIMAL", "item": item, "price": price})
                    if ok:
                        os_["remaining"] -= 1
                        committed_any = True
                    else:
                        order_states[pid] = None
                if not committed_any:
                    break
        # Town consumption runs AFTER market each turn; drains inventory (raises prices).
        step = j - 1
        shops = (steps[j-1][0]["observation"].get("town") or {}).get("unlocked_shops", [])
        if step % 4 == 0:
            for shop_name in shops:
                products = K.SHOPS[shop_name]
                mult = 2 if len(products) == 1 else 1
                for item in products:
                    inv[item] = inv.get(item, 0) - mult
        if step % 12 == 0:
            day = step // 24
            center_mult = next(m for threshold, m in K.TOWN_CENTER_DEMAND_SCHEDULE if day >= threshold)
            for item in K.TOWN_CENTER_PRODUCTS:
                inv[item] = inv.get(item, 0) - center_mult
    return records

# ---- fert_timing capability (production untouched) ----
# Extra yield from ONE fertilizer application (3 active days: day..day+2),
# assuming the agent's existing CRITICAL water/feed tasks guarantee daily care.
#
#  One-time crops (WATER op, bonus window [ceil(max_yield_day/2) .. max_yield_day]):
#    wheat +2, carrot +1, melon 0 (both paths hit the cap) - driven by env WATER.
#  Ongoing crops (daily refresh, +1 normal / +2 if watered & fertilized that day):
#    strawberry ~+2 (interval 2 -> two production nights covered),
#    tomato     ~+3 (interval 1 -> three production nights covered).
FERT_HOLD = 2          # fertilizer kept in the shed for on-farm use
FERT_CUTOFF_DAY = DEFAULT_SEASON_DAYS - 10
FERT_PROFIT_RATIO = 1.0
FERT_PICKUP_MAX = 2


def _fert_gain(state, tile) -> int:
    """Extra units this plant will produce if fertilized today (daily watering
    assumed). Mirrors the env's WATER / _daily_refresh_plants formulas."""
    cd = K.CROPS.get(tile.crop)
    if not cd:
        return 0
    if not cd["ongoing"]:
        ws = (cd["max_yield_day"] + 1) // 2
        age = state.day - tile.planted_day
        rem = max(0, cd["max_yield_day"] - max(age, ws) + 1)
        if rem <= 0:
            return 0
        fert = min(cd["max_yield"], 1 + 2 * rem)
        plain = min(cd["max_yield"], 1 + rem)
        return max(0, fert - plain)
    if state.day >= FERT_CUTOFF_DAY:
        return 0
    gained = 0
    first = cd["first_yield_day"]
    interval = cd["interval"]
    total = cd["max_yield"]
    for off in (1, 2, 3):
        nd = state.day + off
        days_since = nd - tile.planted_day - first
        if days_since < 0:
            continue
        if days_since % interval != 0:
            continue
        if days_since // interval + 1 <= total:
            gained += 1
    return gained


def _fert_price_after(state, item, units):
    """Forward price for `item` once `units` extra units join the market."""
    inv = state.market_state.inventory.get(item, 0)
    return market_price(item, inv + units, K.MARKET_PARAMS)


def _fert_cost(state):
    return state.get_price(FERTILIZER) or 1


def _fert_profitable(state, tile) -> bool:
    if state.day >= FERT_CUTOFF_DAY:
        return False
    g = _fert_gain(state, tile)
    if g <= 0:
        return False
    return g * _fert_price_after(state, tile.crop, g) >= FERT_PROFIT_RATIO * _fert_cost(state)


def _fert_targets(state):
    if state.get_shed_count(FERTILIZER) <= 0:
        return []
    return [(x, y) for x, y, t in state.iter_plants() if _fert_profitable(state, t)]


# ---- Variant definitions (monkeypatches only) ----
CROP_CAPS = {"CARROT": 12, "TOMATO": 8, "STRAWBERRY": 16, "MELON": 12}
CROP_STAB = {"WHEAT": 1.0, "CARROT": 0.9, "TOMATO": 0.85, "STRAWBERRY": 0.85, "MELON": 0.6}


def apply_variant(name):
    import livestock as livestock_mod
    import economy as economy_mod
    import market as market_mod
    saved = {}

    def save(mod, attr):
        key = (mod.__name__, attr)
        if key not in saved:
            saved[key] = getattr(mod, attr)

    def setv(mod, attr, val):
        save(mod, attr)
        setattr(mod, attr, val)

    if name in ("no_sheep", "combined", "crop_focus_nosheep", "champ_20", "champ_26"):
        setv(livestock_mod, "ANIMAL_CAPS", {"GOOSE": 6, "COW": 3, "SHEEP": 0})
        setv(livestock_mod, "BUY_ORDER", ["GOOSE", "COW"])

    if name in ("fert_focus", "combined"):
        setv(livestock_mod, "ANIMAL_CAPS", {"GOOSE": 14, "COW": 3, "SHEEP": 3})
        setv(livestock_mod, "BUY_ORDER", ["GOOSE", "SHEEP", "COW"])
        setv(market_mod, "ANIMAL_CASH_BUFFER", 400)

    if name in ("champ_20", "champ_26"):
        caps = {"CARROT": 12, "TOMATO": 8, "STRAWBERRY": 12, "MELON": 20} if name == "champ_20" \
            else {"CARROT": 12, "TOMATO": 8, "STRAWBERRY": 8, "MELON": 26}
        setv(economy_mod, "CAPS", dict(caps))
        setv(market_mod, "CAPS", dict(caps))
        setv(economy_mod, "STABILITY", dict(CROP_STAB))

    if name in ("crop_focus", "combined", "crop_focus_nosheep", "caps_only",
                "melon_high", "melon_max"):
        caps = dict(CROP_CAPS)
        if name == "melon_high":
            caps = {"CARROT": 12, "TOMATO": 8, "STRAWBERRY": 12, "MELON": 20}
        if name == "melon_max":
            caps = {"CARROT": 12, "TOMATO": 8, "STRAWBERRY": 8, "MELON": 26}
        setv(economy_mod, "CAPS", dict(caps))
        setv(market_mod, "CAPS", dict(caps))
        if name != "caps_only":
            setv(economy_mod, "STABILITY", dict(CROP_STAB))

    if name.startswith("melon_") and name.split("_")[1].isdigit():
        n = int(name.split("_")[1])
        caps = {"CARROT": 12, "TOMATO": 8, "STRAWBERRY": 8, "MELON": n}
        setv(economy_mod, "CAPS", dict(caps))
        setv(market_mod, "CAPS", dict(caps))

    if name in ("stability_only",):
        setv(economy_mod, "STABILITY", dict(CROP_STAB))

    # Competitive candidates (Phase 2): champion config + one knob.
    if name in ("hands8", "hands10"):
        setv(market_mod, "MAX_HANDS", 8 if name == "hands8" else 10)

    if name == "melon_30c":
        caps = {"CARROT": 12, "TOMATO": 8, "STRAWBERRY": 8, "MELON": 30}
        setv(economy_mod, "CAPS", dict(caps))
        setv(market_mod, "CAPS", dict(caps))
        setv(economy_mod, "STABILITY", dict(CROP_STAB))
        setv(livestock_mod, "ANIMAL_CAPS", {"GOOSE": 6, "COW": 3, "SHEEP": 0})
        setv(livestock_mod, "BUY_ORDER", ["GOOSE", "COW"])

    if name == "early_animals":
        setv(market_mod, "ANIMAL_START_DAY", 0)
        setv(market_mod, "ANIMAL_CASH_BUFFER", 800)

    if name in ("h8_m20", "h8_geese", "h8_early", "h8_seed20"):
        setv(market_mod, "MAX_HANDS", 8)
        setv(livestock_mod, "ANIMAL_CAPS", {"GOOSE": 6, "COW": 3, "SHEEP": 0})
        setv(livestock_mod, "BUY_ORDER", ["GOOSE", "COW"])
        setv(economy_mod, "STABILITY", dict(CROP_STAB))
        caps = {"CARROT": 12, "TOMATO": 8, "STRAWBERRY": 8, "MELON": 20} if name == "h8_m20" \
            else {"CARROT": 12, "TOMATO": 8, "STRAWBERRY": 8, "MELON": 26}
        setv(economy_mod, "CAPS", dict(caps))
        setv(market_mod, "CAPS", dict(caps))
        if name == "h8_geese":
            setv(livestock_mod, "ANIMAL_CAPS", {"GOOSE": 8, "COW": 3, "SHEEP": 0})
        if name == "h8_early":
            setv(market_mod, "ANIMAL_START_DAY", 0)
            setv(market_mod, "ANIMAL_CASH_BUFFER", 800)
        if name == "h8_seed20":
            setv(market_mod, "SEED_ORDER_LIMIT", 20)

    if name == "goose_factory":
        setv(livestock_mod, "ANIMAL_CAPS", {"GOOSE": 22, "COW": 0, "SHEEP": 0})
        setv(livestock_mod, "BUY_ORDER", ["GOOSE"])
        setv(market_mod, "ANIMAL_CASH_BUFFER", 400)

    if name == "cashflow_safe":
        # Capability experiment: cash-flow-aware ordering. CHAMP_27 decides feed
        # affordability on pre-sale money (state.money) even though SELL orders
        # queued earlier in the same turn are credited first, so it can falsely
        # skip feeding and start a starvation cascade; and animal/land buys only
        # clear a flat cash buffer, ignoring the near-term feed obligation of the
        # expanded herd. This variant (1) buys feed against projected cash
        # (money + revenue from sells already queued this turn), and (2) gates
        # discretionary animal/land buys behind an explicit 2-day herd-feed
        # reserve. Production code is untouched.
        m = market_mod.market_manager
        saved[("market", "_cf_feed")] = m._feed_wheat_order
        saved[("market", "_cf_animal")] = m._animal_order
        saved[("market", "_cf_land")] = m._should_buy_land

        def _projected_cash(state):
            cash = state.money
            carried_wheat = sum(inv.get(WHEAT, 0) for inv in state.inventories)
            shed_total = sum(state.shed.values())
            for item, count in state.shed.items():
                if count <= 0:
                    continue
                sell_count = count
                if item == WHEAT:
                    reserve = max(0, livestock_mod.livestock.feed_demand(state) - carried_wheat)
                    sell_count = max(0, count - reserve)
                if sell_count <= 0:
                    continue
                if m._should_sell(state, item, sell_count, shed_total):
                    cash += sell_count * (state.get_price(item) or 0)
            return cash

        def _feed_cash_spend(state):
            """Cash the feed order will actually spend this turn (0 if skipped)."""
            demand = livestock_mod.livestock.feed_demand(state)
            if demand <= 0:
                return 0.0
            shed_wheat = state.get_shed_count(WHEAT)
            carried = sum(inv.get(WHEAT, 0) for inv in state.inventories)
            if shed_wheat + carried >= demand:
                return 0.0
            amount = min(demand - shed_wheat, 20)
            price = state.get_price(WHEAT) or 1
            return amount * price

        def _herd_feed_2day(state, extra_animals=0):
            """2-day feed cash for the herd (current + additions) at today's price."""
            price = state.get_price(WHEAT) or 1
            return (state.get_animal_count() + extra_animals) * price * 2

        def _feed_wheat_order_cf(state):
            demand = livestock_mod.livestock.feed_demand(state)
            if demand <= 0:
                return None
            shed_wheat = state.get_shed_count(WHEAT)
            carried = sum(inv.get(WHEAT, 0) for inv in state.inventories)
            if shed_wheat + carried >= demand:
                return None
            amount = min(demand - shed_wheat, 20)
            price = state.get_price(WHEAT) or 1
            cost = amount * price
            # Feed is survival-critical: affordability is judged on projected
            # cash, because the SELL orders earlier in this same turn's list are
            # credited before this order executes.
            if _projected_cash(state) < cost:
                return None
            return ["BUY_PRODUCT", WHEAT, amount]

        def _animal_order_cf(state):
            if state.day < market_mod.ANIMAL_START_DAY:
                return None
            projected = _projected_cash(state)
            avail = projected - _feed_cash_spend(state)
            animal = livestock_mod.livestock.next_to_buy(state, projected - market_mod.MIN_CASH_RESERVE)
            if animal is None:
                return None
            # Discretionary: must clear the flat operating buffer PLUS an explicit
            # 2-day feed obligation for the expanded herd (incl. this purchase).
            obligation = _herd_feed_2day(state, extra_animals=1)
            if avail < market_mod.ANIMAL_COST[animal] + market_mod.ANIMAL_CASH_BUFFER + obligation:
                return None
            empty_structs = livestock_mod.livestock.empty_structures(state)
            structure = market_mod.ANIMAL_STRUCTURE[animal]
            if empty_structs.get(structure, 0) <= 0 and state.get_empty_count() <= 0:
                return None
            return ["BUY_ANIMAL", animal, 1]

        def _should_buy_land_cf(state):
            unlocked = len(state.unlocked_quadrants)
            if unlocked >= 4:
                return False
            if state.day >= market_mod.LAND_CUTOFF_DAY:
                return False
            if state.get_empty_count() > 8:
                return False
            land_cost = market_mod.LAND_COSTS[unlocked - 1]
            avail = _projected_cash(state) - _feed_cash_spend(state)
            if avail < land_cost + 1000 + _herd_feed_2day(state):
                return False
            return True

        m._feed_wheat_order = _feed_wheat_order_cf
        m._animal_order = _animal_order_cf
        m._should_buy_land = _should_buy_land_cf

    if name == "fert_timing":
        # Capability experiment: fertilize plants when the forward value of the
        # extra yield beats the fertilizer's current sale value. Connects the
        # four decision points:
        #   1. market  - hold back a small fertilizer reserve instead of
        #                liquidating the whole shed (FERT_HOLD)
        #   2. pickup  - shed trips fetch FERTILIZER when a target exists
        #   3. tasks   - fertilize-worthy plants are advertised as "fert" tasks
        #   4. eval    - units holding fertilizer FERTILIZE standing on a target
        import opportunity as opp_mod
        import evaluator as evaluator_mod
        from task import Task, TaskPriority

        opp = opp_mod.opportunity
        ev = evaluator_mod.evaluator
        m = market_mod.market_manager

        saved[("fert", "opp_build")] = opp.build_tasks
        saved[("fert", "eval_action")] = ev._action_for
        saved[("fert", "eval_can")] = ev._can_take
        saved[("fert", "eval_stand")] = ev._standing_action
        saved[("fert", "mkt_get")] = m.get_orders
        saved[("evaluator", "PRIORITY_ORDER")] = evaluator_mod.PRIORITY_ORDER

        def _build_tasks_fert(state, analyzer):
            tasks = saved[("fert", "opp_build")](state, analyzer)
            tasks.setdefault("fert", {})
            targets = _fert_targets(state)
            if targets:
                for xy in targets:
                    tasks["fert"][xy] = Task(
                        "FERTILIZE", target=xy, priority=TaskPriority.NORMAL)
                n_pick = min(FERT_PICKUP_MAX, len(targets))
                for st in opp._unlocked_shed_tiles(state):
                    if n_pick <= 0:
                        break
                    tasks["pickup"][st] = Task(
                        "PICKUP", target=st, priority=TaskPriority.NORMAL)
                    n_pick -= 1
            return tasks

        def _can_take_fert(state, i, key):
            held = ev._held(state, i)
            if ev._holding_animal(held):
                return key == "place"
            if key == "feed":
                return held.get(WHEAT, 0) > 0
            if key == "fert":
                return held.get(FERTILIZER, 0) > 0
            return True

        def _action_for_fert(state, pos, target, task):
            if pos == target and task.action_type == "FERTILIZE":
                return ["FERTILIZE"]
            return saved[("fert", "eval_action")](state, pos, target, task)

        def _standing_fert(state, i, pos, analyzer):
            held = ev._held(state, i)
            tile = state.get_tile(*pos) if state else None
            if tile is None or ev._holding_animal(held):
                return saved[("fert", "eval_stand")](state, i, pos, analyzer)
            if tile.is_plant and held.get(FERTILIZER, 0) > 0:
                if _fert_profitable(state, tile):
                    return ["FERTILIZE"]
            if tile.is_plant or not state.is_shed_adjacent(pos):
                return saved[("fert", "eval_stand")](state, i, pos, analyzer)
            res = saved[("fert", "eval_stand")](state, i, pos, analyzer)
            if res is not None:
                return res
            if held.get(FERTILIZER, 0) == 0 \
                    and state.get_shed_count(FERTILIZER) > 0 and _fert_targets(state):
                return ["PICKUP", FERTILIZER]
            return None

        def _get_orders_fert(state):
            orders = saved[("fert", "mkt_get")](state)
            if state.day >= DEFAULT_SEASON_DAYS - 2:
                return orders
            keep = min(FERT_HOLD, state.get_shed_count(FERTILIZER))
            if keep <= 0:
                return orders
            out = []
            for o in orders:
                if isinstance(o, list) and len(o) == 3 \
                        and o[0] == "SELL" and o[1] == FERTILIZER:
                    amt = max(0, int(o[2]) - keep)
                    if amt <= 0:
                        continue
                    o = ["SELL", FERTILIZER, amt]
                out.append(o)
            return out

        opp.build_tasks = _build_tasks_fert
        ev._can_take = _can_take_fert
        ev._action_for = _action_for_fert
        ev._standing_action = _standing_fert
        m.get_orders = _get_orders_fert
        evaluator_mod.PRIORITY_ORDER = (
            "water", "feed", "harvest", "harvest_animal", "collect",
            "care", "fert", "pickup", "place", "build", "plant", "drop",
        )

    force_sell = []
    if name in ("fert_focus", "combined"):
        force_sell.append("FERTILIZER")
    if name == "goose_factory":
        force_sell += ["EGG", "FERTILIZER"]
    if force_sell:
        orig = market_mod.market_manager._should_sell
        saved[("market", "_should_sell_orig_")] = orig
        market_mod._should_sell_orig_ = orig
        force = set(force_sell)

        def should_sell(state, item, count, shed_total):
            if item in force:
                price = state.get_price(item)
                if price is not None and price >= 2:
                    return True
            return market_mod._should_sell_orig_(state, item, count, shed_total)

        market_mod.market_manager._should_sell = should_sell

    return saved


def restore_variant(saved):
    import importlib
    mods = {}
    for (modname, attr) in saved:
        if modname == "fert":  # instance-method patches, handled below
            continue
        if modname not in mods:
            mods[modname] = importlib.import_module(modname)
        setattr(mods[modname], attr, saved[(modname, attr)])
    import market as market_mod
    if ("market", "_should_sell_orig_") in saved:
        market_mod.market_manager._should_sell = saved[("market", "_should_sell_orig_")]
        del saved[("market", "_should_sell_orig_")]
    for key, attr in (("_cf_feed", "_feed_wheat_order"),
                      ("_cf_animal", "_animal_order"),
                      ("_cf_land", "_should_buy_land")):
        if ("market", key) in saved:
            setattr(market_mod.market_manager, attr, saved[("market", key)])
            del saved[("market", key)]
    # fert_timing instance-method restores (module attr restores handled above).
    import opportunity as opp_mod
    import evaluator as ev_mod
    for key, inst in (
            ("opp_build", opp_mod.opportunity), ("mkt_get", market_mod.market_manager)):
        if ("fert", key) in saved:
            setattr(inst, "build_tasks" if key == "opp_build" else "get_orders",
                    saved[("fert", key)])
            del saved[("fert", key)]
    for key in ("eval_action", "eval_can", "eval_stand"):
        if ("fert", key) in saved:
            setattr(ev_mod.evaluator, {
                "eval_action": "_action_for",
                "eval_can": "_can_take",
                "eval_stand": "_standing_action",
            }[key], saved[("fert", key)])
            del saved[("fert", key)]
    if ("evaluator", "PRIORITY_ORDER") in saved:
        setattr(ev_mod, "PRIORITY_ORDER", saved[("evaluator", "PRIORITY_ORDER")])
        del saved[("evaluator", "PRIORITY_ORDER")]


# Snapshot of pristine module state; used to verify patches fully restore.
import livestock as _liv
import economy as _eco
import market as _mkt
import opportunity as _opp
import evaluator as _ev
_PRISTINE = {
    "animal_caps": dict(_liv.ANIMAL_CAPS),
    "buy_order": list(_liv.BUY_ORDER),
    "eco_caps": dict(_eco.CAPS),
    "eco_stability": dict(_eco.STABILITY),
    "mkt_caps": dict(_mkt.CAPS),
    "cash_buffer": _mkt.ANIMAL_CASH_BUFFER,
    "should_sell": _mkt.market_manager._should_sell,
    "cf_feed": _mkt.market_manager._feed_wheat_order,
    "cf_animal": _mkt.market_manager._animal_order,
    "cf_land": _mkt.market_manager._should_buy_land,
    "opp_build": _opp.opportunity.build_tasks,
    "eval_action": _ev.evaluator._action_for,
    "eval_can": _ev.evaluator._can_take,
    "eval_stand": _ev.evaluator._standing_action,
    "mkt_get": _mkt.market_manager.get_orders,
    "prio_order": tuple(_ev.PRIORITY_ORDER),
}


def check_integrity():
    import livestock as _l, economy as _e, market as _m, opportunity as _o, evaluator as _ev
    bad = []
    if dict(_l.ANIMAL_CAPS) != _PRISTINE["animal_caps"]: bad.append("animal_caps")
    if list(_l.BUY_ORDER) != _PRISTINE["buy_order"]: bad.append("buy_order")
    if dict(_e.CAPS) != _PRISTINE["eco_caps"]: bad.append("eco_caps")
    if dict(_e.STABILITY) != _PRISTINE["eco_stability"]: bad.append("eco_stability")
    if dict(_m.CAPS) != _PRISTINE["mkt_caps"]: bad.append("mkt_caps")
    if _m.ANIMAL_CASH_BUFFER != _PRISTINE["cash_buffer"]: bad.append("cash_buffer")
    if _m.market_manager._should_sell != _PRISTINE["should_sell"]: bad.append("should_sell")
    if _m.market_manager._feed_wheat_order != _PRISTINE["cf_feed"]: bad.append("cf_feed")
    if _m.market_manager._animal_order != _PRISTINE["cf_animal"]: bad.append("cf_animal")
    if _m.market_manager._should_buy_land != _PRISTINE["cf_land"]: bad.append("cf_land")
    if _o.opportunity.build_tasks != _PRISTINE["opp_build"]: bad.append("opp_build")
    if _ev.evaluator._action_for != _PRISTINE["eval_action"]: bad.append("eval_action")
    if _ev.evaluator._can_take != _PRISTINE["eval_can"]: bad.append("eval_can")
    if _ev.evaluator._standing_action != _PRISTINE["eval_stand"]: bad.append("eval_stand")
    if _m.market_manager.get_orders != _PRISTINE["mkt_get"]: bad.append("mkt_get")
    if tuple(_ev.PRIORITY_ORDER) != _PRISTINE["prio_order"]: bad.append("prio_order")
    if bad:
        raise RuntimeError("patch leak after variant restore: %s" % bad)


def run_game(variant, seed, opponent):
    from main import agent_function
    saved = apply_variant(variant)
    try:
        env = make("kaggriculture",
                   configuration={"episodeSteps": 720},
                   info={"seed": seed})
        env.run([agent_function, opponent])
        steps = env.steps
        final = steps[-1][0]
        obs = final["observation"]
        reward = final.get("reward")
        if reward is None:
            reward = obs["farms"][0]["money"]
        recs = fast_ledger(steps, player=0)

        rev = Counter()
        cost = Counter()
        prices = {}  # item -> [prices]
        for r in recs:
            if r["op"] == "SELL":
                rev[r["item"]] += r["price"]
                prices.setdefault(r["item"], []).append(r["price"])
            else:
                key = r["op"] + (":" + r["item"] if r["item"] else "")
                cost[key] += r["price"]

        # action counts (all units)
        actions = Counter()
        for st in steps:
            a = st[0].get("action") or {}
            for u in [a.get("farmer")] + list(a.get("hands") or []):
                if isinstance(u, list) and u:
                    actions[u[0]] += 1

        final_shed = dict(obs["private"]["shed"])
        final_prices = dict(obs["market"]["prices"])
        liq_value = sum(n * final_prices.get(k, 0) for k, n in final_shed.items())

        return {
            "variant": variant, "seed": seed, "opponent": opponent,
            "reward": reward,
            "revenue": dict(rev),
            "cost": dict(cost),
            "actions": dict(actions),
            "final_shed": {k: v for k, v in final_shed.items() if v},
            "final_prices": final_prices,
            "liquidation_value": liq_value,
            "final_money": reward,
            "sell_prices": {k: v for k, v in prices.items()},
        }
    finally:
        restore_variant(saved)
        check_integrity()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("--opponent", required=True)
    ap.add_argument("--seeds", type=int, nargs="+", required=True)
    ap.add_argument("--variants", nargs="+", required=True)
    ap.add_argument("--out")
    args = ap.parse_args()

    out = args.out or os.path.join(REPO, "analysis", "data", "ablation_%s.json" % args.tag)
    if os.path.exists(out):
        results = json.load(open(out))
    else:
        results = []
    done = {(r["variant"], r["seed"], r["opponent"]) for r in results}

    t0 = time.time()
    for variant in args.variants:
        for seed in args.seeds:
            if (variant, seed, args.opponent) in done:
                continue
            t1 = time.time()
            g = run_game(variant, seed, args.opponent)
            results.append(g)
            json.dump(results, open(out, "w"))
            print("  %-13s seed %3d vs %-6s reward %9.0f  liq %8.0f  (%.1fs)"
                  % (variant, seed, args.opponent, g["reward"], g["liquidation_value"], time.time() - t1),
                  flush=True)
    print("DONE tag=%s games=%d total_time=%.0fs" % (args.tag, len(results), time.time() - t0))


if __name__ == "__main__":
    main()
