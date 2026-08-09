"""
benchmark.py - Official reproducible benchmark harness for Kaggriculture agents.

This is the single standard used to judge every variant/capability experiment.

Tiers
-----
Quick      20 games
Standard   50 games
Full      100 games
Extreme   500 games

Each game is always 720 turns. If --seeds is supplied it is used verbatim
(otherwise a deterministic seed list of the tier's length is used), so any
two experiments can share the exact same seed set for fair comparison.

Modes
-----
solo  run one or two variants against a fixed opponent over the same seeds:
          python analysis/benchmark.py --mode solo --variant "" --opponent pass --tier standard
head  head-to-head A vs B: every seed is played TWICE, once on each side
      (A p0 vs B p1, then A p1 vs B p0), and both agents are scored over both
      seatings so position (p0/p1) bias cancels out:
          python analysis/benchmark.py --mode head --variant fert_timing --variant-b "" --tier standard

Exports (written to --out, default analysis/data/bench):
  benchmark_results_YYYYMMDD_HHMMSS.csv     one CSV row per game
  benchmark_summary_YYYYMMDD_HHMMSS.json    full report (per-agent metrics,
                                            side splits, best/worst games,
                                            per-action analysis)
Progress (game, seed, side, scores, outcome, per-game time, ETA) is printed
as a benchmark runs.
"""

import argparse
import csv
import json
import os
import sys
import statistics
import time
from collections import Counter
from datetime import datetime

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "analysis"))

from kaggle_environments import make

from run_ablation import apply_variant, restore_variant

TURNS = 720
STARTING_MONEY = 3000
TIERS = {"quick": 20, "standard": 50, "full": 100, "extreme": 500}
BUILTIN = ("pass", "random", "starter")
PERCENTILES = ((0.10, "p10"), (0.25, "p25"), (0.50, "p50"), (0.75, "p75"), (0.90, "p90"))


def make_wrapper(variant):
    def wrapped(obs):
        saved = apply_variant(variant) if variant else {}
        try:
            from main import agent_function
            return agent_function(obs)
        finally:
            restore_variant(saved)
    return wrapped


def _resolve(agent):
    return agent if agent in BUILTIN else make_wrapper(agent)


def play_game(variants, seed):
    """One 720-turn game between two variants. Returns {side: record}."""
    env = make("kaggriculture",
               configuration={"episodeSteps": TURNS},
               info={"seed": seed})
    env.run([_resolve(variants[0]), _resolve(variants[1])])
    steps = env.steps
    final = steps[-1]
    records = {}
    for i in (0, 1):
        f = final[i]
        obs = f["observation"]
        farms = obs.get("farms") or []
        score = f.get("reward")
        if score is None:
            score = farms[i].get("money", 0) if len(farms) > i else 0
        of = final[1 - i]["observation"].get("farms") or []
        opp = final[1 - i].get("reward")
        if opp is None:
            opp = of[1 - i].get("money", 0) if len(of) > 1 - i else 0
        score, opp = float(score), float(opp)
        outcome = "win" if score > opp else ("loss" if score < opp else "tie")
        actions = Counter()
        market_actions = Counter()
        for st in steps:
            a = st[i].get("action") or {}
            for u in [a.get("farmer")] + list(a.get("hands") or []):
                if isinstance(u, list) and u:
                    actions[u[0]] += 1
            for o in a.get("market") or []:
                if isinstance(o, list) and o:
                    market_actions[o[0]] += 1
        records[i] = {
            "side": i,
            "variant": variants[i],
            "opponent": variants[1 - i],
            "seed": seed,
            "score": float(round(score, 1)),
            "opp_score": float(round(opp, 1)),
            "outcome": outcome,
            "margin": float(round(score - opp, 1)),
            "profit": float(round(score - STARTING_MONEY, 1)),
            "status": final[i].get("status", "ACTIVE"),
            "actions": dict(actions),
            "market_actions": dict(market_actions),
        }
    return records


