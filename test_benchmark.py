"""
test_benchmark.py - THE single test/benchmark file for the Kaggriculture agent.

Replaces test_local.py, analysis/step1_gate.py, analysis/step2_gate.py,
analysis/run_ablation.py, analysis/capture_steps.py and analysis/step0_report.py.
Run from the project root.

Two modes:

  benchmark : N games vs a built-in opponent (random/starter/pass) with rich
              analytics: win rate, score/profit stats, revenue by item, labor
              allocation, crop mix, market orders, daily money curve, late-game
              crop/animal survival (the evidence that drove the Step-2 hire fix)
              and per-step timing.
  ab        : head-to-head new champion (main.py) vs old (hire_cutoff25, the
              pre-Step2 behavior) over deterministic seeds, both seatings, with
              win/loss/tie and margins.

Usage:
  python test_benchmark.py                        # interactive menu
  python test_benchmark.py --games 20
  python test_benchmark.py --games 20 --opponent starter --interval 24
  python test_benchmark.py --games 20 --seeds 0 1 2 3    # deterministic
  python test_benchmark.py --ab --seeds 0 1 2 3          # new vs old
  python test_benchmark.py --match                        # criterion suite:
                                                          # candidate vs starter/random/pass
                                                          # both seatings, win-rate gate>=99%
  python test_benchmark.py --match --vs random --seeds 0 1 2 3
  python test_benchmark.py --selfplay --seeds 0 1 2 3    # champion vs champion

Every benchmark run ends with a DIAGNOSTICS - LOGIC FLAW CHECKLIST that scans
per-game data for logic flaws (agent exceptions, market-order cap overflow,
bankroll squeeze, shed overflow, live-animal sells, late hiring, late-game
watering/feeding gaps) so a regression is surfaced instead of hiding in the
win rate.
"""

import argparse
import csv
import glob
import json
import os
import statistics
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from kaggle_environments import make

from constants import PRODUCT_BASE
from crop_lifecycle import CROP_CONFIGS

# ---- constants (mirror market.py) -------------------------------------------
DEFAULT_SEASON_DAYS = 30
OLD_HIRE_CUTOFF_DAY = DEFAULT_SEASON_DAYS - 5   # pre-Step2 champion behavior
STARTING_MONEY = 3000

KEEP_EXPORTS = 1   # number of benchmark_results_* / summary_* files to keep (latest only)


def _base_price(item):
    cfg = CROP_CONFIGS.get(item)
    if cfg is not None:
        return cfg.base_price
    return PRODUCT_BASE.get(item)


# ---- variant plumbing (self-contained, no run_ablation dependency) ----------
def _mk_agent(variant):
    """Wrap main.agent_function so a named variant is applied each call.
    variant: "" = current champion, "hire_cutoff25" = pre-Step2 behavior."""
    import market as market_mod

    def wrapped(obs):
        saved = {}
        if variant == "hire_cutoff25":
            saved = market_mod.HIRE_CUTOFF_DAY
            market_mod.HIRE_CUTOFF_DAY = OLD_HIRE_CUTOFF_DAY
        try:
            from main import agent_function
            return agent_function(obs)
        finally:
            if variant == "hire_cutoff25":
                market_mod.HIRE_CUTOFF_DAY = saved
    return wrapped


# ---- per-game collection -----------------------------------------------------
def _scan_tiles(farm):
    """Return (plants, animals) aggregate dicts from a farm's tiles."""
    plants = {}   # crop -> {"n":.., "watered":..}
    animals = {}  # animal -> {"n":.., "fed":.., "cared":.., "yield":..}
    for row in farm.get("tiles", []):
        for t in row:
            if not isinstance(t, dict):
                continue
            kind = t.get("kind")
            if kind == "PLANT":
                c = t.get("crop", "?")
                d = plants.setdefault(c, {"n": 0, "watered": 0})
                d["n"] += 1
                if t.get("watered_today"):
                    d["watered"] += 1
            elif t.get("animal"):
                a = t["animal"]
                d = animals.setdefault(a, {"n": 0, "fed": 0, "cared": 0, "yield": 0})
                d["n"] += 1
                if t.get("fed_today"):
                    d["fed"] += 1
                if t.get("cared_today"):
                    d["cared"] += 1
                d["yield"] += t.get("yield_units", 0)
    return plants, animals


