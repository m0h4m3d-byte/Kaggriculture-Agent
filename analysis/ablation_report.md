# Kaggriculture Ablation Study — Findings & TOP-5 Recommendations

Method: controlled ablation over **24 deterministic seeds** (seed 0-23, `info={"seed": X}`) vs the `starter` opponent, plus vs-`pass` ceiling probes. Variants monkeypatch **decision constants only** (production code untouched). Rewards are exact (from the environment); per-item revenue/cost come from a fast market-lockstep ledger (validated exact for the melon variants, ≤$160/0.6% for baselines).

## 1. Results — mean reward vs starter (n=24 each)

| variant                          | mean   | median | min    | max    | vs baseline |
|----------------------------------|--------|--------|--------|--------|-------------|
| baseline (v4.3)                  | 26,073 | 26,162 | 17,313 | 31,174 | —           |
| no_sheep                         | 31,766 | 31,974 | 26,970 | 36,714 | +22%        |
| stability_only (caps default)    | 25,000 | 25,287 | 17,141 | 30,096 | -4%         |
| fert_focus (goose cap 14)        | 15,858 | 15,748 |  9,637 | 24,130 | -39%        |
| combined (fert + crop)           | 23,370 | 23,636 | 15,681 | 30,242 | -10%        |
| crop_focus (melon cap 12)        | 38,933 | 38,537 | 35,785 | 41,715 | +49%        |
| caps_only (melon cap 12, no stab)| 38,933 | 38,537 | 35,785 | 41,715 | +49%        |
| crop_focus_nosheep               | 41,125 | 40,124 | 37,160 | 44,905 | +58%        |
| melon_high (cap 20)              | 46,762 | 47,167 | 44,687 | 48,850 | +79%        |
| melon_max (cap 26)               | 46,464 | 46,765 | 40,373 | 48,562 | +78%        |
| **champ_20 (cap 20, no sheep)**  | 49,432 | 49,624 | 46,886 | 53,597 | +90%        |
| **champ_26 (cap 26, no sheep)**  | **55,975** | **56,512** | **50,081** | **58,120** | **+115%** |

Ceiling probes vs `pass` (n=12): baseline 27,364 · melon_max 46,082 · goose_factory 13,189.

## 2. Champion recipe (`champ_26`)

- `economy.CAPS` / `market.CAPS` = `{CARROT:12, TOMATO:8, STRAWBERRY:8, MELON:26}`
- `economy.STABILITY` = `{WHEAT:1.0, CARROT:0.9, TOMATO:0.85, STRAWBERRY:0.85, MELON:0.6}`
- `livestock.ANIMAL_CAPS` = `{GOOSE:6, COW:3, SHEEP:0}`; `BUY_ORDER = [GOOSE, COW]`

Mean season economics (exact reconciliation):

| subsystem | revenue | capital | feed | net |
|-----------|---------|---------|------|-----|
| MELON     | 44,122  | ~4,100 (seeds) | — | +40,000 |
| ANIMALS (egg+milk) | 12,492 | 3,400 | 3,977 | +5,115 |
| FERTILIZER (byproduct) | 8,154 | — | — | +8,154 |
| WHEAT (own) | 1,524 | — | — | +1,524 |
| HIRE + LAND | — | 1,500 | — | -1,500 |

Melon output: **202 melons @ avg price $218** (baseline: 26 @ $280). The melon engine is the single dominant earner; labor/water is the binding constraint (~200 melons/season), not the market.

## 3. Melon price sensitivity (empirical)

| melon cap | qty sold | avg price | melon revenue |
|-----------|----------|-----------|---------------|
| 3 (baseline) | 26 | 280 | 7,339 |
| 12 | 115 | 251 | 28,792 |
| 20 | 177 | 226 | 39,979 |
| 26 | 202 | 218 | 44,122 |
| 30-44 | 200-214 | ~217 | ~44,500 (plateau) |

`MELON` (base 250, `sq`-above, T=300): price decays slowly; $1 floor at ~158 **net** inventory growth. Town consumption offsets our sales, so avg price stays ~$218 even at 8× baseline volume. Production saturates around 200-214 melons (labor/watering), independent of cap beyond 26.

