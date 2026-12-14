"""
head_to_head.py - Our agent (Kaggriculture/) vs a local rival agent, both in
the same shared market, both seatings. Prints compact per-game results to
stdout; writes no files.
"""

import argparse
import importlib.util
import os
import sys
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
RIVAL_DIR = os.environ.get("KAG_RIVAL_DIR", "")


def load_agent(path):
    spec = importlib.util.spec_from_file_location("agent_mod_" + str(abs(hash(path)) % 10**9), path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod.agent_function


def run_game(ours, theirs, seed, swap):
    from kaggle_environments import make
    env = make("kaggriculture",
               configuration={"episodeSteps": 720},
               info={"seed": seed})
    env.reset(2)
    while not env.done:
        a = []
        for seat in (0, 1):
            if env.state[seat]["status"] != "ACTIVE":
                a.append({"farmer": ["PASS"], "hands": [], "market": []})
                continue
            obs = env.state[seat]["observation"]
            fn = theirs if (seat == 0) == swap else ours
            a.append(fn(obs))
        env.step(a)
    r0 = env.steps[-1][0]["reward"]
    r1 = env.steps[-1][1]["reward"]
    our_s, their_s = (r0, r1) if not swap else (r1, r0)
    return our_s, their_s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, nargs="+", default=list(range(8)),
                    help="deterministic seeds (both seatings each)")
    ap.add_argument("--swap", action="store_true",
                    help="only the flipped seating (rival at seat 0)")
    ap.add_argument("--rival-dir", default=RIVAL_DIR,
                    help="folder holding the rival agent's main.py "
                         "(default: the KAG_RIVAL_DIR environment variable)")
    args = ap.parse_args()
    if not args.rival_dir:
        ap.error("--rival-dir is required (or set KAG_RIVAL_DIR)")

    ours = load_agent(os.path.join(ROOT, "main.py"))
    theirs = load_agent(os.path.join(args.rival_dir, "main.py"))

    rows = []
    t0 = time.perf_counter()
    for seed in args.seeds:
        for swap in (False, True):
            if args.swap and not swap:
                continue
            tag = "S0" if not swap else "S1"
            our_s, their_s = run_game(ours, theirs, seed, swap)
            res = "WIN" if our_s > their_s else ("LOSS" if our_s < their_s else "TIE")
            rows.append((seed, tag, our_s, their_s, res))
            print("  seed %-2d seat %s -> us $%s vs rival $%s  %s"
                  % (seed, tag, format(our_s, ",.0f"), format(their_s, ",.0f"), res),
                  flush=True)

    wins = sum(1 for r in rows if r[4] == "WIN")
    losses = sum(1 for r in rows if r[4] == "LOSS")
    ties = len(rows) - wins - losses
    ours_avg = sum(r[2] for r in rows) / len(rows)
    their_avg = sum(r[3] for r in rows) / len(rows)
    margins = [r[2] - r[3] for r in rows]
    print("\n== HEAD-TO-HEAD (%d games, %.1fs) ==" % (len(rows), time.perf_counter() - t0))
    print("  us $%s avg   vs   rival $%s avg" % (format(ours_avg, ",.0f"), format(their_avg, ",.0f")))
    print("  wins=%d  losses=%d  ties=%d   (%.0f%% win rate)"
          % (wins, losses, ties, 100.0 * wins / len(rows)))
    print("  best margin %+s   worst margin %+s"
          % (format(max(margins), ",.0f"), format(min(margins), ",.0f")))


if __name__ == "__main__":
    main()