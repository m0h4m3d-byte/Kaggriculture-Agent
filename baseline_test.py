"""
baseline_test.py - Small controlled baseline test for the Phase-1 agent.

Runs the agent against built-in opponents and reports:
  - final reward, win/loss/tie
  - move / PASS / plant / water / harvest / sell counts
  - sell volume (units), buy order counts
  - invalid actions / errors
  - navigation success (did the farmer actually change position / reach tiles)
"""

import sys
from collections import Counter

from kaggle_environments import make

from main import agent_function

GAMES = 3
TURNS = 720

OPPONENTS = ["pass", "random", "starter"]

ACTION_LABELS = ["NORTH", "SOUTH", "EAST", "WEST", "PASS", "PLANT", "WATER",
                 "HARVEST", "DROP", "FERTILIZE", "DIG", "PICKUP", "PLACE",
                 "FEED", "CARE", "COLLECT_FERTILIZER", "BUILD_COOP", "BUILD_PASTURE"]


def classify_farmer(action):
    if not isinstance(action, dict):
        return "INVALID_FORMAT", 0
    farmer = action.get("farmer")
    if not isinstance(farmer, list) or not farmer:
        return "INVALID_FORMAT", 0
    op = farmer[0]
    if op not in ACTION_LABELS:
        return "UNKNOWN", 0
    return op, len(farmer) - 1


def run_one(opponent):
    env = make("kaggriculture", configuration={"episodeSteps": TURNS})
    env.run([agent_function, opponent])

    counts = Counter()
    sell_volume = 0
    buy_seed_volume = 0
    market_orders_issued = 0
    errors = []
    position_changes = 0
    prev_pos = None
    farmer_on_target = 0
    plant_observed = 0
    harvest_observed = 0
    total_steps = len(env.steps)

    for i, step in enumerate(env.steps):
        if not step or len(step) < 2:
            continue
        p0 = step[0]
        # Detect agent errors / invalid executions.
        status = getattr(p0, "status", None)
        err = getattr(p0, "error", None)
        if status == "ERROR" or (err and str(err) != "None"):
            errors.append(f"step {i}: status={status} error={err}")
        if getattr(p0, "reward", None) is None:
            continue

        obs = getattr(p0, "observation", None) or {}
        action = getattr(p0, "action", None)

        # Navigation: farmer position changing across steps = movement works.
        try:
            farm = obs.get("farms", [{}, {}])[0]
            pos = tuple(farm.get("farmer", (None, None)))
        except Exception:
            pos = None
        if pos and pos != (None, None):
            if prev_pos is not None and pos != prev_pos:
                position_changes += 1
            prev_pos = pos

        # Count plants/harvests observed on our own board.
        try:
            tiles = farm.get("tiles", [])
            plant_count = sum(
                1 for row in tiles for t in row
                if isinstance(t, dict) and t.get("kind") == "PLANT"
            )
            if plant_count > 0:
                plant_observed = max(plant_observed, plant_count)
        except Exception:
            pass

        if isinstance(action, dict):
            op, _ = classify_farmer(action)
            counts[op] += 1

            market = action.get("market", [])
            if isinstance(market, list):
                market_orders_issued += len(market)
                for order in market:
                    if not isinstance(order, list) or not order:
                        continue
                    if order[0] == "SELL" and len(order) >= 3 and isinstance(order[2], int):
                        sell_volume += order[2]
                    elif order[0] == "BUY_SEED" and len(order) >= 3 and isinstance(order[2], int):
                        buy_seed_volume += order[2]

    final = env.steps[-1]
    our_reward = final[0].reward if final[0].reward is not None else 0
    opp_reward = final[1].reward if final[1].reward is not None else 0
    if our_reward > opp_reward:
        result = "WIN"
    elif our_reward < opp_reward:
        result = "LOSS"
    else:
        result = "TIE"

    # Movement success proxy: did we ever plant and later harvest (a full cycle)?
    cycle_completed = counts["PLANT"] > 0 and counts["HARVEST"] > 0 and sell_volume > 0

    return {
        "opponent": opponent,
        "our_reward": our_reward,
        "opp_reward": opp_reward,
        "result": result,
        "moves": counts["NORTH"] + counts["SOUTH"] + counts["EAST"] + counts["WEST"],
        "pass": counts["PASS"],
        "plant": counts["PLANT"],
        "water": counts["WATER"],
        "harvest": counts["HARVEST"],
        "drop": counts["DROP"],
        "sell_volume": sell_volume,
        "buy_seed_volume": buy_seed_volume,
        "market_orders": market_orders_issued,
        "max_plants_seen": plant_observed,
        "position_changes": position_changes,
        "cycle_completed": cycle_completed,
        "errors": errors,
    }


def main():
    summary = []
    for opponent in OPPONENTS:
        print(f"\n=== Running {GAMES} games vs {opponent!r} ({TURNS} turns each) ===")
        for g in range(GAMES):
            r = run_one(opponent)
            r["game"] = g + 1
            summary.append(r)
            err_str = f" | ERRORS: {len(r['errors'])}" if r["errors"] else " | errors: 0"
            print(
                f"  game {g+1}: {r['result']}  us=${r['our_reward']:,.0f} vs {r['opponent']}=${r['opp_reward']:,.0f}"
                f"  move={r['moves']} pass={r['pass']} plant={r['plant']} water={r['water']}"
                f" harvest={r['harvest']} sellVol={r['sell_volume']}"
                f" navChanges={r['position_changes']} cycle={'Y' if r['cycle_completed'] else 'N'}"
                f"{err_str}"
            )

    print("\n\n================ AGGREGATE (avg per game) ================")
    for opponent in OPPONENTS:
        rows = [r for r in summary if r["opponent"] == opponent]
        if not rows:
            continue
        n = len(rows)
        wins = sum(1 for r in rows if r["result"] == "WIN")
        losses = sum(1 for r in rows if r["result"] == "LOSS")
        avg = lambda key: sum(r[key] for r in rows) / n
        err_total = sum(len(r["errors"]) for r in rows)
        all_cycles = all(r["cycle_completed"] for r in rows)
        print(f"vs {opponent!r}: {wins}W/{losses}L/{n-wins-losses}T  "
              f"reward={avg('our_reward'):,.0f}  move={avg('moves'):.0f}  pass={avg('pass'):.0f}  "
              f"plant={avg('plant'):.0f}  water={avg('water'):.0f}  harvest={avg('harvest'):.0f}  "
              f"drop={avg('drop'):.0f}  sellVol={avg('sell_volume'):.0f}  "
              f"buySeed={avg('buy_seed_volume'):.0f}  navChanges={avg('position_changes'):.0f}  "
              f"errors={err_total}  cycleCompleted={all_cycles}")

    print("\n---- Full error details ----")
    for r in summary:
        if r["errors"]:
            print(f"vs {r['opponent']} game {r['game']}:")
            for e in r["errors"][:10]:
                print("   ", e)
    print("\nDONE")


if __name__ == "__main__":
    main()