def collect_game(seed, interval, opponent, max_days=None):
    """Run one game via manual stepping (for per-step timing) and collect rich
    evidence. Returns a dict of per-game analytics.

    `opponent` is a named agent ("random"/"starter"/"pass") or "self" for
    champion-vs-champion in the same shared market (the honest competition
    baseline: both seats glut the same goods, so realized prices degrade vs a
    passive opponent). `max_days` truncates the season early (e.g. 10) so a
    single phase can be stress-tested many times quickly; the agent plays its
    normal strategy and the reward is the money at that day."""
    from main import agent_function
    from kaggle_environments.agent import Agent

    days = min(max_days or DEFAULT_SEASON_DAYS, DEFAULT_SEASON_DAYS)
    env = make("kaggriculture",
               configuration={"episodeSteps": days * 24,
                              "townCenterSellInterval": interval},
               info={"seed": seed})
    env.reset(2)
    opp_self = opponent == "self"
    opp_rival = opponent == "rival"
    if not opp_self and not opp_rival:
        opp = Agent(opponent, env)

    t0 = time.perf_counter()
    max_step_t = 0.0
    step_times = []

    revenue = Counter()        # item -> approx revenue (qty * price at sell time)
    sell_qty = Counter()       # item -> units sold
    market_orders = Counter()  # op -> count
    action_counts = Counter()  # action type -> count (farmer + hands)
    plant_events = Counter()   # crop -> times PLANTed
    daily_money = {}           # day -> last observed money
    daily_plants = {}          # day -> plants dict
    daily_animals = {}         # day -> animals dict
    shed_by_day = {}           # day -> total shed items (produce/animals/fert)
    daily_prices = {}          # day -> {item: price} (last turn of day)
    rev_phase = [Counter(), Counter(), Counter()]  # phase 0/1/2 -> item -> revenue
    peak_animals = {}          # animal -> max count seen on any day

    # --- diagnostics counters ---
    errors = 0                 # agent_function exceptions this game
    max_orders_turn = 0        # largest single-turn market order count (cap=10)
    animal_sell = 0            # SELL orders for live animals (value destroyed)
    last_hire_day = -1         # last day a HIRE order was issued
    pass_count = 0             # PASS actions (idle labor)
    total_actions = 0          # all unit actions (farmer + hands)

    steps_done = 0
    while not env.done:
        # Build this turn's actions ourselves (the direct-call loop matches
        # env.run() exactly for a given seed, and lets us time each agent call).
        obs0 = env.state[0]["observation"]
        obs1 = env.state[1]["observation"]
        ts = time.perf_counter()
        try:
            a0 = agent_function(obs0)
        except Exception:
            errors += 1
            a0 = {"farmer": ["PASS"], "hands": [], "market": []}
        if env.state[1]["status"] == "ACTIVE":
            if opp_self:
                a1 = agent_function(obs1)
            elif opp_rival:
                from rival_agent import agent_function as rival_fn
                a1 = rival_fn(obs1)
            else:
                a1, _ = opp.act(obs1)
        else:
            a1 = {"farmer": ["PASS"], "hands": [], "market": []}
        dt = time.perf_counter() - ts
        step_times.append(dt)
        max_step_t = max(max_step_t, dt)
        env.step([a0, a1])
        steps_done += 1

        step = env.steps[-1]
        obs = step[0]["observation"]
        day = obs["day"]
        farm = obs["farms"][0]
        action = step[0].get("action") or {}

        daily_money[day] = farm["money"]
        daily_prices[day] = dict(obs.get("market", {}).get("prices", {}) or {})

        plants, animals = _scan_tiles(farm)
        daily_plants[day] = plants
        daily_animals[day] = animals

        shed = obs.get("private", {}).get("shed", {}) or {}
        shed_by_day[day] = sum(int(v) for v in shed.values())

        act = action.get("farmer")
        if isinstance(act, list) and act:
            action_counts[act[0]] += 1
            total_actions += 1
            if act[0] == "PLANT" and len(act) > 1:
                plant_events[act[1]] += 1
            if act[0] == "PASS":
                pass_count += 1
        for h in action.get("hands") or []:
            if isinstance(h, list) and h:
                action_counts[h[0]] += 1
                total_actions += 1
                if h[0] == "PASS":
                    pass_count += 1

        orders = action.get("market") or []
        max_orders_turn = max(max_orders_turn, len(orders))
        for order in orders:
            if not isinstance(order, list) or not order:
                continue
            op = order[0]
            market_orders[op] += 1
            if op == "HIRE":
                last_hire_day = day
            elif op == "SELL" and len(order) >= 3:
                item = order[1]
                if item in ("GOOSE", "COW", "SHEEP"):
                    animal_sell += 1
                try:
                    qty = max(0, int(order[2]))
                except (TypeError, ValueError):
                    qty = 0
                price = (obs.get("market", {}).get("prices", {}) or {}).get(item, 0)
                revenue[item] += qty * price
                sell_qty[item] += qty
                phase = 0 if day <= 10 else (1 if day <= 20 else 2)
                rev_phase[phase][item] += qty * price

    for d, animals in daily_animals.items():
        for a, info in animals.items():
            peak_animals[a] = max(peak_animals.get(a, 0), info["n"])

    game_time = time.perf_counter() - t0
    final = env.steps[-1]
    our = final[0]["reward"]
    opp = final[1]["reward"]

    if our > opp:
        result = "WIN"
    elif our < opp:
        result = "LOSS"
    else:
        result = "TIE"

    # Late-game survival evidence: average daily watered/fed coverage day 25+.
    late = {}
    water_gaps = 0   # (crop, day) where some plants went unwatered, day 25+
    feed_gaps = 0    # (animal, day) where some animals went unfed, day 25+
    for d in range(DEFAULT_SEASON_DAYS - 5, DEFAULT_SEASON_DAYS):
        plants = daily_plants.get(d, {})
        animals = daily_animals.get(d, {})
        row = {}
        for c in ("STRAWBERRY", "WHEAT"):
            p = plants.get(c)
            if p:
                row["%s_n" % c] = p["n"]
                row["%s_w" % c] = p["watered"]
                if p["watered"] < p["n"]:
                    water_gaps += 1
        for a in ("GOOSE", "COW", "SHEEP"):
            an = animals.get(a)
            if an:
                row["%s_n" % a] = an["n"]
                row["%s_f" % a] = an["fed"]
                if an["fed"] < an["n"]:
                    feed_gaps += 1
        if row:
            late[d] = row

    shed_overflow_days = sum(1 for v in shed_by_day.values() if v > 100)
    min_money = min(daily_money.values()) if daily_money else 0

    return {
        "seed": seed, "interval": interval, "opponent": opponent,
        "our_score": our, "opponent_score": opp, "result": result,
        "profit": our - STARTING_MONEY,
        "time_seconds": game_time, "max_step_ms": 1000 * max_step_t,
        "avg_step_ms": 1000 * (sum(step_times) / len(step_times)) if step_times else 0,
        "revenue": dict(revenue), "sell_qty": dict(sell_qty),
        "market_orders": dict(market_orders), "actions": dict(action_counts),
        "plant_events": dict(plant_events),
        "daily_money": daily_money, "late": late,
        "daily_prices": daily_prices, "rev_phase": rev_phase,
        "peak_animals": peak_animals, "days": days,
        # diagnostics
        "errors": errors, "max_orders_turn": max_orders_turn,
        "animal_sell": animal_sell, "last_hire_day": last_hire_day,
        "pass_ratio": (pass_count / total_actions) if total_actions else 0,
        "water_gaps": water_gaps, "feed_gaps": feed_gaps,
        "shed_overflow_days": shed_overflow_days, "min_money": min_money,
    }


