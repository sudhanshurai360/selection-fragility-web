"""Builds cases/leaderboard-fragility-examples.ipynb: the single, merged notebook.
Raw-API-first demo for each real case, plus three appendix checks: the cherry-pick distribution +
seed sweep, the AMIP-vs-k* objection, and a light deletion-unit sensitivity check (bi-weekly
re-aggregation). A fuller block-length sweep and denser per-case legal/license paragraphs still
live in cases/archive/ instead (the license detail itself is in DATA_SOURCES.md either way).

Run from anywhere; writes next to this script's repo root:
    python build_examples.py
Then re-execute with nbconvert before committing (see cases/README.md)."""
import nbformat as nbf
from pathlib import Path

WEB = Path(__file__).resolve().parents[2]
SRC = WEB / "data" / "sources"
OUT = WEB / "cases"

cells = []

def md(text):
    cells.append(nbf.v4.new_markdown_cell(text.strip("\n")))

def code(text):
    cells.append(nbf.v4.new_code_cell(text.strip("\n")))

# ===========================================================================
# 0. Hook + table of contents
# ===========================================================================
md(r"""
# selection-fragility: is your leaderboard's #1 real, or a coin flip?

[![selectionfragility.org](https://img.shields.io/badge/live%20demo-selectionfragility.org-2f6bff)](https://selectionfragility.org)
[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/sudhanshurai360/selection-fragility-web/blob/main/cases/leaderboard-fragility-examples.ipynb)
[![Source on GitHub](https://img.shields.io/badge/source-GitHub-181717?logo=github&logoColor=white)](https://github.com/sudhanshurai360/selection-fragility-web/blob/main/cases/leaderboard-fragility-examples.ipynb)

A leaderboard's #1 is usually computed on a finite, somewhat arbitrary sample of evaluation
periods (weeks, benchmarks, jurisdictions). `selection-fragility` checks whether that #1 is
actually backed by the data, or just the lucky draw of this particular sample -- in a few lines,
from any `{model: per-period score}` table. Two numbers:

- **Model Confidence Set (MCS)** -- which models are statistically indistinguishable from the best one?
- **Decision breakdown point (k\*)** -- the fewest periods you'd have to delete to flip the #1?

This notebook runs both against four real public leaderboards, calling the package directly each
time, then checks whether the result is cherry-picked and whether it's just a known method
(AMIP) under a new name.

**Contents:** [1. CDC FluSight 2022-23 (fragile)](#case1) ·
[2. CDC FluSight 2023-24 (robust)](#case2) ·
[3. Stanford HELM Lite (fragile)](#case3) ·
[4. Open LLM Leaderboard v2 (fragile)](#case4) ·
[Is this cherry-picked?](#cherry) ·
[Isn't this just AMIP?](#amip) ·
[Isn't the deletion unit arbitrary?](#deletion-unit) ·
[Try it on your own data](#yourdata)

> **Vendor-neutral.** Every finding here is about the ranking *method*, never about any model,
> team, or lab. Not affiliated with or endorsed by CDC, NIH, the FluSight Consortium, Stanford
> CRFM, Hugging Face, or any model developer named below.
""")

# ===========================================================================
# 1. Setup
# ===========================================================================
md("""
## Setup

```bash
pip install selection-fragility
```

An R twin, `install.packages("selectionfragility")`, is in CRAN review at time of writing.
""")

code("""
%pip install -q --disable-pip-version-check "selection-fragility==2.0.2"
import selection_fragility
print("selection-fragility", selection_fragility.__version__)
""")

md("""
This repo also ships a small report-card helper, `robustness_card.py` (lives next to this
notebook), that turns the two numbers below into the styled card you'll see after each result.
It isn't part of the installable package -- this cell imports it directly from the repo, so it
works when you're running this notebook from a clone of this repo. If you're only here for the
package itself, skip this cell; everything below still prints without it.
""")

code("""
from robustness_card import card, render_html
from IPython.display import HTML, display
""")

