"""
run_competitive.py - Head-to-head competitive evaluation (Phase 2).

Runs a candidate config vs a champion config in the SAME game (shared dynamic
market, exactly like the Kaggle ladder) over multiple deterministic seeds, and
reports the competitive metrics:

  1. WIN PROBABILITY  - wins / losses / ties / win rate
  2. WIN MARGIN       - average coin advantage when winning
  3. CONSISTENCY      - spread of results across seeds (std, min, max, median)
  4. PROFITABILITY    - average final money + per-subsystem revenue/cost (ledger)

Each player's agent wrapper applies its variant's constant patch for the
duration of that player's own action call, so two different configs can
coexist in one game (single-threaded env: agents are called alternately).

Candidates reuse the run_ablation variant scheme (monkeypatched module
constants only; production code is never modified at runtime).

Usage:
  python analysis/run_competitive.py --candidate champ_26 --opponent champ_26 \
      --seeds 0 1 ... 23 --tag sanity
  python analysis/run_competitive.py --candidate melon_high --opponent champ_26 \
      --seeds 0 ... 23 --tag melon_high_vs_champ
"""

import argparse
import json
import os
import sys
import statistics
import time
from collections import Counter

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "analysis"))

from kaggle_environments import make

from run_ablation import apply_variant, restore_variant, fast_ledger


def scan_starvation(steps):
    """Per-player starvation telemetry from step observations.

    Returns for each player:
      escapes_mid   - animals lost to 2+ consecutive unfed days before day 27
                      (genuine starvation cascades)
      escapes_late  - animals lost in the final 3 days (season wind-down)
      unfed_days    - animal-days where consecutive_unfed >= 1
      max_unfed     - worst unfed streak seen (2 = escape point)
    """
    counts = {}
    prev_animals = [{}, {}]
    for st in steps:
        day = st[0]["observation"]["day"]
        for pid in range(2):
            farm = st[pid]["observation"]["farms"][pid]
            tiles = farm["tiles"]
            cur = {}
            for y, row in enumerate(tiles):
                for x, tile in enumerate(row):
                    if isinstance(tile, dict) and "animal" in tile:
                        cur[(y, x)] = tile
            info = counts.setdefault(pid, {
                "escapes_mid": 0, "escapes_late": 0, "unfed_days": 0,
                "max_unfed": 0})
            prev = prev_animals[pid]
            for key in list(prev):
                if key not in cur:
                    t = tiles[key[0]][key[1]]
                    if isinstance(t, dict) and t.get("kind", "").startswith(("COOP", "PASTURE")):
                        late = day >= 27
                        info["escapes_late" if late else "escapes_mid"] += 1
                    elif t is None:
                        info["escapes_mid"] += 1  # structure lost entirely
            for key, t in cur.items():
                unfed = t.get("consecutive_unfed", 0)
                if unfed > 0:
                    info["unfed_days"] += 1
                if unfed > info["max_unfed"]:
                    info["max_unfed"] = unfed
            prev_animals[pid] = cur
    return counts


def play(candidate: str, opponent: str, seed: int):
    """One 720-turn game: candidate (p0) vs opponent (p1). Returns metrics."""
    from main import agent_function

    def make_wrapper(variant: str):
        def wrapped(obs):
            saved = apply_variant(variant) if variant else {}
            try:
                return agent_function(obs)
            finally:
                restore_variant(saved)
        return wrapped

    env = make("kaggriculture",
               configuration={"episodeSteps": 720},
               info={"seed": seed})
    p1_agent = opponent if opponent in ("starter", "random", "pass") \
        else make_wrapper(opponent)
    env.run([make_wrapper(candidate), p1_agent])
    steps = env.steps
    final = steps[-1]

    r0 = final[0]["reward"]
    r1 = final[1]["reward"]
    if r0 is None:
        r0 = final[0]["observation"]["farms"][0]["money"]
    if r1 is None:
        r1 = final[1]["observation"]["farms"][1]["money"]

    outcome = "p0" if r0 > r1 else ("p1" if r1 > r0 else "tie")

    liq0 = sum(n * final[0]["observation"]["market"]["prices"].get(k, 0)
               for k, n in final[0]["observation"]["private"]["shed"].items())
    liq1 = sum(n * final[1]["observation"]["market"]["prices"].get(k, 0)
               for k, n in final[1]["observation"]["private"]["shed"].items())

    recs = fast_ledger(steps, player=0)
    sell_sum, sell_cnt = {}, {}
    for r in recs:
        if r["op"] == "SELL":
            sell_sum[r["item"]] = sell_sum.get(r["item"], 0) + r["price"]
            sell_cnt[r["item"]] = sell_cnt.get(r["item"], 0) + 1
    avg_sell_p0 = {k: round(sell_sum[k] / sell_cnt[k], 1) for k in sell_cnt}

    starv = scan_starvation(steps)

    return {
        "candidate": candidate, "opponent": opponent, "seed": seed,
        "reward_p0": r0, "reward_p1": r1, "outcome": outcome,
        "margin": abs(r0 - r1),
        "liquidation_p0": liq0, "liquidation_p1": liq1,
        "avg_sell_p0": avg_sell_p0,
        "starv_p0": starv.get(0, {}), "starv_p1": starv.get(1, {}),
    }


