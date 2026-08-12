"""
main.py - Kaggriculture agent v3: balanced farm economy.
Animal engine (cows + sheep) with daily feed/care/fertilizer loop,
crops matched to town demand, market-price-aware selling.
"""

CROPS = {
    "WHEAT":      {"seed": 10,  "fy": 2,  "myd": 4,  "max": 6,  "ongoing": False, "interval": 0},
    "CARROT":     {"seed": 20,  "fy": 2,  "myd": 3,  "max": 4,  "ongoing": False, "interval": 0},
    "STRAWBERRY": {"seed": 100, "fy": 10, "myd": 10, "max": 4,  "ongoing": True,  "interval": 2},
    "MELON":      {"seed": 80,  "fy": 10, "myd": 12, "max": 6,  "ongoing": False, "interval": 0},
}

ANIMALS = {
    "COW":   {"cost": 400, "struct": "PASTURE", "product": "MILK"},
    "SHEEP": {"cost": 500, "struct": "PASTURE", "product": "WOOL"},
    "GOOSE": {"cost": 300, "struct": "COOP",    "product": "EGG"},
}

BASE = {"WHEAT": 25, "CARROT": 35, "TOMATO": 60, "STRAWBERRY": 120, "MELON": 250,
        "EGG": 50, "MILK": 160, "WOOL": 200, "FERTILIZER": 100}

SHED_TILES = [(4, 4), (5, 4), (4, 5), (5, 5)]

PASTURE_POS = [(3, 3), (4, 3), (3, 4), (2, 3), (2, 4), (3, 2), (4, 2), (2, 2),
               (1, 3), (1, 4), (2, 1), (3, 1), (1, 2), (0, 3), (1, 1), (0, 2),
               (2, 0), (4, 1), (0, 1), (1, 0), (5, 1), (6, 0), (5, 0), (6, 1),
               (5, 2), (4, 0), (0, 4), (1, 5)]

COOP_POS = [(0, 0)]

PLAN = {"COW": 6, "SHEEP": 12, "GOOSE": 0, "MELON": 12, "STRAWBERRY": 45, "WHEAT": 140}
FEED_RESERVE = 4
FERT_RESERVE = 0
HIRE_TARGET = 12
HIRE_RAMP = 3
RESERVE = 15