# ---- benchmark mode -----------------------------------------------------------
def _aggregate(results, games):
    ours = [r["our_score"] for r in results]
    opps = [r["opponent_score"] for r in results]
    profits = [r["profit"] for r in results]
    wins = sum(1 for r in results if r["result"] == "WIN")
    losses = sum(1 for r in results if r["result"] == "LOSS")
    ties = games - wins - losses

    revenue = Counter()
    sell_qty = Counter()
    market_orders = Counter()
    actions = Counter()
    plants = Counter()
    for r in results:
        revenue.update(r["revenue"])
        sell_qty.update(r["sell_qty"])
        market_orders.update(r["market_orders"])
        actions.update(r["actions"])
        plants.update(r["plant_events"])

    # daily money curve (avg over games)
    money_curve = {}
    for d in range(DEFAULT_SEASON_DAYS):
        vals = [r["daily_money"].get(d) for r in results if r["daily_money"].get(d) is not None]
        if vals:
            money_curve[d] = statistics.mean(vals)

    # daily price curve (avg over games; last-turn price of each day)
    price_rows = defaultdict(lambda: defaultdict(list))
    for r in results:
        for day, prices in r.get("daily_prices", {}).items():
            for item, p in prices.items():
                price_rows[item][day].append(p)
    price_curve = {item: {d: statistics.mean(vs) for d, vs in by_day.items()}
                   for item, by_day in price_rows.items()}

    # phase cash-flow (phase 0=d0-10, 1=d11-20, 2=d21-29)
    rev_phase = [Counter() for _ in range(3)]
    for r in results:
        for ph, c in enumerate(r.get("rev_phase", [])):
            rev_phase[ph].update(c)

    # peak animal counts (avg over games) - capacity utilization vs portfolio cap
    peak_rows = defaultdict(list)
    for r in results:
        for a, n in r.get("peak_animals", {}).items():
            peak_rows[a].append(n)
    peak_animals = {a: statistics.mean(vs) for a, vs in peak_rows.items()}

    # late-game coverage (day 25..29) averaged over games
    late_agg = defaultdict(list)
    for r in results:
        for d, row in r.get("late", {}).items():
            for k, v in row.items():
                late_agg[k].append(v)

    return {
        "games": games, "wins": wins, "losses": losses, "ties": ties,
        "avg_score": statistics.mean(ours), "median": statistics.median(ours),
        "best": max(ours), "worst": min(ours),
        "std": statistics.stdev(ours) if len(ours) > 1 else 0,
        "avg_profit": statistics.mean(profits), "total_profit": sum(profits),
        "avg_opp": statistics.mean(opps), "best_opp": max(opps), "worst_opp": min(opps),
        "avg_game_s": statistics.mean([r["time_seconds"] for r in results]),
        "max_step_ms": max(r["max_step_ms"] for r in results),
        "avg_step_ms": statistics.mean([r["avg_step_ms"] for r in results]),
        "revenue": dict(revenue), "sell_qty": dict(sell_qty),
        "market_orders": market_orders, "actions": actions,
        "plants": plants, "money_curve": money_curve, "late": dict(late_agg),
        "price_curve": price_curve, "rev_phase": rev_phase,
        "peak_animals": peak_animals,
    }


