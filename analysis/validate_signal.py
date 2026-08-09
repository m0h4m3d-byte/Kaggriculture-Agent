"""
validate_signal.py - Stage 1: Signal Validation for forward-looking market timing.

Question: are the observable signals (market inventory/prices, town shop list,
and the (public) production pipeline of BOTH players) sufficient to forecast
the sale price a producer will actually face when its crop matures and is sold?

Method (all mechanical / no fitted parameters, so measuring on any seed is
out-of-sample for the hypothesis):
  For each seed and each decision day `d`, and for each horizon `h` in days,
  compare three forecasts of the price at day d+h against the realized price:
    M_persist  = current price                       (null model)
    M_town     = price(inv - deterministic town drain over (d, d+h])
    M_pipeline = price(inv - town drain + production pipeline (both farms,
                 visible to any agent) maturing within (d, d+h])
  where price() is the documented MARKET_PARAMS price function.

Reports per resource: MAE vs realized, improvement over persistence, and
direction-of-move accuracy for the pipelines that a producer cares about
(crop maturation ~ max_yield_day).

Data collection: champ_27 vs champ_27 across seeds, one snapshot per day.
"""

import sys, os, json, io, contextlib, math
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

from kaggle_environments import make
from run_ablation import apply_variant, restore_variant
from main import agent_function

from constants import WHEAT, CARROT, TOMATO, STRAWBERRY, MELON, CROPS, PRODUCTS
from crop_lifecycle import CROP_CONFIGS

# ---- Market price function mirror (from kaggriculture.py MARKET_PARAMS) ----
MARKET_I0 = 10000
MARKET_PARAMS = {
    "WHEAT":      {"base":  25, "I0": MARKET_I0, "T": 400, "below_func": "sqrt",   "below_target": 0.80, "above_func": "log",    "above_target": 0.20},
    "CARROT":     {"base":  35, "I0": MARKET_I0, "T": 450, "below_func": "log",    "below_target": 0.20, "above_func": "sqrt",   "above_target": 0.70},
    "TOMATO":     {"base":  60, "I0": MARKET_I0, "T": 200, "below_func": "linear", "below_target": 0.40, "above_func": "sqrt",   "above_target": 0.60},
    "STRAWBERRY": {"base": 120, "I0": MARKET_I0, "T": 100, "below_func": "sqrt",   "below_target": 0.70, "above_func": "linear", "above_target": 1.60},
    "MELON":      {"base": 250, "I0": MARKET_I0, "T": 300, "below_func": "log",    "below_target": 0.20, "above_func": "sq",     "above_target": 3.60},
    "EGG":        {"base":  50, "I0": MARKET_I0, "T": 332, "below_func": "linear", "below_target": 0.40, "above_func": "log",    "above_target": 0.20},
    "MILK":       {"base": 160, "I0": MARKET_I0, "T": 122, "below_func": "sqrt",   "below_target": 0.60, "above_func": "linear", "above_target": 1.60},
    "WOOL":       {"base": 200, "I0": MARKET_I0, "T": 105, "below_func": "log",    "below_target": 0.20, "above_func": "sq",     "above_target": 3.20},
    "FERTILIZER": {"base": 100, "I0": MARKET_I0, "T": 200, "below_func": "linear", "below_target": 0.40, "above_func": "linear", "above_target": 0.40},
}
PRICE_FLOOR = 1

SHOPS = {
    "BAKERY":         ["EGG", "WHEAT"],
    "PIZZA_SHOP":     ["MILK", "TOMATO", "WHEAT"],
    "BRUNCH_SPOT":    ["EGG", "WHEAT", "STRAWBERRY"],
    "YARN_STORE":     ["WOOL"],
    "ICE_CREAM_SHOP": ["STRAWBERRY", "MILK", "WHEAT"],
    "PET_CAFE":       ["CARROT"],
    "SMOOTHIE_SHOP":  ["STRAWBERRY", "MILK"],
    "FARMERS_MARKET": ["WHEAT", "CARROT", "TOMATO", "STRAWBERRY"],
}
TOWN_CENTER_PRODUCTS = [p for p in PRODUCTS if p != "FERTILIZER"]
TOWN_CENTER_DEMAND_SCHEDULE = [(20, 4), (10, 2), (0, 1)]

TURNS_PER_DAY = 24
SHOP_INTERVAL = 4     # default townShopSellInterval
CENTER_INTERVAL = 12  # default townCenterSellInterval


def _shape(func, x):
    x = max(0.0, x)
    if func == "linear": return x
    if func == "sq":     return x * x
    if func == "sqrt":   return math.sqrt(x)
    if func == "log":    return math.log(1.0 + x)
    if func == "log10":  return math.log10(1.0 + x)
    return x