# ===========================================================================
# 2. The data, embedded
# ===========================================================================
md("""
And the four real datasets, embedded inline -- `pip install selection-fragility` is the only
external dependency. Full data-source and license notes:
[`cases/DATA_SOURCES.md`](https://github.com/sudhanshurai360/selection-fragility-web/blob/main/cases/DATA_SOURCES.md).
""")

def embed_csv(varname, path):
    txt = path.read_text()
    if '"""' in txt:
        raise ValueError(f"embed_csv({path}): source CSV contains a literal triple-quote.")
    if txt.endswith("\\"):
        raise ValueError(f"embed_csv({path}): source CSV ends with a trailing backslash.")
    return f'{varname} = """\\\n{txt}"""\n'

csv_block = (
    '#| code-fold: true\n'
    '#| code-summary: "Show the raw embedded CSV data (4 datasets, ~100 rows total)"\n'
    "import io\nimport pandas as pd\n\n"
)
csv_block += embed_csv("_FLUSIGHT_2223_CSV", SRC / "flusight_relwis_2022-2023.csv")
csv_block += embed_csv("_FLUSIGHT_2324_CSV", SRC / "flusight2324_table2_by_jurisdiction.csv")
csv_block += embed_csv("_HELM_CSV", SRC / "helm_lite_top8_loss.csv")
csv_block += embed_csv("_OLLV2_CSV", SRC / "oll_v2_top8_loss.csv")
csv_block += '''
def _panel(csv_text):
    """Parse an embedded CSV (first column = period label) into a {model: np.array} loss panel."""
    df = pd.read_csv(io.StringIO(csv_text))
    labels = df.iloc[:, 0].astype(str).tolist()
    L = {c: df[c].to_numpy(float) for c in df.columns[1:]}
    return L, labels
'''
code(csv_block)

# ===========================================================================
# 3. Case 1 -- FluSight 2022-23 (fragile), full walkthrough of the raw API
# ===========================================================================
md("""
<a name="case1"></a>
## 1. CDC FluSight 2022-23 -- a unanimous #1 that turns out fragile

Seven flu-forecast models, scored by weekly relative WIS (lower is better) over 31 weeks against
a reference baseline. `PSI-DICE` posts the lowest average score. *(Our own common-grid
re-pooling of CDC's raw scores -- not the manuscript's own published ranking; see
`DATA_SOURCES.md` for the full derivation.)*

*Data: Mathis et al. (2024), Nat Commun 15, 6289, DOI
[10.1038/s41467-024-50601-9](https://doi.org/10.1038/s41467-024-50601-9).
[cdcepi/FluSight-manuscripts](https://github.com/cdcepi/FluSight-manuscripts). Not affiliated
with or endorsed by CDC, the FluSight Consortium, or any participating team.*
""")

code("""
L_2223, weeks_2223 = _panel(_FLUSIGHT_2223_CSV)
""")

md("""
**The package's own API** -- three functions, no card needed:
""")

code("""
from selection_fragility import model_confidence_set, decision_breakdown, pooled_winner

winner = pooled_winner(L_2223)
members, p = model_confidence_set(L_2223, alpha=0.10, block=3)
kstar, opponent, removed = decision_breakdown(L_2223, a=winner)

print(f"Nominal #1: {winner}")
print(f"MCS (alpha=0.10): {len(members)} of {len(L_2223)} models tied (p={p:.2f}) -> {sorted(members)}")
print(f"k*: deleting {kstar} of {len(weeks_2223)} weeks flips the #1 to {opponent}")
""")

md("""
Four models tied, and one week's worth of deletions is enough to flip the #1 -- the #1 call isn't
backed by the data. Same numbers, as a card:
""")

code("""
text, js_2223 = card(L_2223, weeks_2223, dataset="CDC FluSight 2022-23", metric="relative WIS", unit="week")
display(HTML(render_html(js_2223, standalone=False)))
""")