def _print_benchmark(a, results, interval):
    print("\n" + "=" * 78)
    print("ADVANCED BENCHMARK - %d GAMES (interval=%d, %d-day, deterministic=%s)"
          % (a["games"], interval, a.get("days", DEFAULT_SEASON_DAYS),
             a.get("deterministic", False)))
    print("=" * 78)

    print("\n-- RESULT --")
    print("  wins=%d (%.1f%%)  losses=%d  ties=%d"
          % (a["wins"], 100.0 * a["wins"] / a["games"], a["losses"], a["ties"]))

    print("\n-- SCORES / PROFIT --")
    print("  avg score=%s  median=%s  best=%s  worst=%s  std=%s"
          % tuple("$" + format(v, ",.0f") for v in
                  (a["avg_score"], a["median"], a["best"], a["worst"], a["std"])))
    print("  avg profit=$%s   total profit=$%s"
          % (format(a["avg_profit"], ",.0f"), format(a["total_profit"], ",.0f")))
    print("  opponent avg=$%s  (best $%s / worst $%s)"
          % (format(a["avg_opp"], ",.0f"), format(a["best_opp"], ",.0f"),
             format(a["worst_opp"], ",.0f")))

    print("\n-- REVENUE BY ITEM (approx, qty x price at sell time) --")
    for item, rev in sorted(a["revenue"].items(), key=lambda x: -x[1]):
        base = _base_price(item)
        if base is None:
            continue   # live-animal sells are tracked by the diagnostics checklist
        qty = a["sell_qty"].get(item, 0)
        avg_p = rev / qty if qty else 0
        pct = 100.0 * avg_p / base if base else 0
        print("  %-11s $%9s   (%4d units @ ~$%s avg, %3d%% of base $%s)"
              % (item, format(rev, ",.0f"), qty, format(avg_p, ",.0f"),
                 pct, base))

    print("\n-- CROP PLANT EVENTS --")
    for crop, n in sorted(a["plants"].items(), key=lambda x: -x[1]):
        print("  %-11s %d" % (crop, n))

    print("\n-- LABOR ALLOCATION (avg per game, farmer + hands) --")
    for action, n in a["actions"].most_common(12):
        print("  %-18s %.1f" % (action, n / a["games"]))

    print("\n-- MARKET ORDERS (avg per game) --")
    for op, n in a["market_orders"].most_common():
        print("  %-14s %.1f" % (op, n / a["games"]))

    print("\n-- DAILY MONEY CURVE (avg over games) --")
    line = []
    for d in range(DEFAULT_SEASON_DAYS):
        v = a["money_curve"].get(d)
        line.append("d%02d:%s" % (d, "%.0f" % v if v is not None else "-"))
    for i in range(0, DEFAULT_SEASON_DAYS, 5):
        print("  " + "  ".join(line[i:i + 5]))

    print("\n-- DAILY PRICE CURVE (avg over games; last turn of day) --")
    items = [it for it in ("MELON", "MILK", "EGG", "FERTILIZER",
                           "STRAWBERRY", "WHEAT") if it in a["price_curve"]]
    if items:
        print("  day  " + "".join("%11s" % it for it in items))
        for d in (0, 5, 10, 15, 20, 25, 29):
            if d >= DEFAULT_SEASON_DAYS:
                continue
            row = "  d%02d  " % d
            for it in items:
                v = a["price_curve"][it].get(d)
                row += "%11s" % ("-" if v is None else "$%.0f" % v)
            print(row)
    else:
        print("  (no price data)")

    print("\n-- CASH-FLOW BY PHASE (revenue avg/game) --")
    for ph, label in enumerate(("early d0-10", "mid d11-20", "late d21-29")):
        c = a["rev_phase"][ph]
        if not c:
            continue
        total = sum(c.values()) / a["games"]
        parts = ["%s=$%s" % (it, format(v / a["games"], ",.0f"))
                 for it, v in c.most_common() if v / a["games"] >= 1]
        print("  %-11s $%9s  %s" % (label, format(total, ",.0f"), "  ".join(parts)))

    print("\n-- LATE-GAME SURVIVAL (avg over games, day 25..29) --")
    if not a["late"]:
        print("  (n/a: season truncated to %d days)" % a.get("days", DEFAULT_SEASON_DAYS))
    for key in ("STRAWBERRY_n", "STRAWBERRY_w", "WHEAT_n", "WHEAT_w",
                "GOOSE_n", "GOOSE_f", "COW_n", "COW_f", "SHEEP_n", "SHEEP_f"):
        if key in a["late"]:
            vals = a["late"][key]
            print("  %-12s avg=%7.1f  (min %.0f / max %.0f over %d day-observations)"
                  % (key, statistics.mean(vals), min(vals), max(vals), len(vals)))

    print("\n-- ANIMAL CAPACITY (avg peak vs portfolio cap) --")
    for animal, cap in (("COW", 8), ("GOOSE", 2), ("SHEEP", 0)):
        peak = a["peak_animals"].get(animal)
        if peak is None or peak == 0:
            continue
        pct = 100.0 * peak / cap if cap else 0
        print("  %-6s avg peak %4.1f / %d  (%d%% of cap)" % (animal, peak, cap, pct))

    print("\n-- TIMING --")
    print("  total time=%.1fs   avg/game=%.1fs   avg/step=%.2fms   max step=%.1fms"
          % (sum(r["time_seconds"] for r in results), a["avg_game_s"],
             a["avg_step_ms"], a["max_step_ms"]))

    print("\n-- TOP 3 / WORST 3 GAMES --")
    by_profit = sorted(results, key=lambda r: r["profit"], reverse=True)
    for tag, seq in (("TOP", by_profit[:3]), ("WORST", by_profit[-3:])):
        for r in seq:
            print("  %-5s seed=%-4d $%s (profit +$%s) vs $%s"
                  % (tag, r["seed"], format(r["our_score"], ",.0f"),
                     format(r["profit"], ",.0f"), format(r["opponent_score"], ",.0f")))

    print("\n" + "=" * 78)
    print("BENCHMARK COMPLETE")
    print("=" * 78)


