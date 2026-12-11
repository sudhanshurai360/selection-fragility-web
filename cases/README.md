# cases/ — leaderboard robustness case studies (flagship notebook gallery)

Status: flagship notebook built, executed, and verified against upstream sources.

- `leaderboard-fragility-examples.ipynb` — THE FLAGSHIP NOTEBOOK (and the one to link). 34 cells,
  function-first: each of the four real cases calls the package's own `model_confidence_set` /
  `decision_breakdown` / `pooled_winner` directly and prints the result, then shows the same
  result as a styled card via `robustness_card.py` (imported, not inlined — run this notebook
  from a clone of the repo). Structure: hook + table of contents → setup → the 4 real cases
  (FluSight 2022-23 fragile, FluSight 2023-24 robust, HELM fragile, Open LLM Leaderboard v2
  fragile) → "is this cherry-picked?" (cross-board distribution table + a live bootstrap-seed
  sensitivity check, seeds 0-20, MCS membership never moves on any panel) → "isn't this just
  AMIP?" (a live pairwise comparison, exact k\* vs. AMIP's linear approximation, 22 of 27
  opponent pairs diverge) → "isn't the deletion unit arbitrary?" (a light sensitivity check:
  re-aggregates the hero case's 31 weeks into 2-week blocks two ways; MCS stays 4/7 tied either
  way, but the nominal #1's name flips depending on how the one leftover/odd week is handled) →
  run-your-own-data + citations. Executed with real outputs baked in; live at
  selectionfragility.org/cases/.
- `build-script/build_examples.py` — generates the notebook from `cases/robustness_card.py` +
  the `data/sources/*.csv` files (so the notebook's content is reproducible from source, not
  hand-edited .ipynb JSON). Re-run this after any helper or data change, then re-execute.
- `DATA_SOURCES.md` — full per-dataset citation/license research; the notebook itself gives each
  dataset one attribution line and a pointer here, rather than carrying the full analysis inline.

- `robustness_card.py` — the report-card helper. `card(L, labels, *, dataset, metric, unit,
  lower_is_better, alpha, block)` computes MCS + k* + flip-set + standardized margin into one `js`
  record; `render_html(js)` renders the styled card ("good on the right" orientation, tie-band
  strip plotted by actual score with label de-cluttering, and a contiguity check so the shaded
  "tied" band is never drawn across a model that isn't actually in the tied set); `render_badge(js)`
  / `render_line(js)` give the badge string and the copy-paste robustness line — all three read
  from the SAME `js`, so they can never disagree. `block` defaults to 3 (the package's own default,
  tuned for genuinely time-ordered panels); pass `block=1` for any panel whose rows have no
  temporal/sequential meaning (benchmark scenarios, US states, etc.) — see the inline docstring.
  `assets/card_flusight_locked.html/.png` is the original hand-built design spec `render_html` was
  generalized from — a historical snapshot, kept for provenance; its wording (an earlier framing
  of the small-sample caveat, "equivalence test" phrasing, etc.) is now superseded and should not
  be read as current.

## Notes on `robustness_card.py`'s `block` parameter

`block` is a circular block-bootstrap length, used for both the Model Confidence Set call and the
margin-SE calculation. The package's own default (`block=3`) assumes genuinely time-ordered rows
(forecast weeks and similar), where nearby periods are plausibly dependent. For a panel whose rows
have no temporal/sequential meaning (benchmark scenarios, evaluation tasks, US states in
alphabetical order), any `block>1` imposes a fake dependence structure that comes purely from CSV
row order — pass `block=1` (i.i.d. resampling) for those. Three of the four cases below (HELM, OLL
v2, FluSight-by-jurisdiction) are cross-sectional and use `block=1`; the FluSight-by-week case uses
the time-series default. `card()` validates that `block` is a whole number `>= 1` and that every
model's array length matches `labels`, and determines "who is #1" by calling the package's own
`pooled_winner()` directly (not a local reimplementation), passing that winner explicitly into
every `decision_breakdown()` call — so the reported winner, k\*, opponent, and flip-set all share
one source of truth and can't disagree with each other, even on an exact or near-exact tie for #1.
On the rare adversarial panel where the package's own winner-selection and its MCS elimination
disagree about whether the winner is even in the tied set, `card()` reports a dedicated
`WINNER NOT IN MCS` verdict rather than silently rendering a misleading "point-identified" result.

## Real cases computed

| Case | Dataset | Unit | Verdict | MCS | k\* | Source |
|---|---|---|---|---|---|---|
| **flusight_2022_23** | CDC FluSight 2022-23, our derived 7-model common-grid panel | week | TOO CLOSE TO CALL | 4/7 | 1 of 31 (16/31 flip it alone) | Mathis et al. 2024, *Nat Commun*, 10.1038/s41467-024-50601-9 — `cdcepi/FluSight-manuscripts`, CC0/MIT |
| **helm** | Stanford HELM Lite v1.13.0 (top 8 by HELM's own win rate; loss = our mean re-aggregation) | scenario | TOO CLOSE TO CALL | 6/8 | 1 of 10 (7/10 flip it alone) | Stanford CRFM HELM Lite v1.13.0 |
| **oll_v2** | Open LLM Leaderboard v2, official-provider models (true top 8 by average, verified against upstream) | benchmark | TOO CLOSE TO CALL | **8/8 (all tied)** | 1 of 6 (2/6 flip it alone) | Hugging Face `open-llm-leaderboard/contents` archive |
| **flusight_2023_24** | CDC FluSight 2023-24, top 8 of the repo's own published season ranking (28 ranked entries: 27 models + reference baseline) | jurisdiction | **CLEAR WINNER** (certify-robust companion) | 1/8 | 32 of 52 (62%) | `cdcepi/FluSight-manuscripts/FluSight2023_24`, CC0/MIT |

Full citation/license detail for all four: [DATA_SOURCES.md](DATA_SOURCES.md).

Three real fragile cases + one real robust case, same methodology, from 3 independently
licensed/attributed sources — a distribution across real leaderboards, not a single cherry-picked
break — and the certify-robust case is real data, not the synthetic "robust" entry in the live
site's `data/examples.json`.

- `data/sources/flusight2324_table1_season_ranking.csv` — the 2023-24 season aggregate ranking
  (provenance/sanity reference; the panel actually used is table2; confirms the top-8 selection
  rule matches the repo's own published season ranking exactly).
- `data/sources/flusight2324_table2_by_jurisdiction.csv` — the 8-model × 52-jurisdiction relative-WIS
  panel used for the flusight_2023_24 card.
- `data/sources/oll_v2_top8_loss.csv` — the 8-model × 6-benchmark loss panel (`100 − score`) used
  for the oll_v2 card, derived from the HF `open-llm-leaderboard/contents` parquet (not committed
  raw — 1.1MB/4576 rows of mostly community fine-tunes; this derived CSV is the reproducible,
  reviewable slice actually used). Column headers are full HF repo IDs (e.g.
  `meta-llama/Llama-3.1-70B-Instruct`), checked against the upstream parquet to rule out a short
  name resolving to the wrong model on the Hub.
- `assets/card_{flusight_2022_23,helm,oll_v2,flusight_2023_24}.png` — rendered proof of each card.

## License note

Full per-dataset license research — FluSight's two license layers (repo- and team-level, including
the one unresolved team license), HELM's Maintenance Mode Policy permission, and Open LLM
Leaderboard v2's open-citation practice plus the *Feist v. Rural Telephone* background on factual
data — now lives in [DATA_SOURCES.md](DATA_SOURCES.md) rather than duplicated here. Summary: both
LLM leaderboards are treated as low-risk, public, research-use data with clear attribution and
vendor-neutral framing; both FluSight seasons are CC0/MIT at the repo level, with one unresolved
per-team license flagged rather than rounded away. This is a judgment call informed by that
research, not a legal opinion; final sign-off on whether it's sufficient to publish is the author's.