# ===========================================================================
# 4. Case 2 -- FluSight 2023-24 (robust counter-example)
# ===========================================================================
md("""
<a name="case2"></a>
## 2. CDC FluSight 2023-24 -- and what a real, robust winner looks like

The next flu season from the same hub, scored across 52 US jurisdictions instead of weeks.
`UMass-flusion` posts the lowest relative WIS -- and this time the check agrees.

*Data: [cdcepi/FluSight-manuscripts/FluSight2023_24](https://github.com/cdcepi/FluSight-manuscripts/tree/main/FluSight2023_24).
Not affiliated with or endorsed by CDC, the FluSight Consortium, or any participating team.*
""")

code("""
L_2324, juris_2324 = _panel(_FLUSIGHT_2324_CSV)

winner_2324 = pooled_winner(L_2324)
members_2324, p_2324 = model_confidence_set(L_2324, alpha=0.10, block=1)
kstar_2324, opponent_2324, _ = decision_breakdown(L_2324, a=winner_2324)

print(f"Nominal #1: {winner_2324}")
print(f"MCS (alpha=0.10): {len(members_2324)} of {len(L_2324)} models tied (p={p_2324:.2f})")
print(f"k*: deleting {kstar_2324} of {len(juris_2324)} jurisdictions flips the #1 to {opponent_2324}")
""")

md("""
Point-identified -- MCS contains exactly one model -- and it takes deleting 62% of the
jurisdictions to flip the #1. This is the other half of the standard: the same unmodified check
can certify a winner, not just flag one.
""")

code("""
_, js_2324 = card(L_2324, juris_2324, dataset="CDC FluSight 2023-24", metric="relative WIS", unit="jurisdiction", block=1)
display(HTML(render_html(js_2324, standalone=False)))
""")

# ===========================================================================
# 5. Case 3 -- HELM
# ===========================================================================
md("""
<a name="case3"></a>
## 3. Stanford HELM Lite v1.13.0

Top 8 models by HELM's own mean win rate, re-scored as a simple mean loss across the 10 core
scenarios. `block=1`: rows are benchmark scenarios, not a time series, so the package's
time-series default (`block=3`) doesn't apply here.

*Data: Liang et al. (2023), TMLR. Scores:
[crfm.stanford.edu/helm/lite/v1.13.0](https://crfm.stanford.edu/helm/lite/v1.13.0). Not
affiliated with or endorsed by Stanford or any model provider named.*
""")

code("""
L_helm, scenarios_helm = _panel(_HELM_CSV)

winner_helm = pooled_winner(L_helm)
members_helm, p_helm = model_confidence_set(L_helm, alpha=0.10, block=1)
kstar_helm, opponent_helm, _ = decision_breakdown(L_helm, a=winner_helm)

print(f"Nominal #1: {winner_helm}")
print(f"MCS (alpha=0.10): {len(members_helm)} of {len(L_helm)} models tied (p={p_helm:.2f})")
print(f"k*: deleting {kstar_helm} of {len(scenarios_helm)} scenarios flips the #1 to {opponent_helm}")
""")

code("""
_, js_helm = card(L_helm, scenarios_helm, dataset="Stanford HELM Lite v1.13.0", metric="mean loss (our re-aggregation)", unit="scenario", block=1)
display(HTML(render_html(js_helm, standalone=False)))
""")

# ===========================================================================
# 6. Case 4 -- Open LLM Leaderboard v2
# ===========================================================================
md("""
<a name="case4"></a>
## 4. Hugging Face Open LLM Leaderboard v2

Top 8 of 458 official-provider, non-merged, non-flagged submissions, by average score across 6
benchmarks.

*Data: Fourrier et al. (2024), the leaderboard's own requested citation. Scores via the
[`open-llm-leaderboard/contents`](https://huggingface.co/datasets/open-llm-leaderboard/contents)
archive. Not affiliated with or endorsed by Hugging Face or any model provider named.*
""")

code("""
L_oll, benches_oll = _panel(_OLLV2_CSV)

winner_oll = pooled_winner(L_oll)
members_oll, p_oll = model_confidence_set(L_oll, alpha=0.10, block=1)
kstar_oll, opponent_oll, _ = decision_breakdown(L_oll, a=winner_oll)

print(f"Nominal #1: {winner_oll}")
print(f"MCS (alpha=0.10): {len(members_oll)} of {len(L_oll)} models tied (p={p_oll:.2f})")
print(f"k*: deleting {kstar_oll} of {len(benches_oll)} benchmarks flips the #1 to {opponent_oll}")
""")