class Agent:
    def __init__(self):
        self.reset()

    def reset(self):
        self.day = 0
        self.hour = 0
        self.animals_ordered = {"COW": 0, "SHEEP": 0, "GOOSE": 0}
        self.ordered_today = {}
        self.sold_today = {}
        self.unit_task = {}

    def __call__(self, obs):
        if obs.get("step", 0) == 0:
            self.reset()
        day = obs.get("day", 0)
        self.hour = obs.get("hour", 0)
        if day != self.day:
            self.day = day
            self.ordered_today = {}
            self.sold_today = {}
            self.unit_task = {}
        player = obs["player"]
        me = obs["farms"][player]
        private = obs["private"]
        market = obs["market"]
        money = me["money"]
        prices = market["prices"]
        shed = private["shed"]
        seeds = private["seeds"]
        tiles = me["tiles"]
        units = [list(me["farmer"])] + [list(h) for h in me["hands"]]
        invs = private["inventories"]

        orders = self._market_orders(me, shed, seeds, prices, money, invs)
        jobs = self._collect_jobs(me, tiles, shed, seeds, invs)
        actions = []
        used_jobs = set()
        for u_idx, pos in enumerate(units):
            inv = invs[u_idx] if u_idx < len(invs) else {}
            actions.append(self._unit_action(pos, u_idx, jobs, used_jobs, inv, shed))
        return {"farmer": actions[0], "hands": actions[1:], "market": orders}

    def _animal_counts(self, me, shed):
        animal_tiles = []
        for row in me["tiles"]:
            for t in row:
                if isinstance(t, dict) and "animal" in t:
                    animal_tiles.append(t)
        cows = sum(1 for t in animal_tiles if t["animal"] == "COW")
        sheep = sum(1 for t in animal_tiles if t["animal"] == "SHEEP")
        geese = sum(1 for t in animal_tiles if t["animal"] == "GOOSE")
        return len(animal_tiles), cows, sheep, geese

    def _unplaced_animal(self, invs, shed, animal):
        total = shed.get(animal, 0)
        for inv in invs:
            total += inv.get(animal, 0)
        return total

    def _market_orders(self, me, shed, seeds, prices, money, invs):
        orders = []
        pending = 0
        day = self.day
        animals_now, cows, sheep, geese = self._animal_counts(me, shed)

        def can(cost):
            return money - pending - cost >= RESERVE

        def buy(key, cap, cost, order, floor=RESERVE, units=1):
            nonlocal pending
            if self.ordered_today.get(key, 0) + units > cap:
                return False
            if money - pending - cost < floor:
                return False
            if len(orders) >= 10:
                return False
            self.ordered_today[key] = self.ordered_today.get(key, 0) + units
            orders.append(order)
            pending += cost
            return True

        self._sell(orders, shed, prices, day, animals_now)

        if day < 30:
            hired = me.get("hires_today", 0)
            target = min(HIRE_TARGET, HIRE_RAMP + day)
            if hired < target:
                # Pace hiring across the day (a few per turn) so the 10-order
                # market cap is not exhausted on the first hour.
                step = min(2, 10 - len(orders), 24 - self.hour)
                planned = 0
                while hired + planned < target and planned < step:
                    cost = self._fib(hired + planned)
                    if money - pending - cost < 5:
                        break
                    orders.append(["HIRE"])
                    pending += cost
                    planned += 1

        # Land is the highest-ROI investment; finance it before feed/seeds.
        land_cost = [1000, 2000, 4000]
        land_days = [6, 9, 12]
        unlocked = len(me.get("unlocked_quadrants", []))
        if 0 < unlocked < len(land_cost) + 1 and day >= land_days[unlocked - 1]:
            buy("land", 1, land_cost[unlocked - 1], ["BUY_LAND"])

        wheat_price = prices.get("WHEAT", 25)
        need_reserve = 4 if wheat_price <= 35 else 0
        feed_need = animals_now + need_reserve
        if shed.get("WHEAT", 0) < feed_need and wheat_price <= 70:
            q = min(feed_need - shed.get("WHEAT", 0), 6)
            if q > 0 and q * wheat_price <= money - pending:
                feed_cap = 4 if animals_now <= 2 else 2 if animals_now < 8 else 3
                buy("feed", feed_cap, q * wheat_price, ["BUY_PRODUCT", "WHEAT", q], floor=0)

        seed_plan = {"WHEAT": (PLAN["WHEAT"], 28, 8, 0), "MELON": (PLAN["MELON"], 13, 12 if day == 0 else 6, 0),
                     "STRAWBERRY": (PLAN["STRAWBERRY"], 22, 10, 3)}
        for crop, (target, last_day, cap, start_day) in seed_plan.items():
            if day > last_day or day < start_day:
                continue
            have = seeds.get(crop, 0)
            if have < target:
                c = CROPS[crop]
                q = min(target - have, cap)
                if q > 0:
                    buy("seed_" + crop, cap, q * c["seed"], ["BUY_SEED", crop, q], units=q, floor=0)

        if day <= 24:
            day0_n = {"SHEEP": 2, "COW": 2}
            for animal, target in (("SHEEP", PLAN["SHEEP"]), ("COW", PLAN["COW"])):
                have = (cows if animal == "COW" else sheep if animal == "SHEEP" else geese) \
                    + self._unplaced_animal(invs, shed, animal)
                missing = target - have
                if missing <= 0:
                    continue
                n = min(missing, day0_n.get(animal, 1) if day == 0 else 1)
                if self._unplaced_animal(invs, shed, animal) >= 10:
                    n = 0
                cost = ANIMALS[animal]["cost"]
                if n > 0 and buy("animal_" + animal, n, n * cost, ["BUY_ANIMAL", animal, n], units=n, floor=0):
                    self.animals_ordered[animal] = self.animals_ordered.get(animal, 0) + n

        return orders

    def _sell(self, orders, shed, prices, day, animals_now):
        sold = self.sold_today
        def sell_capped(item, amount, cap):
            amount = min(amount, cap - sold.get(item, 0))
            if amount > 0 and len(orders) < 10:
                sold[item] = sold.get(item, 0) + amount
                orders.append(["SELL", item, amount])

        for p in ("MILK", "WOOL", "EGG"):
            if shed.get(p, 0) > 0:
                sell_capped(p, shed[p], 80)

        fert = shed.get("FERTILIZER", 0)
        if fert > 2 and prices.get("FERTILIZER", 100) >= 40:
            sell_capped("FERTILIZER", fert - 2, 80)

        melon = shed.get("MELON", 0)
        if melon > 0 and (prices.get("MELON", 250) >= 30 or day >= 12):
            sell_capped("MELON", melon, 80)

        strawberry = shed.get("STRAWBERRY", 0)
        if strawberry > 0 and (prices.get("STRAWBERRY", 120) >= 30 or day >= 14):
            sell_capped("STRAWBERRY", strawberry, 80)

        wheat = shed.get("WHEAT", 0)
        sell_wheat_min = animals_now + FEED_RESERVE
        if wheat > sell_wheat_min and prices.get("WHEAT", 25) >= 25:
            sell_capped("WHEAT", wheat - sell_wheat_min, 150)

        for p in ("CARROT", "TOMATO"):
            if shed.get(p, 0) > 0:
                sell_capped(p, shed[p], 40)

        if day >= 27:
            for p, q in list(shed.items()):
                if p not in ("COW", "SHEEP", "GOOSE") and q > 0:
                    sell_capped(p, q, 999)

    def _collect_jobs(self, me, tiles, shed, seeds, invs):
        jobs = []
        melon_cap = 28
        melon_on_field = sum(1 for row in tiles for t in row
                             if isinstance(t, dict) and t.get("kind") == "PLANT" and t.get("crop") == "MELON")
        wheat_available = shed.get("WHEAT", 0) > 0 or any(i.get("WHEAT", 0) > 0 for i in invs)
        for y in range(10):
            for x in range(10):
                t = tiles[y][x]
                if isinstance(t, dict) and "animal" in t:
                    pos = (x, y)
                    if not t.get("fed_today") and wheat_available:
                        jobs.append((pos, "FEED", 0))
                    if not t.get("cared_today"):
                        jobs.append((pos, "CARE", 1))
                    if t.get("fertilizer_available"):
                        jobs.append((pos, "COLLECT_FERTILIZER", 1))
                    if t.get("yield_units", 0) > 0:
                        jobs.append((pos, "HARVEST", 2))
                elif isinstance(t, dict) and t.get("kind") == "PLANT":
                    pos = (x, y)
                    cd = CROPS[t["crop"]]
                    age = self.day - t["planted_day"]
                    ready = t.get("yield_units", 0) > 0 and (cd["ongoing"] or age >= cd["fy"])
                    if ready:
                        jobs.append((pos, "HARVEST", 2))
                    elif not t.get("watered_today"):
                        jobs.append((pos, "WATER", 2))
                    if t.get("fertilized_until_day", -1) < self.day:
                        if cd["ongoing"] and age >= cd["fy"]:
                            jobs.append((pos, "FERTILIZE", 5))
                elif isinstance(t, dict) and t.get("kind") == "WEED":
                    jobs.append(((x, y), "DIG", 3))

        build_target = min(PLAN["COW"] + PLAN["SHEEP"],
                           sum(self.animals_ordered.get(k, 0) for k in ("COW", "SHEEP")) + 4)
        total_pastures = self._count_structs(tiles, "PASTURE")
        for p in PASTURE_POS:
            t = tiles[p[1]][p[0]]
            if t is None and total_pastures < build_target:
                jobs.append((p, "BUILD_PASTURE", 2))
            elif isinstance(t, dict) and t.get("kind") == "PASTURE" and "animal" not in t:
                for a in ("COW", "SHEEP"):
                    if self._unplaced_animal(invs, shed, a) > 0:
                        jobs.append((p, "PLACE", 2, a))
                        break

        coop_target = 1 if self.animals_ordered.get("GOOSE", 0) > 0 else 0
        if self._count_structs(tiles, "COOP") < coop_target:
            for p in COOP_POS:
                if tiles[p[1]][p[0]] is None:
                    jobs.append((p, "BUILD_COOP", 2))
        for p in COOP_POS:
            t = tiles[p[1]][p[0]]
            if isinstance(t, dict) and t.get("kind") == "COOP" and "animal" not in t:
                if self._unplaced_animal(invs, shed, "GOOSE") > 0:
                    jobs.append((p, "PLACE", 2, "GOOSE"))

        active = {"WHEAT": True, "MELON": self.day <= 13, "STRAWBERRY": self.day <= 22}
        shed_tiles = set(SHED_TILES)
        plant_count = sum(1 for row in tiles for t in row if isinstance(t, dict) and t.get("kind") == "PLANT")
        plant_target = 75 if self.day <= 22 else 30
        for y in range(10):
            for x in range(10):
                if (x, y) in shed_tiles or tiles[y][x] == "LOCKED":
                    continue
                if tiles[y][x] is None:
                    if plant_count >= plant_target:
                        break
                    # Strawberry is the premium ongoing crop; let melon only fill
                    # an early cash-burst quota so it does not starve strawberry.
                    for crop in ("STRAWBERRY", "MELON", "WHEAT"):
                        if not active.get(crop) or seeds.get(crop, 0) <= 0:
                            continue
                        if crop == "MELON" and melon_on_field >= melon_cap:
                            continue
                        jobs.append(((x, y), "PLANT", 2, crop))
                        plant_count += 1
                        if crop == "MELON":
                            melon_on_field += 1
                        break

        for u_idx, inv in enumerate(invs):
            depositable = [k for k, v in inv.items() if v > 0 and k not in ("WHEAT", "COW", "SHEEP", "GOOSE")]
            if inv.get("WHEAT", 0) > 6:
                depositable.append("WHEAT")
            if depositable:
                near = min(SHED_TILES, key=lambda s: abs(s[0]) + abs(s[1]))
                jobs.append((near, "DEPOSIT", 2, depositable[0], u_idx))
        jobs.sort(key=lambda j: j[2])
        return jobs

    def _count_structs(self, tiles, kind):
        return sum(1 for row in tiles for t in row
                   if isinstance(t, dict) and t.get("kind") == kind)

    def _unit_action(self, pos, u_idx, jobs, used_jobs, inv, shed):
        task = self.unit_task.get(u_idx)
        task_tile = (task[0], task[1]) if task else None
        task_op = task[2] if task else None
        pick = None
        pick_prio = None
        for j in jobs:
            if j[1] == "DEPOSIT" and len(j) > 4 and j[4] != u_idx:
                continue
            if j[0] in used_jobs:
                continue
            if j[1] == "FEED" and inv.get("WHEAT", 0) <= 0 and shed.get("WHEAT", 0) <= 0:
                continue
            prio = j[2]
            if j[0] == task_tile:
                prio -= 100
            if j[1] == task_op:
                prio -= 30
            if pick is None or prio < pick_prio or (prio == pick_prio and
               abs(j[0][0] - pos[0]) + abs(j[0][1] - pos[1]) < abs(pick[0][0] - pos[0]) + abs(pick[0][1] - pos[1])):
                pick = j
                pick_prio = prio
        if pick is None:
            return ["PASS"]
        target, op = pick[0], pick[1]
        if op == "DEPOSIT":
            if pos == list(target) and inv.get(pick[3], 0) > 0:
                self.unit_task.pop(u_idx, None)
                return ["PLACE", pick[3], inv[pick[3]]]
            if inv.get(pick[3], 0) <= 0:
                return ["PASS"]
            self.unit_task.pop(u_idx, None)
            return self._step(pos, target)
        if op == "FEED" and inv.get("WHEAT", 0) <= 0:
            if shed.get("WHEAT", 0) > 0:
                return self._go_to_shed_and_pickup(pos, "WHEAT", min(6, shed.get("WHEAT", 0)))
            return ["PASS"]
        if op == "FERTILIZE" and inv.get("FERTILIZER", 0) <= 0:
            if shed.get("FERTILIZER", 0) > 0:
                return self._go_to_shed_and_pickup(pos, "FERTILIZER", min(6, shed.get("FERTILIZER", 0)))
            return ["PASS"]
        if op == "PLACE" and inv.get(pick[3], 0) <= 0:
            if shed.get(pick[3], 0) > 0:
                return self._go_to_shed_and_pickup(pos, pick[3], 1)
            return ["PASS"]
        if pos != list(target):
            if op in ("FEED", "CARE", "COLLECT_FERTILIZER", "HARVEST"):
                self.unit_task[u_idx] = tuple(target) + (op,)
            else:
                self.unit_task.pop(u_idx, None)
            used_jobs.add(pick[0])
            return self._step(pos, target)
        if op in ("FEED", "CARE", "COLLECT_FERTILIZER", "HARVEST"):
            self.unit_task[u_idx] = tuple(target) + (op,)
        else:
            self.unit_task.pop(u_idx, None)
        used_jobs.add(pick[0])
        if op == "PLACE":
            return ["PLACE", pick[3]]
        if op == "PLANT":
            return ["PLANT", pick[3]]
        return [op]

    def _go_to_shed_and_pickup(self, pos, item, n):
        near = min(SHED_TILES, key=lambda s: abs(s[0] - pos[0]) + abs(s[1] - pos[1]))
        if pos == list(near):
            return ["PICKUP", item, n]
        return self._step(pos, near)

    def _step(self, pos, target):
        tx, ty = target
        fx, fy = pos
        if fx != tx:
            return ["EAST" if tx > fx else "WEST"]
        if fy != ty:
            return ["SOUTH" if ty > fy else "NORTH"]
        return ["PASS"]

    def _fib(self, n):
        a, b = 1, 1
        for _ in range(n):
            a, b = b, a + b
        return a


agent = Agent()


def agent_function(obs):
    return agent(obs)