# ---- diagnostics --------------------------------------------------------------
def _diagnose(results):
    """Scan per-game analytics for logic flaws and return a checklist.
    Each item: {level, name, detail}. Level in OK / WARN / ERR / INFO."""
    games = len(results)
    diags = []

    errors = sum(r["errors"] for r in results)
    diags.append(("ERR" if errors else "OK", "agent exceptions",
                  "%d exception(s) across %d games" % (errors, games)
                  if errors else "no exceptions"))

    over = [r["max_orders_turn"] for r in results if r["max_orders_turn"] > 10]
    diags.append(("WARN" if over else "OK", "market-order cap (10/turn)",
                  "%d game(s) exceeded the cap (max %d in one turn) - extras silently dropped"
                  % (len(over), max(over)) if over else "never exceeded"))

    mins = [r["min_money"] for r in results]
    wmin = min(mins)
    diags.append(("WARN" if wmin < 200 else ("INFO" if wmin < 500 else "OK"),
                  "bankroll safety",
                  "worst game bottomed at $%s (avg bottom $%s)"
                  % (format(wmin, ",.0f"), format(sum(mins) / len(mins), ",.0f"))))

    overf = sum(r["shed_overflow_days"] for r in results)
    diags.append(("WARN" if overf else "OK", "shed overflow (>100)",
                  "%d day(s) over the 100-item cap - end-of-day items discarded"
                  % overf if overf else "never over cap"))

    asell = sum(r["animal_sell"] for r in results)
    diags.append(("WARN" if asell else "OK", "animal liquidation",
                  "%d SELL order(s) for live animals (GOOSE/COW/SHEEP ~ $0)" % asell
                  if asell else "no live-animal sells"))

    late_hire = [r["last_hire_day"] for r in results if r["last_hire_day"] >= 28]
    diags.append(("WARN" if late_hire else "OK", "late hiring (day>=28)",
                  "%d game(s) hired on day %s (wasted hand, hire_cutoff class)"
                  % (len(late_hire), ",".join(str(x) for x in sorted(set(late_hire))))
                  if late_hire else "no hires in final 2 days"))

    wg = sum(r["water_gaps"] for r in results)
    diags.append(("WARN" if wg else "OK", "late-game watering gaps (d25+)",
                  "%d (crop,day) with unwatered plants" % wg if wg else "full coverage"))

    fg = sum(r["feed_gaps"] for r in results)
    diags.append(("WARN" if fg else "OK", "late-game feeding gaps (d25+)",
                  "%d (animal,day) with unfed animals" % fg if fg else "full feeding"))

    pr = sum(r["pass_ratio"] for r in results) / games
    diags.append(("INFO", "idle labor (PASS share)",
                  "avg %.0f%% of unit-actions are PASS" % (100 * pr)))

    tot_rev = sum(r["revenue"].get("MELON", 0) for r in results)
    tot_qty = sum(r["sell_qty"].get("MELON", 0) for r in results)
    melon_p = tot_rev / tot_qty if tot_qty else 0
    melon_base = _base_price("MELON")
    diags.append(("INFO", "melon realized price",
                  "avg $%s vs base $%s (%.0f%% of base) - glut pressure"
                  % (format(melon_p, ",.0f"), melon_base,
                     100.0 * melon_p / melon_base if melon_base else 0)))

    return diags


def _print_diagnostics(diags):
    print("\n" + "=" * 78)
    print("DIAGNOSTICS - LOGIC FLAW CHECKLIST")
    print("=" * 78)
    for level, name, detail in diags:
        tag = {"OK": "[ OK  ]", "WARN": "[WARN!]", "ERR": "[ ERR ]", "INFO": "[ inf ]"}[level]
        print("  %s %-30s %s" % (tag, name, detail))
    n_warn = sum(1 for l, _, _ in diags if l in ("WARN", "ERR"))
    print("=" * 78)
    print("  %d item(s) need attention" % n_warn)
    print("=" * 78)


# ---- A/B mode ----------------------------------------------------------------
def run_ab(seeds, interval):
    results = []
    for seed in seeds:
        for tag, v0, v1 in (("new_p0", "", "hire_cutoff25"),
                            ("new_p1", "hire_cutoff25", "")):
            a0 = _mk_agent(v0)
            a1 = _mk_agent(v1)
            env = make("kaggriculture",
                       configuration={"episodeSteps": 720,
                                      "townCenterSellInterval": interval},
                       info={"seed": seed})
            env.reset(2)
            while not env.done:
                o0 = env.state[0]["observation"]
                o1 = env.state[1]["observation"]
                act0 = a0(o0)
                act1 = a1(o1)
                env.step([act0, act1])
            r = [env.steps[-1][i].get("reward") for i in (0, 1)]
            new_r, old_r = (r[0], r[1]) if tag == "new_p0" else (r[1], r[0])
            results.append({"seed": seed, "tag": tag, "new": new_r, "old": old_r})
            print("  seed %d  %s -> new=%8.0f  old=%8.0f" % (seed, tag, new_r, old_r),
                  flush=True)

    wins = sum(1 for r in results if r["new"] > r["old"])
    losses = sum(1 for r in results if r["new"] < r["old"])
    ties = len(results) - wins - losses
    new_avg = statistics.mean([r["new"] for r in results])
    old_avg = statistics.mean([r["old"] for r in results])

    print("\n" + "=" * 60)
    print("A/B: NEW champion vs OLD (hire_cutoff25), interval=%d, %d matches"
          % (interval, len(results)))
    print("=" * 60)
    print("  new avg=$%s   old avg=$%s   margin=$%s/seat"
          % (format(new_avg, ",.0f"), format(old_avg, ",.0f"),
             format(new_avg - old_avg, ",.0f")))
    print("  wins: new=%d  old=%d  tie=%d" % (wins, losses, ties))
    print("=" * 60)
    return {"interval": interval, "matches": len(results), "new_avg": new_avg,
            "old_avg": old_avg, "new_wins": wins, "old_wins": losses, "ties": ties}