md("""
All 8 tied, at only 6 benchmarks -- the largest nominal lead of the three fragile cases, but still
no reliably detectable gap once you account for the sample size.
""")

code("""
_, js_oll = card(L_oll, benches_oll, dataset="Open LLM Leaderboard v2", metric="avg loss (100-score)", unit="benchmark", block=1)
display(HTML(render_html(js_oll, standalone=False)))
""")

# ===========================================================================
# 7. Is this cherry-picked?
# ===========================================================================
md("""
<a name="cherry"></a>
## Is this cherry-picked?

A tool that only ever finds fragility would be exhibiting the exact selection effect it claims to
diagnose. Across these four real, independently-run leaderboards:

| Leaderboard | Unit | Verdict | MCS | k\\* |
|---|---|---|---|---|
| CDC FluSight 2022-23 | week | Too close to call | 4 of 7 | 1 of 31 |
| CDC FluSight 2023-24 | jurisdiction | Clear winner | 1 of 8 | 32 of 52 |
| Stanford HELM Lite v1.13.0 | scenario | Too close to call | 6 of 8 | 1 of 10 |
| Open LLM Leaderboard v2 | benchmark | Too close to call | 8 of 8 | 1 of 6 |

Three of four are fragile; one is not. Four cases can't establish a rate, but a tool that *can*
return "clear winner" on real data clears the minimum bar for being a diagnostic rather than a
one-way fragility detector. (How these were picked, honestly: 2022-23 came first, in earlier
validation work. HELM and Open LLM Leaderboard v2 were added with no prior idea which way they'd
go. 2023-24 was deliberately sought as a candidate robust counter-example -- it could have come
back fragile too. It didn't.)

One more check: the MCS above used a fixed seed. Is it stable across seeds?
""")

code("""
_seed_cases = {"FluSight 2022-23": (L_2223, 3), "FluSight 2023-24": (L_2324, 1),
               "HELM": (L_helm, 1), "Open LLM Leaderboard v2": (L_oll, 1)}
for name, (L, block) in _seed_cases.items():
    sets = [frozenset(model_confidence_set(L, alpha=0.10, block=block, seed=s)[0]) for s in range(21)]
    print(f"{name:<28} MCS={len(sets[0])} tied, same set at every seed 0-20: {len(set(sets)) == 1}")
""")

md("""
Same tied set at every seed, on all four panels -- the fragility isn't an artifact of the default
seed.
""")

# ===========================================================================
# 8. Isn't this just AMIP?
# ===========================================================================
md(r"""
<a name="amip"></a>
## Isn't this just AMIP?

**AMIP** (Broderick, Giordano & Meager, 2020 preprint; published as Giordano, Meager & Broderick,
2026) asks a related question -- how much data would it take to flip a result -- but
approximately: a first-order linear estimate for a *continuous* estimate. k\* is an exact,
pairwise search over a *discrete* decision (who's #1). Checked directly below, not asserted: on
27 opponent pairs across all four cases, most diverge, and the linear approximation always needs
*more* deletions than the exact search, never fewer -- because it keeps using the *original*
sample size as periods are removed, while the exact search correctly shrinks that denominator.
""")

code("""
import numpy as np

def _amip_flip(d):
    T = len(d); theta = d.mean(); devs = d - theta
    cum = 0.0
    for i, idx in enumerate(np.argsort(-devs), start=1):
        cum += devs[idx]
        if theta - cum / T <= 0:
            return i
    return None  # never flips within T deletions

def _exact_flip(d):
    # Matches the package's own k*: deleting every period (remaining == 0) is an allowed,
    # trivially-flipping deletion, same convention as decision_breakdown.
    T = len(d); cum = d.sum()
    for i, idx in enumerate(np.argsort(-d), start=1):
        cum -= d[idx]
        remaining = T - i
        if remaining == 0:
            return i
        if cum / remaining <= 0:
            return i
    return None

for name, L, win in [("FluSight 2022-23", L_2223, winner), ("HELM", L_helm, winner_helm),
                      ("Open LLM Leaderboard v2", L_oll, winner_oll),
                      ("FluSight 2023-24 (robust case)", L_2324, winner_2324)]:
    diverge, total = 0, 0
    for m in L:
        if m == win:
            continue
        d = L[m] - L[win]
        lin, exact = _amip_flip(d), _exact_flip(d)
        diverge += (lin != exact)
        total += 1
    print(f"{name}: {diverge} of {total} opponents diverge (linear needs more deletions, or misses the flip entirely)")
""")