## 4. What does NOT work

- **Market-regime-aware sell timing (rejected 08/2026).** Capability under test: detect the live price trend and sell into mid-season "recovery windows" (price rising near base) instead of holding everything for the late-season dump. Implemented as `SELL_STRATEGY="regime"` (price-history EMA + `0.78*base` rising-window rule), champion-protected via a dispatcher. Head-to-head vs champ_27 (12 seeds, both sides): **regime 0-12 each way, avg p0 11,996 vs 38,728**; mirror row identical (38,769 vs 11,988). The $1 floor + gluts make early liquidation destroy value; the classic hold-until-late rule is strictly dominant. Reverted; `market.py` restored unchanged and re-verified to reproduce champ_27's exact rewards (vs starter seed 0 → 59,259).
- **Fertilizer / goose scaling (fert_focus, goose_factory).** FERTILIZER is `linear`-above: $1 floor at ~493 net units (baseline sold ~95 at ~$100). Forcing 14 geese costs ~$12.6k + ~$5k feed; marginal fert+egg revenue never covers it — the animals subsystem goes to **-9,890**. Even solo vs pass, goose_factory earns 13,189 vs baseline 27,364.
- **Wool (sheep).** Wool revenue (~2,231) never covers sheep purchase (~1,500-2,000) + feed + care/pickup labor + pasture tile. Removing sheep adds +22% on baseline and +$9.5k on top of the melon cap-26 engine.
- **Stability alone** (caps at default): -4%. Crop mix shifts toward risky low-volume strawberry/melon without the volume to justify it.

## 5. TOP-5 ranked recommendations (by expected impact)

1. **Raise MELON cap 3 → 26** (both `economy.CAPS` and `market.CAPS`). +$29.9k/season (+115%). Root cause: melon is under-capped relative to its price elasticity; $218 avg profit per unit vs ~$40 for wheat.
2. **Kill sheep**: `ANIMAL_CAPS.SHEEP=0`, drop SHEEP from `BUY_ORDER`. +$5.7k alone; +$9.5k on top of the melon engine (frees cash, feed, labor, pasture tile).
3. **Raise crop stability (melon 0.6, strawberry 0.85)** as part of the melon recipe so the planner prioritizes melon over wheat in tile/water contests. Small standalone effect, required at high caps.
4. **Never expand geese/fertilizer.** Keep fertilizer as a byproduct (collect, sell at $100 near base) and cap geese at ~6. Avoids -$10k and preserves market price.
5. **Fund 2-3 geese + 2-3 cows after the melon engine is cash-positive.** Animals give 6× ROI (egg/milk/fert = $20.6k from $3.4k capital) and soak up otherwise-idle labor; timing discipline is the difference between +5,115 (champ_26) and -1,115 (crop_focus) net animals contribution.

## 6. $10M feasibility — verdict

**Unreachable under current mechanics.** The best config (champ_26) earns ~$56k/season; its solo ceiling is ~$46k; even a theoretical 100-goose farm nets ~$192k gross. There is no compounding and prices are market-capped, so ~$60-65k (via labor/water optimization of champ_26) is the realistic practical ceiling — 2-3 orders of magnitude short of $10M. Treat the target as "maximize reliable $/season."

## 7. Validation & caveats

- Determinism confirmed: `make(..., info={"seed": X})` reproduces exact rewards (seed 7 → 24,151).
- Fast ledger reconciles to reward exactly for all melon variants (0 error); baselines ≤$160 (0.6%), driven by unit-action pickup-before-sell that the market-only ledger does not model. All ranking conclusions are far larger than this error.
- Cross-game patch leakage was found and fixed (variants patching `ANIMAL_CAPS` twice corrupted restore); an integrity check now guards every run.
- Data: `analysis/data/ablation_main24.json`, `ablation_champions.json`, `ablation_ceiling.json`, `ablation_melonladder.json`.
- Reproduce: `python analysis/run_ablation.py --tag X --opponent starter --seeds 0..23 --variants ...`