# ---- selfplay mode ------------------------------------------------------------
def run_selfplay(seeds, interval):
    """Champion vs champion in the SAME shared market (like the Kaggle ladder).

    Both seats run the same agent, so this is the realistic market-pressure
    scenario: both players glut the same goods. The realized per-item sale
    prices expose how much the melon/milk premia degrade vs a passive market
    (compare against the 'starter' benchmark avg prices)."""
    from main import agent_function

    results = []
    agg_rev = [Counter(), Counter()]   # seat -> item -> revenue
    agg_qty = [Counter(), Counter()]   # seat -> item -> units sold

    for seed in seeds:
        env = make("kaggriculture",
                   configuration={"episodeSteps": 720,
                                  "townCenterSellInterval": interval},
                   info={"seed": seed})
        env.reset(2)
        rev = [Counter(), Counter()]
        qty = [Counter(), Counter()]
        while not env.done:
            obs0 = env.state[0]["observation"]
            obs1 = env.state[1]["observation"]
            acts = [agent_function(obs0), agent_function(obs1)]
            env.step(acts)
            for seat in (0, 1):
                action = (env.steps[-1][seat].get("action") or {}).get("market") or []
                for order in action:
                    if (isinstance(order, list) and order and order[0] == "SELL"
                            and len(order) >= 3):
                        item = order[1]
                        try:
                            n = max(0, int(order[2]))
                        except (TypeError, ValueError):
                            n = 0
                        price = (env.steps[-1][seat]["observation"]
                                 .get("market", {}).get("prices", {}) or {}).get(item, 0)
                        rev[seat][item] += n * price
                        qty[seat][item] += n

        r0 = env.steps[-1][0].get("reward")
        r1 = env.steps[-1][1].get("reward")
        results.append({"seed": seed, "r0": r0, "r1": r1})
        agg_rev[0].update(rev[0]); agg_qty[0].update(qty[0])
        agg_rev[1].update(rev[1]); agg_qty[1].update(qty[1])
        print("  seed %3d -> p0=$%8.0f  p1=$%8.0f  %s"
              % (seed, r0, r1, "TIE" if r0 == r1 else "ASYM"), flush=True)

    all_r = [v for r in results for v in (r["r0"], r["r1"])]
    ties = sum(1 for r in results if r["r0"] == r["r1"])

    print("\n" + "=" * 66)
    print("SELFPLAY: champion vs champion, interval=%d, %d seeds"
          % (interval, len(seeds)))
    print("=" * 66)
    print("  avg reward/seat=%s   median=%s   best=%s   worst=%s   std=%s"
          % tuple("$" + format(v, ",.0f") for v in
                  (statistics.mean(all_r), statistics.median(all_r),
                   max(all_r), min(all_r),
                   statistics.stdev(all_r) if len(all_r) > 1 else 0)))
    print("  tie matches=%d/%d  (asymmetry = player-0 advantage)"
          % (ties, len(results)))

    print("\n  -- REALIZED PRICE UNDER MARKET PRESSURE (both seats combined) --")
    print("     (compare: starter benchmark melon ~$105, milk ~$293)")
    items = set(agg_qty[0]) | set(agg_qty[1])
    for item in sorted(items):
        tot_rev = agg_rev[0][item] + agg_rev[1][item]
        tot_qty = agg_qty[0][item] + agg_qty[1][item]
        avg_p = tot_rev / tot_qty if tot_qty else 0
        print("  %-11s %9s units @ ~$%s avg" % (item, format(tot_qty, ",.0f"),
                                                 format(avg_p, ",.0f")))
    print("=" * 66)
    return {"interval": interval, "seeds": len(seeds), "avg": statistics.mean(all_r),
            "ties": ties}


# ---- match / criterion mode --------------------------------------------------
# The competition criterion: candidate's final BANK is compared to the
# opponent's at step 719 on the same seed; win = higher bank (ties allowed).
# To cancel the seat-0 market-order race advantage, every seed is played from
# BOTH seatings and the pair is averaged. A candidate must hold >=99% of
# possible points (win=1, tie=0.5) across the whole opponent pool to pass.
MATCH_OPPONENTS = ("starter", "random", "pass", "rival")
MATCH_THRESHOLD = 0.99
MATCH_SEEDS_DEFAULT = list(range(12))