def market_price(item, inventory):
    p = MARKET_PARAMS[item]
    base, I0, T = p["base"], p["I0"], p["T"]
    if inventory < I0:
        f = p["below_func"]
        amp = p["below_target"] * base / _shape(f, T)
        price = base + amp * _shape(f, I0 - inventory)
    else:
        f = p["above_func"]
        amp = p["above_target"] * base / _shape(f, T)
        price = base - amp * _shape(f, inventory - I0)
    return max(PRICE_FLOOR, int(round(price)))


def town_drain(item, day_from, day_to, shops):
    """Deterministic units of `item` removed from market inventory by the town
    during turn range [day_from*24, day_to*24). shops = current unlocked list."""
    drain = 0
    start = day_from * TURNS_PER_DAY
    end = day_to * TURNS_PER_DAY
    # Shops consume on turn multiples of SHOP_INTERVAL.
    for step in range(start, end):
        if step % SHOP_INTERVAL == 0:
            for shop in shops:
                products = SHOPS[shop]
                if item not in products:
                    continue
                mult = 2 if len(products) == 1 else 1
                drain += mult
        if step % CENTER_INTERVAL == 0:
            if item in TOWN_CENTER_PRODUCTS:
                day = step // TURNS_PER_DAY
                mult = next(m for thr, m in TOWN_CENTER_DEMAND_SCHEDULE if day >= thr)
                drain += mult
    return drain


def plant_peak_units(crop, age, yield_units, fertilized_until_day, day):
    """Estimated units this plant will carry at peak harvest (champion waters
    daily and harvests one-time crops at max_yield_day)."""
    cfg = CROP_CONFIGS[crop]
    if cfg.is_ongoing:
        # Ongoing: scheduled productions already realized + still to come.
        return yield_units
    # One-time: watering adds 1/day (or 2 if fertilized) during the bonus window.
    if age >= cfg.max_yield_day:
        return yield_units
    fertilized = fertilized_until_day >= day
    bonus = 2 if fertilized else 1
    window_days = max(0, cfg.max_yield_day - cfg.bonus_window_start + 1)
    peak = min(cfg.max_yield_with_fertilizer if fertilized
               else cfg.max_yield_without_fertilizer,
               1 + bonus * window_days)
    return peak


def farm_pipeline(farm_tiles, day, day_to):
    """Units per product that mature (and would be sold) within (day, day_to]
    across the given farm's tiles. Both players' farms are public to any agent."""
    out = defaultdict(int)
    for row in farm_tiles:
        for tile in row:
            if not isinstance(tile, dict):
                continue
            if tile.get("kind") == "PLANT":
                crop = tile["crop"]
                cfg = CROP_CONFIGS[crop]
                planted = tile["planted_day"]
                age = day - planted
                if not cfg.is_ongoing:
                    harvest_day = planted + cfg.max_yield_day
                    if day < harvest_day <= day_to:
                        out[crop] += plant_peak_units(
                            crop, age, tile["yield_units"],
                            tile["fertilized_until_day"], day)
                else:
                    # Count scheduled productions whose day falls in window.
                    produced_so_far = tile["yield_units"]
                    if crop == TOMATO:
                        # daily yields at ages 8..11 -> planted+8+i
                        for i in range(cfg.total_yields):
                            yd = planted + cfg.first_yield_day + i
                            if day < yd <= day_to and i >= produced_so_far:
                                out[crop] += 1
                    else:  # STRAWBERRY ages 10,12,14,16
                        for i in range(cfg.total_yields):
                            yd = planted + cfg.first_yield_day + 2 * i
                            if day < yd <= day_to and i >= produced_so_far:
                                out[crop] += 1
            elif "animal" in tile:
                animal = tile["animal"]
                product = {"GOOSE": "EGG", "COW": "MILK", "SHEEP": "WOOL"}[animal]
                # steady production: 1/interval, ignore scheduling detail
                out[product] += max(0, day_to - max(day, tile.get("placed_day", day)))
    return out


def collect_seed(seed):
    """Run champ_27 vs champ_27 for one seed; return per-day snapshots."""
    def wrap(v):
        def w(obs):
            saved = apply_variant(v) if v else {}
            try:
                return agent_function(obs)
            finally:
                restore_variant(saved)
        return w

    with contextlib.redirect_stderr(io.StringIO()):
        env = make("kaggriculture", configuration={"episodeSteps": 720},
                   info={"seed": seed})
        env.run([wrap("champ_27"), wrap("champ_27")])

    days = []
    # snapshot at start of each day (hour == 0)
    for st in env.steps:
        if st[0]["observation"]["hour"] != 0:
            continue
        o = st[0]["observation"]
        day = o["day"]
        farms = o["farms"]
        days.append({
            "day": day,
            "inv": dict(o["market"]["inventory"]),
            "prices": dict(o["market"]["prices"]),
            "shops": list(o["town"]["unlocked_shops"]),
            "farm0": farms[0]["tiles"],
            "farm1": farms[1]["tiles"],
        })
    return days