md("""
Starkest on the robust case: linear never predicts a flip at any of the 52 possible deletions,
while k\\* finds one at 32. The closer analog for the name is the clinical-trials Fragility Index
(Walsh et al., 2014) -- exact, finite-sample, and about a discrete decision, which neither
Hampel's (1971) asymptotic breakdown point nor the AMIP family fully share.
""")

# ===========================================================================
# 8.5. Isn't the deletion unit arbitrary?
# ===========================================================================
md(r"""
<a name="deletion-unit"></a>
## Isn't the deletion unit arbitrary?

It's genuinely a modeling choice -- week for 2022-23, jurisdiction for 2023-24, each matching how
that panel was built. We don't have the other unit's panel for either season, so testing a switch
directly isn't possible here. What *is* testable: does the 2022-23 verdict survive a **coarser**
version of the same unit -- pairing the 31 weeks into 2-week blocks -- and does it matter how the
one leftover week (31 is odd) gets handled?
""")

code("""
def _biweekly(v, keep_leftover):
    pairs = [v[i:i + 2].mean() for i in range(0, len(v) - len(v) % 2, 2)]
    if keep_leftover and len(v) % 2:
        pairs.append(v[-1])  # the odd week out becomes its own 1-week "block"
    return np.array(pairs)

for keep in (True, False):
    L_biweekly = {m: _biweekly(v, keep_leftover=keep) for m, v in L_2223.items()}
    w = pooled_winner(L_biweekly)
    # block=3, matching the weekly case above -- the biweekly series is still chronologically
    # ordered (a coarser version of the same time series), not an i.i.d. row order.
    members_bw, p_bw = model_confidence_set(L_biweekly, alpha=0.10, block=3)
    k_bw, opp_bw, _ = decision_breakdown(L_biweekly, a=w)
    n = len(next(iter(L_biweekly.values())))
    label = "keep leftover" if keep else "drop leftover"
    print(f"2-wk, {label} ({n}): MCS={len(members_bw)}/{len(L_biweekly)} (p={p_bw:.2f})  nominal #1={w}  k*={k_bw}/{n}")

# The claim above (the dropped leftover week is a *different* week from decision_breakdown's own
# k*=1 witness on the full weekly panel, but removing it alone flips the winner the same way) --
# shown directly, not just asserted. `removed` is still the full-panel hero case's own witness
# index from earlier in this notebook (section 1); print both weeks so the "different week" half
# of the claim is visible here too, not just the flip:
leftover_week = weeks_2223[-1]
witness_week = weeks_2223[removed[0]]
print(f"Full-panel single witness week: {witness_week}  vs. biweekly leftover week: {leftover_week}"
      f"  ({'same' if witness_week == leftover_week else 'different'} week)")
L_single_drop = {m: v[:-1] for m, v in L_2223.items()}
print(f"Dropping only the leftover week ({leftover_week}) from the original 31-week panel: "
      f"winner -> {pooled_winner(L_single_drop)}")
""")

md("""
**MCS stays 4 of 7 tied, both ways -- the verdict doesn't move.** What *does* move is the nominal
#1's name: keeping the leftover week as its own block stays `PSI-DICE`; dropping it flips to
`MOBS-GLEAM_FLUH`. That's a *different* week than the one `decision_breakdown` names as its own
minimal witness above -- but removing it alone flips the pooled winner the same way, so it isn't a
fluke of the biweekly grouping, just a different member of the same small set of individually-
sufficient weeks. That's the honest finding here -- even a straightforwardly-picked case still has
a preprocessing choice (the deletion unit, and how its edge case gets handled) behind the headline
numbers, and the thing that's been checked and holds is the MCS, not the specific nominal-#1 name.
""")

