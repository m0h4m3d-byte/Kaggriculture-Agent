"""
validate_production.py - Verify the production CHAMP_26 port reproduces the
ablation champion exactly.

For each seed, runs main.py (now with champion constants baked into
economy.py/livestock.py) vs starter and compares reward against the
ablation champ_26 record. Deterministic seeds => rewards must match exactly.

Usage: python analysis/validate_production.py [--seeds 0 1 ... 23]
"""

import argparse
import json
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

from kaggle_environments import make


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, nargs="+",
                    default=list(range(24)))
    args = ap.parse_args()

    ch = json.load(open(os.path.join(REPO, "analysis", "data",
                                     "ablation_champions.json")))
    expected = {g["seed"]: g["reward"]
                for g in ch if g["variant"] == "champ_26" and g["opponent"] == "starter"}

    from main import agent_function

    mismatches = []
    total = 0
    for seed in args.seeds:
        env = make("kaggriculture",
                   configuration={"episodeSteps": 720},
                   info={"seed": seed})
        env.run([agent_function, "starter"])
        reward = env.steps[-1][0]["reward"]
        exp = expected.get(seed)
        status = "OK" if reward == exp else "MISMATCH"
        if reward != exp:
            mismatches.append((seed, exp, reward))
        print("seed %3d  production=%9.0f  ablation=%9.0f  %s"
              % (seed, reward, exp, status), flush=True)
        total += 1

    print("\n%d seeds, %d mismatches" % (total, len(mismatches)))
    for seed, exp, got in mismatches:
        print("  seed %d: expected %s got %s" % (seed, exp, got))
    return 1 if mismatches else 0


if __name__ == "__main__":
    sys.exit(main())