def _gate(rows):
    """Given match rows (win/tie/loss per seat-pair), compute point rate."""
    n = len(rows)
    if n == 0:
        return 0.0
    pts = sum(1.0 if r["win"] else (0.5 if r["tie"] else 0.0) for r in rows)
    return pts / n


def _print_match_pool(title, rows, threshold):
    n = len(rows)
    if not rows:
        return
    wins = sum(1 for r in rows if r["win"])
    ties = sum(1 for r in rows if r["tie"])
    losses = n - wins - ties
    pts = _gate(rows)
    margins = [r["margin"] for r in rows]
    mean_m = statistics.mean(margins)
    worst = min(margins)
    print("\n-- %s --" % title)
    print("  matches=%d (each seed x both seatings, averaged pair)  "
          "win=%d  loss=%d  tie=%d" % (n, wins, losses, ties))
    print("  points=%.1f%%  (threshold %.0f%%)  mean margin=$%s  worst margin=$%s"
          % (100 * pts, 100 * threshold, format(mean_m, ",.0f"), format(worst, ",.0f")))
    return pts


def run_match(seeds, interval, opponents=None):
    """Candidate (current main.py) vs each named opponent on the same seeds,
    BOTH seatings per seed, reporting final-bank win/loss/tie, point rate,
    and margin. Gate = MATCH_THRESHOLD points across the whole pool.
    'self' is a symmetry/determinism probe (identical policy both seats:
    ties expected; any margin means a seat-race or determinism bug)."""
    from main import agent_function
    from kaggle_environments.agent import Agent

    opponents = opponents or MATCH_OPPONENTS
    print("\n== MATCH: candidate vs %s, %d seeds x 2 seatings, interval=%d =="
          % ("/".join(opponents), len(seeds), interval))

    all_rows = []
    for opponent in opponents:
        pool_rows = []
        for seed in seeds:
            pair = []   # one entry per seating
            for seat in (0, 1):
                env = make("kaggriculture",
                           configuration={"episodeSteps": 720,
                                          "townCenterSellInterval": interval},
                           info={"seed": seed})
                env.reset(2)
                if opponent == "self":
                    opp_agent = agent_function
                elif opponent == "rival":
                    from rival_agent import agent_function as rival_fn
                    opp_agent = rival_fn
                elif opponent in ("random", "starter", "pass"):
                    opp_agent = None   # builtin: created with the env below
                else:
                    opp_agent = _mk_agent(opponent)
                opp = None if opp_agent is not None else Agent(opponent, env)

                def act(s, env=env, opp_agent=opp_agent, opp=opp):
                    obs = env.state[s]["observation"]
                    if s == seat:
                        try:
                            return agent_function(obs)
                        except Exception:
                            return {"farmer": ["PASS"], "hands": [], "market": []}
                    if opp_agent is not None:
                        return opp_agent(obs)
                    a, _ = opp.act(obs)
                    return a

                while not env.done:
                    acts = [act(0), act(1)]
                    env.step(acts)
                rewards = [env.steps[-1][i].get("reward") for i in (0, 1)]
                cand, oth = rewards[seat], rewards[1 - seat]
                pair.append((cand, oth))
            # average the two seatings for a seed's result
            avg_cand = statistics.mean([p[0] for p in pair])
            avg_oth = statistics.mean([p[1] for p in pair])
            margin = avg_cand - avg_oth
            pool_rows.append({"seed": seed, "win": avg_cand > avg_oth,
                              "tie": avg_cand == avg_oth,
                              "margin": margin,
                              "full": pair})
        _print_match_pool("vs %s" % opponent, pool_rows, MATCH_THRESHOLD)
        for r in pool_rows:
            print("    seed %3d -> cand $%s vs opp $%s  margin $%s  %s"
                  % (r["seed"], format(statistics.mean([p[0] for p in r["full"]]), ",.0f"),
                     format(statistics.mean([p[1] for p in r["full"]]), ",.0f"),
                     format(r["margin"], ",.0f"),
                     "WIN" if r["win"] else ("TIE" if r["tie"] else "LOSS")))
        all_rows.extend(pool_rows)

    gated = [r for i, r in enumerate(all_rows)]
    pts = _gate(gated)
    print("\n" + "=" * 60)
    print("CRITERION GATE (whole pool, points>=%.0f%%): %s"
          % (100 * MATCH_THRESHOLD, "PASS" if pts >= MATCH_THRESHOLD else "FAIL"))
    print("  points=%.1f%%  (%d matches)" % (100 * pts, len(gated)))
    print("=" * 60)
    return {"points": pts, "threshold": MATCH_THRESHOLD, "matches": len(gated)}
def export(results, summary, tag):
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    csv_file = "benchmark_results_%s_%s.csv" % (tag, stamp)
    try:
        with open(csv_file, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["game", "seed", "our_score", "opp_score", "result",
                        "profit", "time_s", "max_step_ms", "avg_step_ms"])
            for i, r in enumerate(results, 1):
                w.writerow([i, r["seed"], r["our_score"], r["opponent_score"],
                            r["result"], r["profit"], "%.2f" % r["time_seconds"],
                            "%.1f" % r["max_step_ms"], "%.2f" % r["avg_step_ms"]])
        print("exported: %s" % csv_file)
    except Exception as e:
        print("CSV export failed: %s" % e)

    json_file = "benchmark_summary_%s_%s.json" % (tag, stamp)
    try:
        with open(json_file, "w") as f:
            json.dump(summary, f, indent=2)
        print("exported: %s" % json_file)
    except Exception as e:
        print("JSON export failed: %s" % e)

    cleanup(KEEP_EXPORTS)


