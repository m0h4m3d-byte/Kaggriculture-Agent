"""
benchmark.py - Interactive launcher for the Kaggriculture benchmark harness.

Run from anywhere in the project:

    python benchmark.py

You are walked through the benchmark configuration interactively, then the
real harness (analysis/benchmark.py) is invoked with the equivalent flags.

All command-line flags accepted by benchmark.py also pass through unchanged,
so scripted / non-interactive use keeps working:

    python benchmark.py --mode head --variant fert_timing --tier quick --tag foo

Exports land in analysis/data/bench/ (benchmark_results_*.csv and
benchmark_summary_*.json).
"""

import argparse
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
HARNESS = os.path.join(ROOT, "analysis", "benchmark.py")

TIER_OPTIONS = [
    ("quick", "Quick", 20, "~2 minutes"),
    ("standard", "Standard", 50, "~5 minutes"),
    ("full", "Full", 100, "~10 minutes"),
    ("extreme", "Extreme", 500, "~50 minutes"),
]

VARIANTS = [
    ("", "Champion config (CHAMP_27) - default"),
    ("fert_timing", "Fertilizer-timing capability"),
    ("cashflow_safe", "Cash-flow-aware ordering"),
    ("melon_30c", "Melon 30 cap, no sheep"),
    ("goose_factory", "Goose factory (22 geese)"),
    ("early_animals", "Animals from day 0"),
    ("hands8", "Up to 8 hired hands"),
    ("hands10", "Up to 10 hired hands"),
    ("champ_26", "champ_26 config"),
    ("champ_20", "champ_20 config"),
    ("melon_max", "Melon 26 cap"),
    ("melon_high", "Melon 20 cap"),
    ("crop_focus", "crop_focus config"),
    ("fert_focus", "fert_focus config"),
    ("combined", "combined config"),
]

BUILTINS = ("pass", "random", "starter")


def ask(prompt):
    while True:
        try:
            raw = input(prompt).strip()
        except (EOFError, KeyboardInterrupt):
            print("\nAborted.")
            sys.exit(1)
        if raw:
            return raw
        print("  Cannot be empty.")


def ask_choice(prompt, options):
    while True:
        try:
            raw = input(prompt).strip()
        except (EOFError, KeyboardInterrupt):
            print("\nAborted.")
            sys.exit(1)
        try:
            idx = int(raw)
            if 1 <= idx <= len(options):
                return options[idx - 1][1]
        except ValueError:
            pass
        print("  invalid choice; pick 1..%d" % len(options))


def pick_variant(prompt, default):
    print(" " + prompt)
    default_idx = 1
    for i, (name, desc) in enumerate(VARIANTS, 1):
        if name == default:
            default_idx = i
        star = " [default]" if name == default else ""
        print("  %2d) %-15s %s%s" % (i, name if name else "<champion>", desc, star))
    print("  %2d) <custom name>" % (len(VARIANTS) + 1))
    while True:
        try:
            raw = input("  choice [%d]: " % default_idx).strip()
        except (EOFError, KeyboardInterrupt):
            print("\nAborted.")
            sys.exit(1)
        if not raw:
            return default
        try:
            idx = int(raw)
            if 1 <= idx <= len(VARIANTS):
                return VARIANTS[idx - 1][0]
            if idx == len(VARIANTS) + 1:
                return ask("  custom variant name: ")
        except ValueError:
            pass
        print("  invalid choice: %r" % raw)


def build_command(mode, tier, variant_a, variant_b=None, opponent="pass",
                  tag="", seeds=()):
    cmd = [sys.executable, HARNESS, "--mode", mode, "--tier", tier]
    if mode == "head":
        cmd += ["--variant", variant_a, "--variant-b", variant_b or ""]
    else:
        cmd += ["--variant", variant_a, "--opponent", opponent]
    if tag:
        cmd += ["--tag", tag]
    if seeds:
        cmd += ["--seeds"] + [str(s) for s in seeds]
    return cmd


def run(cmd):
    os.chdir(ROOT)
    return subprocess.call(cmd)


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mode", choices=("solo", "head"))
    ap.add_argument("--variant", dest="variant_a")
    ap.add_argument("--variant-b", dest="variant_b")
    ap.add_argument("--opponent", choices=BUILTINS)
    ap.add_argument("--tier", choices=tuple(t[0] for t in TIER_OPTIONS))
    ap.add_argument("--seeds", type=int, nargs="+")
    ap.add_argument("--tag")
    ap.add_argument("--out", dest="out_dir")
    args = ap.parse_args()

    argv = vars(args)
    if any(argv.get(k) is not None for k in ("mode", "variant_a", "variant_b",
                                             "opponent", "tier", "seeds")):
        mode = argv["mode"] or "head"
        # "champion"/"" both mean the default (CHAMP_27). PowerShell drops empty
        # string args, so we cannot rely on --variant "" reaching us.
        v_a = "champion" if argv["variant_a"] in (None, "", "champion") else argv["variant_a"]
        v_b = "champion" if argv["variant_b"] in (None, "", "champion") else argv["variant_b"]
        cmd = build_command(mode, argv["tier"] or "standard", v_a, v_b,
                            argv["opponent"] or "pass", argv["tag"] or "",
                            argv["seeds"] or [])
        raise SystemExit(run(cmd))

    # --- interactive -----------------------------------------------------
    print()
    print("=" * 80)
    print(" KAGGRICULTURE BENCHMARK TOOL")
    print("=" * 80)
    print()
    print("Select benchmark type:")
    for i, (key, name, games, dur) in enumerate(TIER_OPTIONS, 1):
        print("   %d. %-10s (%d games, %s)" % (i, name, games, dur))
    tier = ask_choice("Enter choice (1-%d): " % len(TIER_OPTIONS),
                      [(name, key) for key, name, _, _ in TIER_OPTIONS])

    print()
    print("Select benchmark mode:")
    print("   1. solo  - your variant vs a fixed builtin opponent")
    print("   2. head  - two variants, both seatings (position bias cancels)")
    mode = ask_choice("Enter choice (1-2): ", [("solo", "solo"), ("head", "head")])

    variant_a = pick_variant("Select variant A:", "")
    if mode == "head":
        variant_b = pick_variant("Select variant B:", "fert_timing")
    else:
        variant_b = None

    opponent = "pass"
    if mode == "solo":
        print()
        print("Select opponent (builtin agent):")
        opponent = ask_choice("Enter choice (1-3): ",
                              [(name, name) for name in BUILTINS])

    print()
    tag = input("Tag for this run (optional, Enter for none): ").strip()

    print()
    raw = input("Comma-separated seeds (Enter = the tier's default): ").strip()
    seeds = [int(s) for s in raw.replace(" ", ",").split(",") if s.strip()] if raw else []

    cmd = build_command(mode, tier, variant_a, variant_b, opponent, tag, seeds)
    print()
    print("Running:  " + " ".join(cmd))
    print()
    raise SystemExit(run(cmd))


if __name__ == "__main__":
    main()