def run(seeds):
    all_days = {}
    for seed in seeds:
        print("collecting seed", seed, flush=True)
        all_days[seed] = collect_seed(seed)
    out = os.path.join(REPO, "analysis", "data", "signal_snapshots.json")
    json.dump({str(s): all_days[s] for s in all_days}, open(out, "w"))
    print("saved", out)
    return all_days


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, nargs="+", default=list(range(12)))
    ap.add_argument("--snapshots", help="reuse saved snapshots json")
    args = ap.parse_args()
    if args.snapshots and os.path.exists(args.snapshots):
        all_days = {int(k): v for k, v in json.load(open(args.snapshots)).items()}
        print("loaded", len(all_days), "seeds from", args.snapshots)
    else:
        all_days = run(args.seeds)

    horizons = [1, 2, 3, 5, 7, 10]
    items = ["WHEAT", "CARROT", "TOMATO", "STRAWBERRY", "MELON",
             "EGG", "MILK", "WOOL"]
    # Collect evaluation rows: for each seed/day/h, realized price and the 3 forecasts.
    rows = []  # (item, h, seed, day, realized, persist, town, pipeline)
    for seed, days in all_days.items():
        by_day = {d["day"]: d for d in days}
        maxday = max(by_day)
        for d, snap in by_day.items():
            for h in horizons:
                t = d + h
                if t > maxday or t not in by_day:
                    continue
                tgt = by_day[t]
                for item in items:
                    realized = tgt["prices"][item]
                    persist = snap["prices"][item]
                    inv = snap["inv"][item]
                    drain = town_drain(item, d, t, snap["shops"])
                    town_inv = inv - drain
                    pipe = farm_pipeline(snap["farm0"], d, t)
                    pipe1 = farm_pipeline(snap["farm1"], d, t)
                    for k, v in pipe1.items():
                        pipe[k] += v
                    pipe_inv = inv - drain + pipe.get(item, 0)
                    rows.append({
                        "item": item, "h": h, "seed": seed, "day": d,
                        "realized": realized,
                        "persist": persist,
                        "town": market_price(item, town_inv),
                        "pipeline": market_price(item, pipe_inv),
                        "town_inv": town_inv, "pipe_inv": pipe_inv, "inv": inv,
                    })

    def mae(vals, k):
        return sum(abs(r["realized"] - r[k]) for r in vals) / len(vals)

    def dir_acc(vals, k):
        ok = 0
        for r in vals:
            mov = r["realized"] - r["persist"]
            pred = r[k] - r["persist"]
            if mov == 0 and pred == 0:
                ok += 1
            elif mov == 0 or pred == 0:
                pass
            elif (mov > 0) == (pred > 0):
                ok += 1
        return ok / len(vals)

    report = []
    for item in items:
        for h in horizons:
            vals = [r for r in rows if r["item"] == item and r["h"] == h]
            if not vals:
                continue
            p_mae = mae(vals, "persist")
            t_mae = mae(vals, "town")
            pl_mae = mae(vals, "pipeline")
            report.append({
                "item": item, "h": h, "n": len(vals),
                "mae_persist": round(p_mae, 1),
                "mae_town": round(t_mae, 1),
                "mae_pipeline": round(pl_mae, 1),
                "impr_town": round(100 * (p_mae - t_mae) / max(1, p_mae), 1),
                "impr_pipeline": round(100 * (p_mae - pl_mae) / max(1, p_mae), 1),
                "dir_pipeline": round(100 * dir_acc(vals, "pipeline"), 1),
                "std_price": round(
                    (sum(r["realized"] ** 2 for r in vals) / len(vals) -
                     (sum(r["realized"] for r in vals) / len(vals)) ** 2) ** 0.5, 1),
            })

    print("\n=== SIGNAL VALIDATION (champ vs champ, %d seeds) ===" % len(all_days))
    print("mae_persist = null model (current price), mae_town = +deterministic town drain,")
    print("mae_pipeline = + production pipeline of BOTH farms (public).")
    print("impr_* = % improvement in MAE over persistence. dir_pipeline = direction hit %%.")
    print()
    hdr = "%-11s %3s %6s %7s %7s %7s %9s %9s %9s %6s" % (
        "item", "h", "n", "persist", "town", "pipe", "imprT%", "imprP%", "dirP%", "std")
    print(hdr)
    print("-" * len(hdr))
    for r in report:
        print("%-11s %3d %6d %7.1f %7.1f %7.1f %9.1f %9.1f %9.1f %6.1f" % (
            r["item"], r["h"], r["n"], r["mae_persist"], r["mae_town"],
            r["mae_pipeline"], r["impr_town"], r["impr_pipeline"],
            r["dir_pipeline"], r["std_price"]))

    res_out = os.path.join(REPO, "analysis", "data", "signal_validation.json")
    json.dump({"report": report, "rows": rows}, open(res_out, "w"), indent=1)
    print("\nsaved", res_out)