def cleanup(keep_last):
    for pattern in ("benchmark_results_*.csv", "benchmark_summary_*.json"):
        files = sorted(glob.glob(pattern))
        for f in files[:-keep_last]:
            try:
                os.remove(f)
                print("deleted old file: %s" % f)
            except OSError:
                pass


# ---- CLI / menu ---------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description="Kaggriculture single test/benchmark file")
    ap.add_argument("--games", type=int, default=20, help="benchmark games")
    ap.add_argument("--opponent", default="starter",
                    choices=["random", "starter", "pass", "self"],
                    help="random/starter/pass, or self for champion-vs-champion")
    ap.add_argument("--interval", type=int, default=24,
                    help="townCenterSellInterval: 24 = competition, 12 = local default")
    ap.add_argument("--seeds", type=int, nargs="+", help="deterministic seeds (overrides --games)")
    ap.add_argument("--ab", action="store_true", help="A/B new vs old instead of benchmark")
    ap.add_argument("--selfplay", action="store_true",
                    help="champion vs champion (shared market, ladder-like)")
    ap.add_argument("--match", action="store_true",
                    help="criterion suite: candidate vs opponent pool (both seatings, win-rate gate)")
    ap.add_argument("--vs", choices=MATCH_OPPONENTS + ("self",),
                    help="restrict --match to one opponent (default: whole pool)")
    ap.add_argument("--no-export", action="store_true", help="skip CSV/JSON export")
    ap.add_argument("--days", type=int, default=30,
                    help="truncate games to N days (phase stress-test); 30 = full season")
    args = ap.parse_args()

    seeds = args.seeds

    if args.match:
        if not seeds:
            seeds = MATCH_SEEDS_DEFAULT
        run_match(seeds, args.interval,
                  opponents=[args.vs] if args.vs else None)
        return

    if args.selfplay:
        if not seeds:
            seeds = list(range(12))
        run_selfplay(seeds, args.interval)
        return

    if args.ab:
        if not seeds:
            seeds = list(range(8))
        run_ab(seeds, args.interval)
        return

    if not seeds:
        # Interactive menu (like the reference tool) unless flags were given.
        has_cli = any(x in sys.argv[1:] for x in
                      ("--games", "--opponent", "--interval", "--seeds", "--days"))
        if not has_cli:
            print("\nSelect benchmark type:")
            print("  1. Quick         (30d, 20 games, ~2 min)")
            print("  2. Standard      (30d, 50 games, ~5 min)")
            print("  3. Full          (30d, 100 games, ~10 min)")
            print("  4. Extreme       (30d, 500 games, ~50 min)")
            print("  5. Early Game    (10d, 50 games, ~1 min)")
            print("  6. Mid Game      (15d, 33 games, ~1 min)")
            print("  7. Production    (20d, 25 games, ~1 min)")
            print("  8. Late Game     (25d, 20 games, ~1 min)")
            print("  9. Full Game     (30d, 17 games, ~1 min)")
            print(" 10. Stability     (30d, 33 games, ~2 min)")
            print(" 11. Deep Stability(30d, 83 games, ~5 min)")
            choice = input("Enter choice (1-11) [1]: ").strip() or "1"
            args.days, args.games = {
                "1": (30, 20), "2": (30, 50), "3": (30, 100), "4": (30, 500),
                "5": (10, 50), "6": (15, 33), "7": (20, 25), "8": (25, 20),
                "9": (30, 17), "10": (30, 33), "11": (30, 83),
            }.get(choice, (30, 20))
        games = args.games
        seed_list = None
    else:
        games = len(seeds)
        seed_list = seeds

    days = min(args.days, DEFAULT_SEASON_DAYS)
    if days < DEFAULT_SEASON_DAYS:
        print("\n== Running %d %d-day games vs '%s' (interval=%d) =="
              % (games, days, args.opponent, args.interval))
    else:
        print("\n== Running %d games vs '%s' (interval=%d) =="
              % (games, args.opponent, args.interval))
    t0 = time.time()
    results = []
    for i in range(games):
        seed = seed_list[i] if seed_list else i
        r = collect_game(seed, args.interval, args.opponent, max_days=days)
        results.append(r)
        print("  game %2d seed %-4d -> $%s (%s)  step %.2fms  %.1fs"
              % (i + 1, seed, format(r["our_score"], ",.0f"), r["result"],
                 r["avg_step_ms"], r["time_seconds"]), flush=True)
    total = time.time() - t0

    summary = _aggregate(results, games)
    summary["deterministic"] = seed_list is not None
    summary["opponent"] = args.opponent
    summary["interval"] = args.interval
    summary["days"] = days
    summary["total_time"] = total
    summary["per_game_results"] = [
        {"game": i + 1, "seed": r["seed"], "our_score": r["our_score"],
         "opp_score": r["opponent_score"], "result": r["result"], "profit": r["profit"]}
        for i, r in enumerate(results)
    ]

    _print_benchmark(summary, results, args.interval)
    _print_diagnostics(_diagnose(results))
    if not args.no_export:
        export(results, summary, "bench")


if __name__ == "__main__":
    main()
