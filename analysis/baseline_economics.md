# Economic Baseline — v4.3 Starter Agent (Seed 7)

Date: 2026-08-08

This document is the **frozen economic baseline** for the Kaggriculture agent
(v4.3). It records the exact revenue/cost breakdown of the current production
strategy and the analytical market facts that guide all future optimization.
**No production strategy changes are made based on this document.**

## 1. Method — exact order-level ledger

The ledger is derived from the replay `analysis/data/starter_seed7.replay.json`
(agent `starter` vs `random`, deterministic seed 7, 720 turns).

Two corrections were made to earlier (wrong) attribution attempts:

1. **Framework indexing.** In `kaggle-environments`,
   `env.steps[i].action` is the action that *produces*
   `env.steps[i].observation` (it was decided on `steps[i-1].observation`).
   Money delta for the action stored at `steps[j]` is therefore
   `money[j] - money[j-1]`. Earlier ledgers attributed one step off, which
   made sells look like they "failed" and produced negative crop revenue.
2. **Exact prices.** Rather than guessing BUY_PRODUCT prices after intra-step
   sells, each turn was replayed through the environment's own
   `kaggriculture.interpreter()` on deep-copied states with `_commit_unit`,
   `_do_hire`, `_do_buy_land` instrumented. **All 719 replayed transitions
   match the recorded observations exactly (0 mismatches).**

Raw per-order records: `analysis/data/order_ledger_p0.json`.

## 2. Season P&L (Player 0, starter)

- Starting money: $3,000 → Final: **$24,151** (net **+$21,151**).
- Check: `net == revenue - costs` holds exactly.

| Revenue | $ | % of rev | | Cost | $ |
|---|---:|---:|---|---|---:|
| Fertilizer | 9,408 | 27% | | Wheat buyback (feed) | 3,362 |
| Melon | 7,020 | 20% | | Geese | 2,700 |
| Eggs | 5,586 | 16% | | Cows | 2,400 |
| Strawberry | 3,983 | 11% | | Sheep | 2,000 |
| Wheat | 3,996 | 11% | | Land | 1,000 |
| Milk | 2,939 | 8% | | Wheat seeds | 590 |
| Wool | 1,230 | 4% | | Melon seeds | 560 |
| Carrot | 741 | 2% | | Hires | 500 |
| **Total** | **34,903** | | | Strawberry seeds | 400 |
| | | | | **Total** | **13,752** |

## 3. Key economic facts (from the market price function)

Price function (env defaults): base at inventory `I0`, shape differs below/above
`I0`. Below `I0` prices rise; above `I0` they fall toward a $1 floor. The
**above-`I0` shape function determines scalability**.

| Product | base | above-func | price after 100 sold | after 1,000 | $1 floor at ~ |
|---|---|---|---|---|---|
| EGG | 50 | log | 42 | 38 | ~200,000 |
| WHEAT | 25 | log | 21 | 19 | ~200,000 |
| FERTILIZER | 100 | linear | 80 | 1 | ~493 |
| CARROT | 35 | sqrt | 23 | 1 | ~842 |
| MELON | 250 | sq | 150 | 1 | ~158 |
| STRAWBERRY | 120 | linear | 1 | 1 | ~62 |
| MILK | 160 | linear | 1 | 1 | ~76 |
| WOOL | 200 | sq | 1 | 1 | ~59 |

**Implications:**

- **EGG and WHEAT are the only scalable products** (log-shaped price decline;
  price stays high at any plausible season volume).
- **Fertilizer does not scale** — linear price decline, $1 floor at ~493 net
  units sold. The baseline's 9,408 of fertilizer revenue came from only ~95
  units sold near base price. Scaling production collapses the price.
- **Premium goods (melon, strawberry, milk, wool) are volume-capped** — they
  hit the $1 floor after tens-to-low-hundreds of units.
- **Season ceiling:** best-case single-player season (100 geese, all-in)
  ≈ $192k gross; a tuned mixed farm lands in the low-to-mid hundreds of $k.
  There is no compounding mechanic and prices are inventory-capped, so the
  ~$10,000,000 goal is not achievable under the current game mechanics. The
  realistic objective is to approach the market ceiling efficiently and
  consistently.

## 4. Subsystem net contribution (baseline)

Gross net of direct capital, before shared feed costs:

- Geese/eggs: +5,586 revenue − 2,700 capital = **+2,886** (plus ~2/3 of
  fertilizer revenue, since geese outnumber other animals)
- Cows/milk: +2,939 − 2,400 = **+539** (marginal)
- Sheep/wool: +1,230 − 2,000 = **−770** (net loss before feed)
- Melon: +7,020 − 560 = **+6,460** (best crop ROI, but volume-capped)
- Strawberry: +3,983 − 400 = **+3,583**
- Wheat: +3,996 − 590 = +3,406 gross (net of feed purchases ≈ breakeven loop)
- Fertilizer: +9,408 (no capital, from animals) — capped by market limit

## 5. Data files

- `analysis/data/order_ledger_p0.json` — per-order records (SELL/HIRE/BUY_LAND/
  seed/animal/feed commits) with step, day, item, price, money.
- `analysis/data/starter_seed7.replay.json` — source replay.