# ===========================================================================
# 9. Try it on your own data
# ===========================================================================
md(r"""
<a name="yourdata"></a>
## Try it on your own data

Same three functions, your own panel:

```python
from selection_fragility import model_confidence_set, decision_breakdown, pooled_winner

L = {"model_a": [...], "model_b": [...], "model_c": [...]}  # {model: per-period scores}
winner = pooled_winner(L)
members, p = model_confidence_set(L, alpha=0.10)
kstar, opponent, removed = decision_breakdown(L, a=winner)
```

Or the package's fuller report in one call -- a verdict, a minimum detectable edge, and a read on
whether your sample size can resolve the gap at all:

```python
from selection_fragility import LossPanel, report
panel = LossPanel.from_losses(L, labels=[...])
print(report(panel))
```

(`report()` hard-codes a 3-period block for its own MCS call; for a panel with no time order,
call `model_confidence_set(..., block=1)` directly instead, as this notebook does above.)

`card()`/`render_html()` above also have a one-line, copy-paste sentence and a shields.io-style
badge for a README or model card -- `render_line(js)` and `render_badge(js)` on any of the `js`
records computed above.

No install at all: paste your scoreboard into the live demo at
**[selectionfragility.org](https://selectionfragility.org)** -- runs the same package in your
browser via Pyodide, nothing you paste leaves the page.

R twin: `install.packages("selectionfragility")` *(CRAN review in progress at time of writing)*.

---

**Cite this package:** Rai, S. (2026). *selection-fragility: the decision breakdown point (k\\*)
and ranking-fragility diagnostics for forecast model selection.*
[10.5281/zenodo.22652326](https://doi.org/10.5281/zenodo.22652326) (concept DOI; this notebook
used v2.0.2).

**References:** Hansen, P. R., Lunde, A., & Nason, J. M. (2011). The Model Confidence Set.
*Econometrica*, 79(2), 453-497. [10.3982/ECTA5771](https://doi.org/10.3982/ECTA5771) · Hampel,
F. R. (1971). A general qualitative definition of robustness. *Annals of Mathematical
Statistics*, 42(6), 1887-1896. [10.1214/aoms/1177693054](https://doi.org/10.1214/aoms/1177693054)
· Walsh, M., Srinathan, S. K., McAuley, D. F., et al. (2014). The statistical significance of
randomized controlled trial results is frequently fragile: a case for a Fragility Index.
*Journal of Clinical Epidemiology*, 67(6), 622-628.
[10.1016/j.jclinepi.2013.10.019](https://doi.org/10.1016/j.jclinepi.2013.10.019) · Broderick, T.,
Giordano, R., & Meager, R. An Automatic Finite-Sample Robustness Metric: When Can Dropping a
Little Data Make a Big Difference? arXiv:2011.14999 (2020); published as Giordano, R., Meager,
R., & Broderick, T. (2026). *Phil. Trans. R. Soc. A*, 384(2321): Part I,
[10.1098/rsta.2025.0001](https://doi.org/10.1098/rsta.2025.0001); Part II,
[10.1098/rsta.2024.0614](https://doi.org/10.1098/rsta.2024.0614) · Huang, J. Y., Shen, Y., Wei,
D., & Broderick, T. (2025). Dropping Just a Handful of Preferences Can Change Top Large Language
Model Rankings. arXiv:2508.11847.
""")

# ===========================================================================
# Assemble + write
# ===========================================================================
nb = nbf.v4.new_notebook()
nb["cells"] = cells
nb["metadata"] = {
    "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
    "language_info": {"name": "python", "version": "3.11"},
}
nbf.validate(nb)
out_path = OUT / "leaderboard-fragility-examples.ipynb"
nbf.write(nb, str(out_path))
print(f"Wrote {len(cells)} cells to {out_path}")