def aggregate(results):
    wins = sum(1 for r in results if r["outcome"] == "p0")
    losses = sum(1 for r in results if r["outcome"] == "p1")
    ties = sum(1 for r in results if r["outcome"] == "tie")
    n = len(results)
    r0 = [r["reward_p0"] for r in results]
    r1 = [r["reward_p1"] for r in results]
    margins = [r["margin"] for r in results]
    win_margins = [r["margin"] for r in results if r["outcome"] == "p0"]
    avg_sell = {}
    for item in ("MELON", "EGG", "MILK", "WHEAT", "FERTILIZER"):
        vals = [r["avg_sell_p0"].get(item) for r in results
                if r["avg_sell_p0"].get(item)]
        if vals:
            avg_sell[item] = round(statistics.mean(vals), 1)
    return {
        "games": n, "wins": wins, "losses": losses, "ties": ties,
        "win_rate": wins / n if n else 0.0,
        "loss_rate": losses / n if n else 0.0,
        "avg_money_p0": statistics.mean(r0) if r0 else 0.0,
        "avg_money_p1": statistics.mean(r1) if r1 else 0.0,
        "median_money_p0": statistics.median(r0) if r0 else 0.0,
        "min_money_p0": min(r0) if r0 else 0.0,
        "max_money_p0": max(r0) if r0 else 0.0,
        "std_money_p0": statistics.pstdev(r0) if n > 1 else 0.0,
        "p10_money_p0": sorted(r0)[int(round(0.1 * n)) - 1] if n > 9 else 0.0,
        "avg_margin": statistics.mean(margins) if margins else 0.0,
        "avg_winning_margin": statistics.mean(win_margins) if win_margins else 0.0,
        "avg_liquidation_p0": statistics.mean(r["liquidation_p0"] for r in results),
        "avg_liquidation_p1": statistics.mean(r["liquidation_p1"] for r in results),
        "avg_sell_p0": avg_sell,
        "starv_p0": {k: statistics.mean([g["starv_p0"].get(k, 0) for g in results])
                     for k in ("escapes_mid", "escapes_late", "unfed_days", "max_unfed")},
        "starv_p1": {k: statistics.mean([g["starv_p1"].get(k, 0) for g in results])
                     for k in ("escapes_mid", "escapes_late", "unfed_days", "max_unfed")},
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--candidate", required=True)
    ap.add_argument("--opponent", required=True, default="champ_26")
    ap.add_argument("--seeds", type=int, nargs="+", required=True)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--out")
    args = ap.parse_args()

    out = args.out or os.path.join(REPO, "analysis", "data",
                                   "head2head_%s.json" % args.tag)
    if os.path.exists(out):
        data = json.load(open(out))
        results = data.get("games", []) if isinstance(data, dict) else data
    else:
        results = []
    done = {(r["candidate"], r["opponent"], r["seed"]) for r in results}

    t0 = time.time()
    for seed in args.seeds:
        if (args.candidate, args.opponent, seed) in done:
            continue
        t1 = time.time()
        g = play(args.candidate, args.opponent, seed)
        results.append(g)
        json.dump(results, open(out, "w"))
        print("  %-14s vs %-10s seed %3d  p0=%7.0f p1=%7.0f  %s  (%.1fs)"
              % (args.candidate, args.opponent, seed,
                 g["reward_p0"], g["reward_p1"], g["outcome"], time.time() - t1),
              flush=True)

    agg = aggregate(results)
    print("\n=== %s vs %s (%d games) ===" % (args.candidate, args.opponent, agg["games"]))
    for k, v in agg.items():
        print("  %-22s %s" % (k, round(v, 1) if isinstance(v, float) else v))
    print("total_time=%.0fs" % (time.time() - t0))
    json.dump({"games": results, "summary": agg},
              open(out, "w"), indent=1)


if __name__ == "__main__":
    main()