def _pct(vals, p):
    if not vals:
        return 0.0
    s = sorted(float(v) for v in vals)
    n = len(s)
    return s[max(0, min(n - 1, int(round(p * n)) - 1))]


def _actions_avg(records, key="actions"):
    keys = sorted({k for r in records for k in (r.get(key) or {})})
    out = {}
    for k in keys:
        out[k] = round(statistics.mean((r.get(key) or {}).get(k, 0) for r in records), 3)
    return out


def _trend_windows(records, windows=5):
    """Perf trend: split the (seed-sorted) records into N consecutive windows."""
    recs = sorted(records, key=lambda r: (r["seed"], r["side"]))
    n = len(recs)
    if n < 2:
        windows = 1
    out = []
    for w in range(windows):
        chunk = recs[w * n // windows:(w + 1) * n // windows]
        if not chunk:
            continue
        wins = sum(1 for r in chunk if r["outcome"] == "win")
        out.append({
            "window": w + 1,
            "games": len(chunk),
            "win_rate": round(wins / len(chunk), 4),
            "avg_score": round(statistics.mean(r["score"] for r in chunk), 1),
            "avg_margin": round(statistics.mean(r["margin"] for r in chunk), 1),
            "avg_profit": round(statistics.mean(r["profit"] for r in chunk), 1),
            "seeds": [r["seed"] for r in chunk],
        })
    return out


def summarize_agent(records, variant):
    n = len(records)
    scores = [r["score"] for r in records]
    profits = [r["profit"] for r in records]
    margins = [r["margin"] for r in records]
    win_margins = [r["margin"] for r in records if r["outcome"] == "win"]
    opps = [r["opp_score"] for r in records]
    wins = sum(1 for r in records if r["outcome"] == "win")
    losses = sum(1 for r in records if r["outcome"] == "loss")
    ties = sum(1 for r in records if r["outcome"] == "tie")
    side = {0: [0, 0], 1: [0, 0]}  # side -> [played, won]
    for r in records:
        side[r["side"]][0] += 1
        if r["outcome"] == "win":
            side[r["side"]][1] += 1
    ferts = [(r["actions"] or {}).get("FERTILIZE", 0) for r in records]
    fert_games = sum(1 for f in ferts if f > 0)
    return {
        "variant": variant,
        "games": n,
        "wins": wins,
        "losses": losses,
        "ties": ties,
        "win_rate": round(wins / n, 4) if n else 0.0,
        "loss_rate": round(losses / n, 4) if n else 0.0,
        "tie_rate": round(ties / n, 4) if n else 0.0,
        "score": {
            "average": round(statistics.mean(scores), 1),
            "median": round(statistics.median(scores), 1),
            "best": round(max(scores), 1),
            "worst": round(min(scores), 1),
            "std": round(statistics.pstdev(scores), 1) if n > 1 else 0.0,
            **{key: round(_pct(scores, p), 1) for p, key in PERCENTILES},
        },
        "profit": {
            "average": round(statistics.mean(profits), 1),
            "best": round(max(profits), 1),
            "worst": round(min(profits), 1),
            "total": round(sum(profits), 1),
        },
        "opponent_mean_score": round(statistics.mean(opps), 1),
        "opponent": {
            "mean_score": round(statistics.mean(opps), 1),
            "best_score": round(max(opps), 1) if opps else None,
            "worst_score": round(min(opps), 1) if opps else None,
        },
        "margin": {
            "average": round(statistics.mean(margins), 1),
            "median": round(statistics.median(margins), 1),
            "best": round(max(margins), 1),
            "worst": round(min(margins), 1),
            "avg_winning_margin": round(statistics.mean(win_margins), 1) if win_margins else None,
            "median_winning_margin": round(statistics.median(win_margins), 1) if win_margins else None,
            "min_winning_margin": round(min(win_margins), 1) if win_margins else None,
        },
        "side_win_rate": {
            "p0": round(side[0][1] / side[0][0], 3) if side[0][0] else None,
            "p1": round(side[1][1] / side[1][0], 3) if side[1][0] else None,
        },
        "actions_avg": _actions_avg(records),
        "has_market_data": any(r.get("market_actions") for r in records),
        "market_actions_avg": _actions_avg(records, "market_actions"),
        "behavior": {
            "fert_used_games": fert_games,
            "fert_used_pct": round(fert_games / n, 4) if n else 0.0,
            "fert_total": int(sum(ferts)),
            "fert_avg_per_game": round(statistics.mean(ferts), 3) if ferts else 0.0,
        },
        "trend": _trend_windows(records),
        "best_games": sorted(records, key=lambda r: r["score"], reverse=True)[:5],
        "worst_games": sorted(records, key=lambda r: r["score"])[:5],
    }


def _fmt(v):
    return "None" if v is None else ("%.3f" % v if isinstance(v, float) else str(v))


def _variant_label(name):
    return name if name else "<CHAMP-27/default>"


def render_report(report, csv_path=None, json_path=None, elapsed=0.0):
    """Build the rich, self-contained console report from an existing report
    dict. Never re-runs games; only aggregates data already collected."""
    lines = ["=" * 80,
             "BENCHMARK  %s  (mode=%s, tier=%s)" % (report["tag"] or "-",
                                                    report["mode"], report["tier"]),
             "total_games=%d  seed_count=%d  errors=%d  turns/game=%d%s" % (
                 report["total_games"], report["seed_count"], report["errors"],
                 report.get("turns_per_game", TURNS),
                 ("  runtime=%.0fs" % elapsed) if elapsed else ""),
             "=" * 80]
    reports = report["reports"]
    names = list(reports.keys())

    for name, agg in reports.items():
        sc, mg, pf = agg["score"], agg["margin"], agg["profit"]
        op, bh = agg["opponent"], agg["behavior"]
        lines += ["",
                  "-" * 80,
                  "AGENT variant=%s  (%d games)" % (_variant_label(name), agg["games"]),
                  "-" * 80]

        # 1. record summary
        lines.append("1) Record")
        lines.append("   Wins %-4d  Losses %-4d  Ties %-4d" % (agg["wins"], agg["losses"], agg["ties"]))
        lines.append("   win_rate=%s  loss_rate=%s  tie_rate=%s"
                     % (_fmt(agg["win_rate"]), _fmt(agg["loss_rate"]), _fmt(agg["tie_rate"])))

        # 2. score stats
        lines.append("2) Score")
        lines.append("   avg %s  median %s  best %s  worst %s  std %s"
                     % (sc["average"], sc["median"], sc["best"], sc["worst"], sc["std"]))
        lines.append("   p10 %s  p25 %s  p50 %s  p75 %s  p90 %s" % tuple(
            sc[k] for k in ("p10", "p25", "p50", "p75", "p90")))

        # 3. profit
        lines.append("3) Profit")
        lines.append("   avg %s  best %s  worst %s  total %s"
                     % (pf["average"], pf["best"], pf["worst"], pf["total"]))

        # 4. opponent
        lines.append("4) Opponent")
        lines.append("   mean %s  best %s  worst %s"
                     % (_fmt(op["mean_score"]), _fmt(op["best_score"]), _fmt(op["worst_score"])))

        # 5. margin
        lines.append("5) Margin")
        lines.append("   avg %s  median %s  best %s  worst %s"
                     % (mg["average"], mg["median"], mg["best"], mg["worst"]))
        lines.append("   avg_win %s  median_win %s  min_win %s"
                     % (mg["avg_winning_margin"], mg["median_winning_margin"],
                        mg["min_winning_margin"]))

        # 6. side bias
        sw = agg["side_win_rate"]
        lines.append("6) Side / position")
        lines.append("   p0 win rate %s  p1 win rate %s" % (_fmt(sw["p0"]), _fmt(sw["p1"])))

        # 7. behavior / actions
        lines.append("7) Behavior")
        lines.append("   FERTILIZE used in %d/%d games  (total %s, avg %s/game)"
                     % (bh["fert_used_games"], agg["games"], bh["fert_total"],
                        bh["fert_avg_per_game"]))
        if bh["fert_used_pct"]:
            lines.append("   FERTILIZE-on rate %.1f%%" % (bh["fert_used_pct"] * 100))

        # 8. crop / market analysis (only what raw data holds)
        lines.append("8) Action / market")
        if agg.get("has_market_data"):
            mkt = agg["market_actions_avg"] or {}
            lines.append("   MARKET orders avg/game:")
            for a, v in sorted(mkt.items()):
                lines.append("     %-14s %s" % (a, v))
        else:
            lines.append("   (no per-order market data recorded in this run; only unit actions)")
        lines.append("   Unit-action avg/game:")
        for a, v in sorted((agg["actions_avg"] or {}).items(), key=lambda kv: -kv[1]):
            lines.append("     %-14s %s" % (a, v))

        # 11. performance trend
        lines.append("11) Performance trend (seed-ordered windows)")
        for t in agg["trend"]:
            lines.append("   window %d  games %d  win_rate %s  avg_score %s  avg_margin %s"
                         % (t["window"], t["games"], _fmt(t["win_rate"]),
                            t["avg_score"], t["avg_margin"]))

        # best/worst games
        lines.append("Best 5 games (seed, side, score, opp, profit, outcome, margin):")
        for r in agg["best_games"]:
            lines.append("   seed %-3d side %d  score %8s  opp %8s  profit %8s  %-5s  m %7s"
                         % (r["seed"], r["side"], r["score"], r["opp_score"],
                            r["profit"], r["outcome"], r["margin"]))
        lines.append("Worst 5 games:")
        for r in agg["worst_games"]:
            lines.append("   seed %-3d side %d  score %8s  opp %8s  profit %8s  %-5s  m %7s"
                         % (r["seed"], r["side"], r["score"], r["opp_score"],
                            r["profit"], r["outcome"], r["margin"]))

    if len(names) == 2 and report["mode"] == "head":
        lines += _render_comparison(reports[names[0]], reports[names[1]])

    lines.append("\n Exports:")
    if csv_path:
        lines.append("   %s" % csv_path)
    if json_path:
        lines.append("   %s" % json_path)
    return "\n".join(lines)


def _render_comparison(a, b):
    """Structured head-to-head comparison of two agents. Data only; no verdicts."""
    lines = ["", "=" * 80,
             "HEAD-TO-HEAD COMPARISON (data only)",
             "=" * 80]
    av, bv = _variant_label(a["variant"]), _variant_label(b["variant"])
    def row(label, af, bf):
        lines.append("  %-28s %12s %12s" % (label, af, bf))
    row("variant", av, bv)
    row("games", a["games"], b["games"])
    row("wins", a["wins"], b["wins"])
    row("losses", a["losses"], b["losses"])
    row("ties", a["ties"], b["ties"])
    row("win_rate", _fmt(a["win_rate"]), _fmt(b["win_rate"]))
    row("avg score", a["score"]["average"], b["score"]["average"])
    row("median score", a["score"]["median"], b["score"]["median"])
    row("avg margin", a["margin"]["average"], b["margin"]["average"])
    row("avg profit", a["profit"]["average"], b["profit"]["average"])
    row("total profit", a["profit"]["total"], b["profit"]["total"])
    row("opponent mean", a["opponent"]["mean_score"], b["opponent"]["mean_score"])
    row("p0 win rate", a["side_win_rate"]["p0"], b["side_win_rate"]["p0"])
    row("p1 win rate", a["side_win_rate"]["p1"], b["side_win_rate"]["p1"])
    row("FERTILIZE games", a["behavior"]["fert_used_games"], b["behavior"]["fert_used_games"])
    row("FERTILIZE total", a["behavior"]["fert_total"], b["behavior"]["fert_total"])
    row("FERTILIZE avg/game", a["behavior"]["fert_avg_per_game"], b["behavior"]["fert_avg_per_game"])
    lines.append("")

    lines.append("-- Behavioral Change (capability changed agent behavior?) --")
    lines.append("   %s: FERTILIZE in %d/%d games (%.1f%%).  %s: FERTILIZE in %d/%d games (%.1f%%)."
                 % (av, a["behavior"]["fert_used_games"], a["games"],
                    a["behavior"]["fert_used_pct"] * 100,
                    bv, b["behavior"]["fert_used_games"], b["games"],
                    b["behavior"]["fert_used_pct"] * 100))

    lines.append("-- Competitive Effect (wins / margins / position) --")
    lines.append("   win rate  %s vs %s     avg margin  %s vs %s"
                 % (_fmt(a["win_rate"]), _fmt(b["win_rate"]),
                    a["margin"]["average"], b["margin"]["average"]))
    lines.append("   p0/p1     %s/%s vs %s/%s"
                 % (_fmt(a["side_win_rate"]["p0"]), _fmt(a["side_win_rate"]["p1"]),
                    _fmt(b["side_win_rate"]["p0"]), _fmt(b["side_win_rate"]["p1"])))

    lines.append("-- Economic Effect (wealth / profitability) --")
    lines.append("   avg score %s vs %s   avg profit %s vs %s   total profit %s vs %s"
                 % (a["score"]["average"], b["score"]["average"],
                    a["profit"]["average"], b["profit"]["average"],
                    a["profit"]["total"], b["profit"]["total"]))
    lines.append("")
    lines.append("NOTE: no metric above carries a pass/fail verdict on its own;")
    lines.append("interpretation is left to the analyst.")
    return lines


def run(mode, variants, seeds, tier, opponent="pass", tag="", out_dir=None):
    """Execute the benchmark. Returns the report dict (and persists files).

    solo: every variant in `variants` plays every seed against `opponent`.
    head: variants[0] vs variants[1] on every seed, both seatings."""
    t_start = time.time()
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir = out_dir or os.path.join(REPO, "analysis", "data", "bench")
    os.makedirs(out_dir, exist_ok=True)

    seeds = list(seeds) if seeds else list(range(TIERS[tier]))
    if not seeds:
        raise SystemExit("no seeds to run")

    total_seats = len(seeds) * (2 if mode == "head" else len(variants))
    games, done, errors = [], 0, 0

    def play(v0, v1, seed, label):
        nonlocal done, errors
        t0 = time.time()
        recs = play_game((v0, v1), seed)
        dt = time.time() - t0
        for side, r in recs.items():
            # solo: only the candidate's side is a real variant record; the
            # built-in opponent's record is noise. head: both sides are variants.
            if mode != "head" and side != 0:
                continue
            r.update({"mode": mode, "tag": tag, "tier": tier, "duration_s": round(dt, 2)})
            if r["status"] not in ("ACTIVE", "DONE"):
                errors += 1
            games.append(r)
        done += 1
        speed = (time.time() - t_start) / max(1, done)
        eta = speed * (total_seats - done)
        r0 = recs[0]
        print("  [%2d/%d] seed %3d %s  %-6s %s  %8.0f vs %-8.0f  %s  (%.1fs, ETA %.0fs)"
              % (done, total_seats, seed, label, (v0 if v0 != opponent else "OPP"),
                 r0["outcome"], r0["score"], r0["opp_score"],
                 recs[0]["status"], dt, eta), flush=True)

    if mode == "head":
        a, b = variants[0], variants[1]
        for seed in seeds:
            play(a, b, seed, "p0")
            play(b, a, seed, "p1")
    else:
        for v in variants:
            for seed in seeds:
                play(v, opponent, seed, "solo")

    by_variant = {}
    for r in games:
        by_variant.setdefault(r["variant"], []).append(r)

    reports = {v: summarize_agent(recs, v) for v, recs in by_variant.items()}
    report = {
        "generated_at": datetime.now().isoformat(),
        "mode": mode,
        "tag": tag or "",
        "tier": tier,
        "seed_count": len(seeds),
        "total_games": len(games),
        "turns_per_game": TURNS,
        "errors": errors,
        "opponent": opponent,
        "reports": reports,
        "raw_games": games,
    }

    # Exports ----------------------------------------------------------------
    csv_path = os.path.join(out_dir, "benchmark_results_%s.csv" % ts)
    with open(csv_path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["game_id", "mode", "tag", "tier", "seed", "side", "variant",
                    "opponent", "score", "opp_score", "outcome", "margin",
                    "profit", "duration_s", "status", "fertile", "actions",
                    "market_actions"])
        for i, r in enumerate(games):
            w.writerow([i + 1, r["mode"], r["tag"], r["tier"], r["seed"], r["side"],
                        r["variant"], r["opponent"], int(r["score"]), int(r["opp_score"]),
                        r["outcome"], r["margin"], r["profit"], r["duration_s"],
                        r["status"], (r["actions"] or {}).get("FERTILIZE", 0),
                        json.dumps(r["actions"], separators=(",", ":")),
                        json.dumps(r.get("market_actions") or {}, separators=(",", ":"))])

    json_path = os.path.join(out_dir, "benchmark_summary_%s.json" % ts)
    with open(json_path, "w") as f:
        json.dump(report, f, indent=1)

    print(render_report(report, csv_path, json_path, time.time() - t_start))
    return report


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--mode", choices=("solo", "head"), default=None)
    ap.add_argument("--variant", dest="variant_a", default="",
                    help="solo candidate, or head agent A ('' = champion)")
    ap.add_argument("--variant-b", dest="variant_b", default="",
                    help="head agent B ('' = champion)")
    ap.add_argument("--opponent", choices=BUILTIN, default="pass")
    ap.add_argument("--tier", choices=tuple(TIERS.keys()), default="standard")
    ap.add_argument("--seeds", type=int, nargs="+", default=None)
    ap.add_argument("--tag", default="")
    ap.add_argument("--out", dest="out_dir", default=None)
    ap.add_argument("--report", dest="report_path", default=None,
                    help="REBUILD the rich report from an existing "
                         "benchmark_summary_*.json WITHOUT replaying games.")
    args = ap.parse_args()

    if args.report_path:
        with open(args.report_path, encoding="utf-8") as f:
            report = json.load(f)
        by_variant, games = {}, report.get("raw_games") or []
        for r in games:
            by_variant.setdefault(r["variant"], []).append(r)
        report["reports"] = {v: summarize_agent(recs, v)
                             for v, recs in by_variant.items()}
        report["errors"] = sum(1 for r in games
                               if r.get("status") not in ("ACTIVE", "DONE"))
        print(render_report(report, elapsed=0.0))
        json_path = (args.out_dir or os.path.dirname(args.report_path)
                     or os.path.join(REPO, "analysis", "data", "bench"))
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        json_path = os.path.join(json_path, "benchmark_rerender_%s.json" % ts)
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=1)
        print("\n Rendered report saved: %s" % json_path)
        return

    if not args.mode:
        ap.error("--mode is required unless --report is used")

    if not args.seeds:
        seeds = list(range(TIERS[args.tier]))
    else:
        seeds = args.seeds

    if args.mode == "head":
        variants = [args.variant_a, args.variant_b]
    else:
        variants = [args.variant_a]
        if args.variant_b:
            variants.append(args.variant_b)

    run(mode=args.mode, variants=variants, opponent=args.opponent,
        seeds=seeds, tier=args.tier, tag=args.tag, out_dir=args.out_dir)


if __name__ == "__main__":
    main()