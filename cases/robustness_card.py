"""Robustness report card for a leaderboard panel. MCS = the inference gate; k* = the
robustness/breakdown diagnostic. Vendor-neutral: critiques a ranking METHOD, never a
specific model/lab. Emits: a styled text card, a styled HTML card ("good on the right"
orientation -- the meter runs TOO CLOSE on the left to CLEAR WINNER on the right), a
one-line copy-paste sentence, a shields.io-style badge string, and a machine-readable
JSON twin -- all from the SAME computed `js` dict, so every surface says the same thing
by construction."""
import html as _html
import json
import math
import warnings

import numpy as np

import selection_fragility as _sf
from selection_fragility import decision_breakdown, model_confidence_set, pooled_winner


def _fmt_num(x, decimals=2, suffix=""):
    """Render a possibly-None numeric field (degenerate inputs -- a zero mean, a near-zero
    variance -- produce None rather than inf/NaN) as text without crashing."""
    return "n/a" if x is None else f"{x:.{decimals}f}{suffix}"


def _fmt_p(p):
    """A fixed 2-decimal p-value reads as '0.00' whenever p < 0.005 -- which a strict alpha
    (e.g. Bonferroni-corrected across many panels) can legitimately still fail to reject,
    producing a self-contradictory 'fails to reject (p=0.00)'. Show more digits once 2 decimals
    would round to zero."""
    if p is None:
        return "n/a"
    return f"{p:.2f}" if p >= 0.005 else f"{p:.4f}"


def _plural(unit):
    """A plain 's' is wrong often enough on a caller-supplied `unit` ("country" -> "countrys")
    to be worth a one-line heuristic plural, even though none of the shipped units need it. Not
    exhaustive (English pluralization has many irregulars) -- deliberately conservative: an
    already-"s"-ending word is left alone rather than risk "periods" -> "periodses", since a
    plain trailing "s" is as likely to already be plural (periods, series) as genuinely singular
    (bus) for a caller's "unit" string."""
    u = str(unit)
    if not u:
        return u
    if u.endswith(("x", "z", "ch", "sh")):
        return u + "es"
    if u.endswith("s"):
        return u
    if len(u) > 1 and u[-1] == "y" and u[-2].lower() not in "aeiou":
        return u[:-1] + "ies"
    return u + "s"


def _block_boot_se(d, B=2000, block=3, seed=0):
    if block < 1:
        raise ValueError(f"card(): block must be >= 1 (i.i.d. resampling at block=1), got {block}.")
    rng = np.random.default_rng(seed)
    T = len(d)
    out = np.empty(B)
    for b in range(B):
        idx = []
        while len(idx) < T:
            s = rng.integers(0, T)
            idx += [(s + j) % T for j in range(block)]
        out[b] = d[np.array(idx[:T])].mean()
    return float(out.std(ddof=1))


def card(L, labels, *, dataset, metric, unit="period", lower_is_better=True, alpha=0.10, block=3):
    """Compute the robustness verdict for a leaderboard panel `L` (dict: model -> array of
    per-period scores) over `labels` (the period names). Returns (text_card, js) where `js`
    is the single machine-readable record that `render_html`/`render_badge`/`render_line`
    all read from — nothing is computed twice, so the card/badge/line/HTML can never disagree.

    `block` is the circular block-bootstrap block length, used for BOTH the MCS call and the
    margin-SE calculation. The package's own default (block=3) is tuned for genuinely time-ordered
    panels (deletion unit = a real time period, e.g. forecast weeks), where nearby periods are
    plausibly dependent. For a panel whose rows have NO temporal/sequential meaning (benchmark
    scenarios, evaluation tasks, US states in alphabetical order, ...) any block>1 imposes a fake
    dependence structure that comes purely from row order -- pass block=1 (i.i.d. resampling) for
    those. (The package's own internal shrink rule -- block>=T triggers block=max(1, T//2) --
    means any block>=T shrinks regardless of T, but only collapses all the way to block=1 when T<=3
    too; at larger T a block>=T still shrinks, just not down to 1, e.g. T=10 with block>=10 shrinks
    to block=5, not block=1. So this caveat has no teeth only in that narrower T<=3-and-block>=T
    case; checked directly at T=2, T=3, and T=10.) Caller's responsibility:
    this function has no way to detect row ordering on its own.

    Verdict, MCS membership, k*, and `gap_bootstrap_se_mult` are all invariant to the metric's
    POSITIVE scale and additive baseline (checked directly: identical under 1e-6x-1e6x rescaling
    and under additive shifts of the whole panel, since MCS/k* depend only on pairwise differences
    and a common shift cancels in those). A NEGATIVE scale factor is a different case, not a bug:
    it flips which model is actually better, so it must be paired with also flipping
    `lower_is_better` -- passed alone, it changes the verdict for a real reason (checked directly:
    exact invariance is restored once `lower_is_better` is flipped to match). `gap_pct` (the
    winner's lead as a % of its OWN raw mean) is NOT shift-invariant -- it depends on the metric's
    zero-point convention, and shrinks toward 0 as an additive shift pushes the winner's mean AWAY
    from zero. Shifting it TOWARD zero does the opposite: `gap_pct` grows without bound as the
    winner's mean approaches zero (checked directly: into the tens of millions of percent just
    before the floor below), then drops straight to None once `means_raw[win]` is too close to
    zero relative to the winner's own scale to divide by meaningfully -- there is no smooth
    in-between near a sign-crossing baseline. Read `gap_pct` as scale-dependent commentary, not a
    portable number; `gap_bootstrap_se_mult` is the one of the two that travels across metrics with
    different zero-point conventions.

    Scaling note for a much larger panel than this notebook's own examples (K<=8, T<=52, all
    comfortably sub-second): this helper's own bootstrap-SE loop is a plain Python loop over B
    reps (not vectorized), and its flip-set count (when k*==1, the typical outcome for a fragile
    ranking) re-runs the package's own decision_breakdown() once per period. Both stay fast at
    this notebook's scale (confirmed: sub-second throughout). decision_breakdown() alone stays fast
    even at much larger scale (checked directly: well under a tenth of a second through K=50,
    T=10000) -- but the package's own model_confidence_set() does NOT: it's commonly the dominant
    cost once K and T are both in that range (checked directly: multi-second to 30+ seconds at
    K=50, T=1000-10000), and this helper's own bootstrap-SE loop adds further overhead on top of
    that. For a leaderboard panel much bigger than the ones shown here, call the package's own
    `report()` API directly rather than this notebook's convenience wrapper -- checked directly as
    substantially faster in practice (e.g. ~40x at K=50, T=2000 on an unresolved panel, ~4-5x on a
    strongly-identified one); `report()` has its own documented cost cliff on a very large,
    strongly-identified panel, so this isn't a free pass at arbitrary scale either. One caveat on
    that speed advice: `report()` hard-codes a 3-period block for its own MCS call and exposes no
    `block` argument, so on a panel with no time order it can give a smaller, less-fragile-looking
    tied set than this helper's `block=1` -- for a large non-time-ordered panel, call
    `model_confidence_set(..., block=1)` yourself rather than `report()`."""
    models = list(L)
    K = len(models)
    labels = list(labels)  # a pandas Series/Index would otherwise make `labels[i]` a LABEL lookup,
                            # not a positional one, silently mismatching every pivotal period's name
    T = len(labels)
    if K < 2:
        raise ValueError(f"card(): need at least 2 models to compare a ranking, got {K}.")
    if T < 2:
        raise ValueError(f"card(): need at least 2 {_plural(unit)} to compute a deletion-robustness diagnostic, got {T}.")
    for m in models:
        arr = np.asarray(L[m], dtype=float)
        if len(arr) != T:
            raise ValueError(f"card(): model '{m}' has {len(arr)} values but `labels` has {T} -- "
                              f"every model's array must have exactly one value per label.")
        if not np.all(np.isfinite(arr)):
            raise ValueError(f"card(): model '{m}' has a non-finite value (NaN/inf) -- drop or "
                              f"impute those periods before calling card().")
    if isinstance(block, bool) or not float(block).is_integer():
        raise ValueError(f"card(): block must be a whole number >= 1, got {block!r}.")
    block = int(block)
    if block < 1:
        raise ValueError(f"card(): block must be >= 1 (i.i.d. resampling at block=1), got {block}.")
    sign = 1.0 if lower_is_better else -1.0
    means_raw = {m: float(np.mean(L[m])) for m in models}                 # original units/orientation
    L_signed = {m: sign * np.asarray(L[m], dtype=float) for m in models}  # internal: lower = better, everywhere
    score = {m: sign * means_raw[m] for m in models}
    rank = sorted(models, key=lambda m: (score[m], str(m)))  # name as tiebreak: an exact-mean tie
    # (common on 0/1 or rounded scores) must not let dict insertion order silently pick runner_up
    # `win` MUST come from the package's own `pooled_winner` (exact-sum arithmetic, package's tie
    # convention), not a locally reimplemented argmin on `np.mean` -- the two can disagree on a
    # near-exact tie, which can make card() report a different "nominal winner" than the one
    # decision_breakdown() computes k* and the opponent against. Passing `a=win` explicitly below
    # keeps every downstream calculation pinned to this same, single source of truth for the winner.
    win = pooled_winner(L_signed)
    if win != rank[0]:
        rank.remove(win)
        rank.insert(0, win)
    run = rank[1]
    # `win`'s score should always be <= `run`'s by construction (win is supposed to be the best).
    # On an adversarial near-exact tie, pooled_winner's own tie floor can pick a `win` whose raw
    # mean isn't quite the lowest (resolved by name instead) -- clamped at 0 rather than shown as a
    # nonsensical negative "lead": there's no real margin to report in that regime regardless.
    gap = max(0.0, score[run] - score[win])
    d = L_signed[run] - L_signed[win]                                     # per-period lead of winner
    # None (not inf, and not a meaningless huge/tiny number from dividing by something that's
    # effectively zero) when the comparison isn't meaningful, so it renders as "n/a" -- can
    # genuinely happen on a reader's own data (card() is offered for exactly that in the "run it on
    # your own data" section). Both floors are relative to a scale tied to the quantity being
    # divided, not to the panel's raw means, so a real, large standardized gap isn't suppressed
    # just because the underlying means themselves happen to be huge (e.g. ~1e10).
    _win_scale = max(float(np.abs(L_signed[win]).max()), abs(means_raw[win]), 1e-300)
    gap_pct = 100 * gap / abs(means_raw[win]) if abs(means_raw[win]) > 1e-6 * _win_scale else None
    _d_scale = max(float(np.abs(d).max()), abs(gap), 1e-300)
    # Match the package's own block-shrink rule (mcs.py: T<=block -> block=max(1, T//2)) so the
    # margin's bootstrap SE and the MCS call use the SAME effective block -- otherwise a short
    # panel silently computed its SE at an unshrunk, uninformative block length.
    block_eff = block if T > block else max(1, T // 2)
    se = _block_boot_se(d, block=block_eff, seed=0)
    gap_se = gap / se if se and se > 1e-6 * _d_scale else None
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        mcs_members, mcs_p = model_confidence_set(L_signed, alpha=alpha, block=block)
        kstar, opp, removed, ties = decision_breakdown(L_signed, a=win, return_ties=True)
        # Drop the package's own small-sample-regime warning text here: card() already renders
        # its own version of that caveat whenever small_T is true, so showing both doubles up the
        # same point in the same caveat box. Other warnings (K>T "looks transposed", block-shrink)
        # are NOT duplicated anywhere else, so those are kept.
        pkg_warnings = [str(w.message) for w in caught if "small-sample regime" not in str(w.message)]
    # The pooled winner and the MCS come from two different package routines (pooled_winner's exact
    # tie floor vs. mcs()'s own elimination), so on an adversarial near-exact tie they can disagree
    # about whether the winner is even IN the tied set -- card() must not silently render
    # "point-identified"/"CLEAR WINNER" when that's happened; it's a real disagreement to flag, not
    # a normal "identified" result.
    winner_in_mcs = win in mcs_members
    identified = len(mcs_members) == 1 and winner_in_mcs
    opponent_ties = [str(x) for x in ties] if len(ties) > 1 else []  # >1 binding opponent: the
    # package's own docs say to report the range, not pretend `opp` is the unique answer
    pivotal_labels = [labels[i] for i in removed]
    # Full flip-set at k*=1: how many single deletions flip the winner, not just the one named.
    # Every per-deletion check is pinned to the same `win` via decision_breakdown's own a= argument,
    # so the count can't depend on model naming or a locally reimplemented tie rule.
    flipset = 0
    if kstar == 1:
        for i in range(T):
            reduced = {m: np.delete(L_signed[m], i) for m in models}
            k_reduced, _, _ = decision_breakdown(reduced, a=win)
            if k_reduced == 0:
                flipset += 1
    small_T = T / K < 10  # matches the package's own mcs.py small-sample-regime threshold
    k_small = kstar <= max(1, math.ceil(0.05 * T))
    verdict = (
        "WINNER NOT IN MCS" if not winner_in_mcs else
        "CLEAR WINNER" if identified and not k_small else
        "TOO CLOSE TO CALL" if (not identified and k_small) else
        "NARROW"
    )
    # positional robustness measure for the meter marker ONLY (never reported as a number itself)
    robust_position = (0.5 if identified else 0.0) + 0.5 * min(1.0, kstar / (0.3 * T))

    js = dict(
        tool="selection-fragility", url="selectionfragility.org", dataset=dataset, metric=metric,
        orientation="lower_is_better" if lower_is_better else "higher_is_better",
        n_models=K, n_periods=T, delete_unit=unit, alpha=alpha, verdict=verdict,
        mcs_size=len(mcs_members), mcs_members=list(mcs_members), identified=identified, k_small=k_small,
        winner_in_mcs=winner_in_mcs, robust_position=robust_position,
        mcs_p=round(mcs_p, 4), kstar=kstar, kstar_flip_set=flipset, opponent_ties=opponent_ties,
        pivotal_labels=[str(x) for x in pivotal_labels],
        nominal_winner=win, runner_up=run, opponent=opp,
        gap_pct=(round(gap_pct, 3) if gap_pct is not None else None),
        gap_bootstrap_se_mult=(round(gap_se, 3) if gap_se is not None else None),
        bootstrap=dict(B=2000, block=block_eff, seed=0), small_sample=small_T,
        package_warnings=pkg_warnings,
        means=means_raw, rank=rank, version=_sf.__version__,
    )

    out = _render_text(js)
    return out, js


def _render_text(js):
    K, T = js["n_models"], js["n_periods"]
    unit = js["delete_unit"]
    icon = {"CLEAR WINNER": "✓", "NARROW": "◐", "TOO CLOSE TO CALL": "⚠", "WINNER NOT IN MCS": "⚠"}[js["verdict"]]
    ori = "lower=better" if js["orientation"] == "lower_is_better" else "higher=better"
    L1 = f"ROBUSTNESS · {js['dataset']} · {js['metric']} ({ori}) · {K} models × {T} {_plural(unit)} · delete-unit: {unit}"
    out = [L1, "═" * len(L1), f"  {icon}  {js['verdict']}"]
    if not js["winner_in_mcs"]:
        out.append("     NOTE: the nominal #1 (by mean score) is NOT in the computed tied set below --")
        out.append("     the package's winner-selection and its MCS elimination disagree on this panel")
        out.append("     (an adversarial near-exact tie). Treat this result as undetermined, not as a")
        out.append("     clean 'winner' or 'tie' either way.")
    elif js["small_sample"]:
        if not js["identified"]:
            out.append(f"     small sample (T/K≈{T/K:.1f}, package threshold T/K<10): per the package's own")
            out.append("     docs, a tied set this size can reflect LOW POWER as much as a genuine tie --")
            out.append("     read it as 'cannot be distinguished at this sample size,' not as a well-powered")
            out.append("     'these models are equivalent.'")
        else:
            out.append(f"     small sample (T/K≈{T/K:.1f}, package threshold T/K<10): per the package's own")
            out.append("     docs, the elimination step itself over-rejects at small T on panels where models")
            out.append("     truly are tied (~2.6x oversized at K=6/T=30/alpha=0.10) -- since correcting that")
            out.append("     can only ENLARGE the surviving set, a singleton here is weaker evidence of")
            out.append("     point identification than its own p-value suggests.")
    if js.get("package_warnings"):
        out.append(f"     package warning: {js['package_warnings'][0]}")
    out.append("")
    dots = "●" * js["mcs_size"] + "○" * (K - js["mcs_size"])
    _boot_desc = "i.i.d. bootstrap" if js["bootstrap"]["block"] == 1 else f"block-bootstrap, block={js['bootstrap']['block']}"
    if not js["winner_in_mcs"]:
        mcs_gloss = ("winner-selection and MCS elimination disagree on this panel (adversarial "
                     "near-exact tie) — undetermined, not a winner or a tie")
    elif not js["identified"]:
        mcs_gloss = (
            f"winner not uniquely determined; fails to reject equal skill at α={js['alpha']:g} (p={_fmt_p(js['mcs_p'])}, "
            f"{_boot_desc}) — a failure to reject is not proof of equal skill")
    else:
        mcs_gloss = "best model distinguished from all others (point-identified)"
    k_small = js["k_small"]
    opp_tie_note = (f" (tied with {len(js['opponent_ties']) - 1} other model(s) for fewest deletions; "
                     f"package docs: report the range, not a single name)" if js.get("opponent_ties") else "")
    k_gloss = (
        "already tied with the runner-up before deleting anything" if js["kstar"] == 0 else
        (f"of {T} {_plural(unit)} flips the #1's head-to-head vs {js['opponent']}{opp_tie_note}"
         + (f"  ({js['kstar_flip_set']} of {T} {_plural(unit)} do it on their own)" if js["kstar_flip_set"] > 1 else ""))
    ) if k_small else f"{_plural(unit)} must be deleted to flip ({round(100 * js['kstar'] / T)}% of {T})"
    out += [
        "  MODEL CONFIDENCE SET — the inference        BREAKDOWN POINT k* — robustness",
        f"    {js['mcs_size']} of {K} tied   {dots:<12}              {js['kstar']}",
        f"    {mcs_gloss:<44}  {k_gloss}", "",
        f"  Nominal #1: {js['nominal_winner']} — ahead by {_fmt_num(js['gap_pct'], suffix='%')} "
        f"({_fmt_num(js['gap_bootstrap_se_mult'])} bootstrap SE). "
        f"Descriptive, conditional on the realized winner.", "",
        f"  Badge:  {render_badge(js)[0]}   ({render_badge(js)[1]})",
        f'  Line :  "{render_line(js)}"',
        "  ▸ details: pivotal periods · MCS p · means · reps/block/seed · JSON twin",
    ]
    return "\n".join(out)


def _mcs_is_top_rank(js):
    """Whether the MCS members are exactly rank[0:mcs_size] -- i.e. whether "the top N" is an
    accurate description. The MCS is a studentized-elimination set, not a rank cutoff, so this is
    often false (confirmed: false in 48 of 400 random panels) -- when it is, a card must not say
    "the top N", which is a different and stronger claim than "N of K, including the #1"."""
    return set(js["rank"][: js["mcs_size"]]) == set(js["mcs_members"])


def render_line(js):
    """The one-sentence, copy-paste robustness line for a README / model card / paper table."""
    alpha = js["alpha"]
    if not js["winner_in_mcs"]:
        return (f"Ranking robustness (selectionfragility.org): UNDETERMINED on this panel -- the "
                f"nominal #1 (by mean score) is not in the computed tied set of {js['mcs_size']} of "
                f"{js['n_models']} (an adversarial near-exact tie between the package's winner-selection "
                f"and its MCS elimination); treat this result as inconclusive, not as a winner or a tie.")
    flip = (f"the winner is already tied with the runner-up before deleting anything." if js["kstar"] == 0 else
             f"it takes deleting k*={js['kstar']} of {js['n_periods']} {_plural(js['delete_unit'])} "
             f"(adversarially chosen) to flip the #1's head-to-head vs {js['opponent']}.")
    if js["identified"]:
        return (f"Ranking robustness (selectionfragility.org): the winner is point-identified "
                f"(MCS=1 of {js['n_models']}, α={alpha:g}); {flip}")
    if js["mcs_size"] == js["n_models"]:
        tied_desc = f"all {js['n_models']}"
    elif _mcs_is_top_rank(js):
        tied_desc = f"the top {js['mcs_size']} of {js['n_models']}"
    else:
        tied_desc = f"{js['mcs_size']} of {js['n_models']} (including the #1)"
    return (f"Ranking robustness (selectionfragility.org): {tied_desc} "
            f"models are statistically indistinguishable (MCS, α={alpha:g}); {flip}")


def render_badge(js):
    """The shields.io-style badge string: label | value | config, all denominators stamped.
    The config tag deliberately carries no dataset/institution name -- only the panel's own
    shape (K models x T units, alpha) -- so the same badge can't read as an institutional verdict
    (e.g. a bare "CDC" next to "too close to call" with no context), and two differently-shaped
    panels never produce the same config tag by accident."""
    _unit = js.get("delete_unit")
    unit = str(_unit) if _unit is not None else "unit"
    cfg = f"{js['n_models']}x{js['n_periods']}{unit[:1]} · α{js['alpha']:g}"
    return f"robustness: {js['verdict'].lower()} · MCS={js['mcs_size']}/{js['n_models']} · k*={js['kstar']}/{js['n_periods']}", cfg


_CSS = """
.rf-card{--bg:#f7f8fa;--card:#fff;--ink:#0f1117;--t2:#5b616e;--line:#e3e6eb;
      --accent:#2f6bff;--amber:#b8780a;--amber-bg:#fdf5e6;--green:#0f9d6b;--mono:'JetBrains Mono',monospace}
.rf-card, .rf-card *{box-sizing:border-box}
.rf-card{max-width:760px;margin:0 auto;background:var(--card);border:1px solid var(--line);
      border-radius:14px;padding:24px 26px;box-shadow:0 1px 2px rgba(16,17,23,.04);
      font-family:Inter,system-ui,sans-serif;color:var(--ink)}
.rf-config{font-family:var(--mono);font-size:12px;color:var(--t2);letter-spacing:.2px;margin-bottom:18px}
.rf-config b{color:var(--ink);font-weight:600}
.rf-verdict{display:flex;align-items:center;gap:10px;font-family:'Space Grotesk',sans-serif;
         font-weight:700;font-size:28px;letter-spacing:-.5px}
.rf-verdict.fragile{color:var(--amber)} .rf-verdict.robust{color:var(--green)} .rf-verdict.narrow{color:#b8780a}
.rf-verdict .chip{font-size:13px;font-weight:700;border-radius:999px;padding:2px 10px;font-family:var(--mono);
      background:var(--amber-bg);color:var(--amber);border:1px solid #f0dcb4}
.rf-meter{margin:14px 0 4px;display:flex;align-items:center;gap:10px;font-size:11px;color:var(--t2);font-family:var(--mono)}
.rf-track{position:relative;flex:1;height:8px;border-radius:999px;
       background:linear-gradient(90deg,var(--amber),#e6c200 45%,var(--green))}
.rf-mark{position:absolute;top:-4px;width:16px;height:16px;border-radius:50%;background:var(--ink);
      border:3px solid #fff;box-shadow:0 0 0 1px var(--ink);transform:translateX(-50%)}
.rf-caveat{margin:10px 0 0;font-size:12.5px;color:var(--amber);background:var(--amber-bg);
        border:1px solid #f0dcb4;border-radius:8px;padding:7px 11px}
.rf-tiles{display:flex;gap:14px;margin:20px 0 6px}
@media (max-width:480px){.rf-tiles{flex-direction:column}}
.rf-tile{flex:1;border:1px solid var(--line);border-radius:10px;padding:14px 16px}
.rf-tile .lbl{font-size:11px;font-weight:600;letter-spacing:.6px;text-transform:uppercase;color:var(--t2)}
.rf-tile .sub{font-size:11px;color:var(--t2);margin-top:1px}
.rf-mcsval{font-family:'Space Grotesk',sans-serif;font-weight:700;font-size:22px;margin-top:8px}
.rf-dots{font-family:var(--mono);font-size:18px;letter-spacing:3px;margin:6px 0 4px;color:var(--accent)}
.rf-gloss{font-size:12.5px;color:var(--ink);line-height:1.45;margin-top:4px}
.rf-gloss .mut{color:var(--t2)}
.rf-kbig{font-family:var(--mono);font-weight:700;font-size:54px;line-height:1;margin:4px 0 2px}
.rf-kbig.fragile{color:var(--amber)} .rf-kbig.robust{color:var(--green)}
.rf-kof{font-size:12.5px;color:var(--ink);line-height:1.45}
.rf-flip{color:var(--amber);font-weight:600}
.rf-band{margin:18px 0 2px;overflow-x:auto}
.rf-band svg{min-width:700px}
.rf-nominal{font-size:13px;color:var(--ink);margin:16px 0 0;line-height:1.5}
.rf-nominal .mut{color:var(--t2)}
.rf-artifacts{margin-top:18px;border-top:1px dashed var(--line);padding-top:14px;display:grid;gap:9px}
.rf-badge{display:inline-flex;font-family:var(--mono);font-size:12px;border-radius:5px;overflow:hidden;
       border:1px solid var(--line);width:fit-content}
.rf-badge .k{background:#55595f;color:#fff;padding:3px 8px}
.rf-badge .v{background:var(--amber);color:#fff;padding:3px 8px}
.rf-badge.robust .v{background:var(--green)}
.rf-cfgtag{font-family:var(--mono);font-size:11px;color:var(--t2);margin-left:8px}
.rf-line{font-size:12.5px;background:var(--bg);border:1px solid var(--line);border-radius:8px;
      padding:9px 12px;font-family:var(--mono);line-height:1.5;color:var(--ink)}
.rf-details{font-size:11.5px;color:var(--t2);font-family:var(--mono)}
.rf-u{color:var(--accent)}
"""


def _label_width(name):
    """Estimate a label's pixel width at 10px JetBrains Mono (monospace, ~6.3px/char)."""
    return 6.3 * len(str(name)) + 8


def _clamp_label(name, max_chars=36):
    """Truncate a display label for the SVG only (the full name is always available elsewhere
    on the card -- the config strip, the JSON twin). A model name run through the real HF Hub
    can be arbitrarily long; without this an unlucky name runs off the chart's left edge."""
    s = str(name)
    return s if len(s) <= max_chars else s[: max_chars - 1] + "…"


def _tie_band_svg(js):
    """A one-lane strip: each model plotted by its ACTUAL mean score (not just by rank), the
    MCS members shaded as a tied band, the nominal winner crowned. 'better' is always on the
    right (matches the meter). Every model gets a DOT; only a de-cluttered subset gets a TEXT
    label, so names never collide regardless of K or how tightly models are packed. Non-winner
    MCS members are never individually labeled -- the "N tied" bracket already says that;
    labeling them too just repeats the same fact in cramped type. Excluded (non-MCS) candidates
    that lose the greedy declutter race still get a dot, never a silently-dropped reader-visible
    count -- a "+N more" note reports how many were left unlabeled."""
    rank = js["rank"]  # best -> worst, internal (sign-adjusted) order
    K = len(rank)
    left, right = 70, 650
    sign = 1.0 if js["orientation"] == "lower_is_better" else -1.0
    score = {m: sign * js["means"][m] for m in rank}  # lower = better, consistent with `rank`'s order
    lo, hi = min(score.values()), max(score.values())
    span = hi - lo
    # Relative tolerance: scores that differ only by floating-point noise (e.g. an exact-sum
    # tie computed via a mean) must fall through to the even-spacing branch below, not get
    # that noise rescaled into a full-axis-width difference.
    if span > 1e-9 * max(abs(lo), abs(hi), 1e-300):
        xs = {m: right - (right - left) * (score[m] - lo) / span for m in rank}
    else:
        # every model scores identically -- there is no "value" axis to place dots on; fall
        # back to even spacing so K distinct dots are still visible rather than one overlapping blob.
        xs = {m: right - (right - left) * (i / max(1, K - 1)) for i, m in enumerate(rank)}
    mcs_set = set(js["mcs_members"])
    winner = js["nominal_winner"]
    idx_of = {m: i for i, m in enumerate(rank)}
    mcs_idx = sorted(idx_of[m] for m in mcs_set)
    mcs_contiguous = not mcs_idx or mcs_idx == list(range(mcs_idx[0], mcs_idx[-1] + 1))
    circles = [
        f'<circle cx="{xs[m]:.0f}" cy="52" r="{6.5 if m == winner else 5}" '
        f'fill="{"#b8780a" if m == winner else ("#2f6bff" if m in mcs_set else "#9aa0a8")}"/>'
        for m in rank
    ]

    # The winner's dot is placed by its ACTUAL score (the `xs` mapping above), not forced to the
    # rightmost position: `pooled_winner`'s own tie-break can name a winner whose raw mean isn't
    # quite the lowest (resolved by name instead, see `win != rank[0]` above), so the winner can
    # land anywhere in value-space, including near the left edge. Its label therefore needs the
    # same boundary-aware anchor every other candidate label gets -- hardcoding "end" here would
    # run the crowned label off the left edge of the viewBox in exactly that adversarial-tie case.
    # Non-winner candidates can land anywhere too, including the
    # viewBox's left edge for a long name at the worst rank, so THEIR anchor is chosen per-label
    # to keep the box inside [4, 696] -- centered when there's room, else start/end -- before
    # the greedy left-to-right declutter runs.
    VB_MIN, VB_MAX = 4, 696

    def _label_box(x, w):
        if x - w / 2 < VB_MIN:
            return "start", x, (x, x + w)
        if x + w / 2 > VB_MAX:
            return "end", x, (x - w, x)
        return "middle", x, (x - w / 2, x + w / 2)

    texts = []
    wx = xs[winner]
    winner_label = _clamp_label(winner)
    win_w = _label_width(winner_label) + 22  # + room for the crown glyph
    winner_anchor, _, _ = _label_box(wx, win_w)
    if winner_anchor == "start":
        wtx = wx + 6
        winner_markup = f'&#9819; {_html.escape(winner_label)}'
        placed = [(wtx - 6, wtx + win_w, winner)]
    elif winner_anchor == "end":
        wtx = wx - 6
        winner_markup = f'{_html.escape(winner_label)} &#9819;'
        placed = [(wtx - win_w, wtx + 6, winner)]
    else:
        # "middle" means _label_box found the label fits CENTERED on the dot's own x -- a weaker
        # requirement than "end", which needs the full label width clear to the dot's LEFT.
        # Collapsing "middle" into "end" (as an earlier version of this code did) can therefore
        # still push the label off the left edge in exactly the adversarial-tie case this
        # boundary-aware anchor exists to handle. Honor "middle" directly instead.
        wtx = wx
        winner_markup = f'{_html.escape(winner_label)} &#9819;'
        placed = [(wtx - win_w / 2, wtx + win_w / 2, winner)]
    texts.append(
        f'<text x="{wtx:.0f}" y="34" text-anchor="{winner_anchor}" '
        f'fill="#b8780a" font-weight="700">{winner_markup}</text>'
    )
    candidates = sorted((m for m in rank if m != winner and m not in mcs_set), key=lambda m: xs[m])
    n_placed_before = len(placed)
    for m in candidates:
        x = xs[m]
        label = _clamp_label(m)
        w = _label_width(label)
        anchor, tx, (x0, x1) = _label_box(x, w)
        if all(x1 < p0 - 6 or x0 > p1 + 6 for p0, p1, _ in placed):
            placed.append((x0, x1, m))
            texts.append(f'<text x="{tx:.0f}" y="40" text-anchor="{anchor}" fill="#5b616e">{_html.escape(label)}</text>')
    # The greedy declutter above can lose the race for most excluded candidates once K is
    # moderately large or scores cluster -- every one still gets its dot (drawn unconditionally
    # above in `circles`), but with no "+N more" note a reader has no way to tell, from the card
    # alone, how many excluded models exist beyond whichever 1-2 happened to get labeled.
    n_unlabeled = len(candidates) - (len(placed) - n_placed_before)
    if n_unlabeled > 0:
        # Bottom-left, not top-right: the winner's own label (y=34) and the "better (right-arrow)"
        # caption (y=13) both commonly sit right-anchored near `right`, since the winner is often
        # near the best/right end -- a note placed there collides with one or both (confirmed via
        # rendered screenshot). Nothing else in the card occupies this row at the left edge.
        texts.append(
            f'<text x="{left:.0f}" y="86" text-anchor="start" fill="#5b616e">'
            f'+{n_unlabeled} more (unlabeled, see dots)</text>'
        )
    # MCS band rectangle spans the tied members' x-range -- ONLY when they are contiguous in
    # rank order. A statistically tied set need not be the top-N by rank (see `mcs_contiguous`
    # above); drawing one solid band across a gap would visually claim a model is "in" the tied
    # set when it is not. When non-contiguous, every member still gets its dot colored blue --
    # that's the ground truth; we just don't draw a single enclosing rectangle over it.
    mcs_xs = [xs[m] for m in rank if m in mcs_set]
    excluded_xs = [xs[m] for m in rank if m not in mcs_set]
    band = ""
    if mcs_contiguous and len(mcs_xs) >= 1:
        mcs_lo, mcs_hi = min(mcs_xs), max(mcs_xs)
        # Clamp the padding so it can never visually reach a non-member dot: when dots sit close
        # together in value-space (not just rank-space, since position is now value-based), a flat
        # +/-14 pad could extend the "tied" rectangle over an excluded neighbor even though the
        # contiguity check passed. Reserve a fixed clearance (dot radius + a small gap) from the
        # NEIGHBOR's position, not just half the center-to-center distance -- halving it still let
        # the band reach a neighbor's visible circle when dots sit only a few px apart (the dots
        # have real radius, they aren't points). If that pushes the pad to 0 or negative, the tied
        # dot's own circle can be slightly clipped by the band edge instead -- an acceptable
        # cosmetic compromise, since the alternative (visually including an excluded model in the
        # tied band) is a correctness problem, not a cosmetic one. <=/>= (not strict <, >) also
        # catches a neighbor sitting at the exact same x as the tied region's edge.
        _DOT_R, _CLEAR = 6.5, 3.0
        left_neighbors = [x for x in excluded_xs if x <= mcs_lo]
        right_neighbors = [x for x in excluded_xs if x >= mcs_hi]
        # With no excluded neighbor on a side, the only remaining boundary is the plot's own
        # axis edge (`left`/`right`) -- the flat 14px pad must be clamped against that too, or
        # an all-tied (or edge-tied) panel draws the band past where the axis line itself starts.
        left_pad = (min(14, max(0.0, mcs_lo - (max(left_neighbors) + _DOT_R + _CLEAR))) if left_neighbors
                    else min(14, max(0.0, mcs_lo - left)))
        right_pad = (min(14, max(0.0, (min(right_neighbors) - _DOT_R - _CLEAR) - mcs_hi)) if right_neighbors
                     else min(14, max(0.0, right - mcs_hi)))
        bx0, bx1 = mcs_lo - left_pad, mcs_hi + right_pad
        band = (f'<rect x="{bx0:.0f}" y="42" width="{bx1 - bx0:.0f}" height="20" rx="5" '
                f'fill="#2f6bff" opacity="0.10" stroke="#2f6bff" stroke-dasharray="3 3"/>'
                f'<text x="{(bx0 + bx1) / 2:.0f}" y="80" text-anchor="middle" fill="#2f6bff">'
                f'&#9492; MCS &middot; {len(mcs_xs)} tied &#9484;</text>')
    if not js["winner_in_mcs"]:
        caption = (f"The crowned dot (by mean score) is <b>not</b> in the shaded tied set — the "
                   f"package's winner-selection and its MCS elimination disagree on this panel. "
                   f"Read this result as undetermined, not as a winner or a tie.")
    elif js["identified"]:
        caption = "The winner is one dot, well clear of the rest." if not js["k_small"] else \
            "The winner is point-identified, but only barely — see k* on the right: a handful of deletions would still flip it."
    elif js["mcs_size"] == K:
        caption = "All dots (shaded) are statistically tied — the &ldquo;winner&rdquo; is one dot inside that cluster, not a lone leader."
    elif not mcs_contiguous:
        caption = (f"{js['mcs_size']} of {K} models (highlighted dots) are statistically tied — not simply "
                   f"“the top {js['mcs_size']} by rank,” since a lower-ranked model can tie while "
                   f"one ranked above it does not.")
    else:
        caption = f"The top {js['mcs_size']} dots (shaded) are statistically tied — the &ldquo;winner&rdquo; is one dot inside that cluster, not a lone leader."
    return (
        f'<div class="rf-band"><svg width="100%" viewBox="0 0 700 88" font-family="JetBrains Mono, monospace" font-size="10">'
        f'<text x="{left}" y="13" fill="#5b616e">&#9668; worse</text>'
        f'<text x="{right}" y="13" text-anchor="end" fill="#5b616e">better &#9658;</text>'
        f'<line x1="{left}" y1="52" x2="{right}" y2="52" stroke="#e3e6eb" stroke-width="2"/>'
        f'{band}{"".join(circles)}{"".join(texts)}</svg>'
        f'<div style="font-size:11.5px;color:var(--t2,#5b616e);margin-top:-2px">{caption}</div></div>'
    )


def render_html(js, *, source_note=None, standalone=True):
    """The styled card design ("good on the right" orientation), rendered
    from the SAME `js` record `card()` produced — so the HTML can never drift from the text/
    badge/line. Pass `standalone=False` to get just the `.rf-card` fragment (for embedding),
    or True (default) for a full, styleable HTML document."""
    K, T = js["n_models"], js["n_periods"]
    unit = _html.escape(str(js["delete_unit"]))
    verdict = js["verdict"]
    vclass = {"CLEAR WINNER": "robust", "TOO CLOSE TO CALL": "fragile", "NARROW": "narrow",
              "WINNER NOT IN MCS": "fragile"}[verdict]
    icon = {"CLEAR WINNER": "&#10003;", "NARROW": "&#9680;", "TOO CLOSE TO CALL": "&#9888;",
            "WINNER NOT IN MCS": "&#9888;"}[verdict]
    ori = "lower=better" if js["orientation"] == "lower_is_better" else "higher=better"
    pos = max(0, min(100, round(js["robust_position"] * 100)))
    dots = "".join('<span style="color:var(--accent,#2f6bff)">&#9679;</span>' for _ in range(js["mcs_size"])) + \
           "".join('<span style="color:var(--line,#e3e6eb)">&#9675;</span>' for _ in range(K - js["mcs_size"]))
    _boot_desc = "i.i.d. bootstrap" if js["bootstrap"]["block"] == 1 else f"block-bootstrap, block={js['bootstrap']['block']}"
    if not js["winner_in_mcs"]:
        mcs_gloss = ('<b>Winner-selection and MCS elimination disagree</b> on this panel '
                     '<span class="mut">(an adversarial near-exact tie) &mdash; undetermined, not a '
                     'winner or a tie.</span>')
    elif not js["identified"]:
        mcs_gloss = (
            f"Winner <b>not uniquely determined</b>. <span class=\"mut\">Fails to reject equal skill at &alpha; = "
            f"{js['alpha']:g} (p = {_fmt_p(js['mcs_p'])}, {_boot_desc}) &mdash; a failure to reject is "
            f"not proof of equal skill.</span>")
    else:
        mcs_gloss = "Best model <b>distinguished from all others</b> <span class=\"mut\">(point-identified).</span>"
    k_small = js["k_small"]
    opp_tie_note = (f' (tied with {len(js["opponent_ties"]) - 1} other model(s) for fewest deletions; '
                     f'package docs: report the range, not a single name)' if js.get("opponent_ties") else "")
    k_gloss = (
        "already tied with the runner-up before deleting anything." if js["kstar"] == 0 else
        (f"of {T} {_plural(unit)} flips the #1's head-to-head vs <span class=\"rf-flip\">{_html.escape(str(js['opponent']))}</span>"
         f"{opp_tie_note}."
         + (f'<br><b>{js["kstar_flip_set"]} of {T}</b> {_plural(unit)} each flip it on their own.' if js["kstar_flip_set"] > 1 else ""))
    ) if k_small else f'{_plural(unit)} must be deleted to flip the winner ({round(100 * js["kstar"] / T)}% of {T}).'
    badge_label, badge_cfg = render_badge(js)
    config_bits = f'ROBUSTNESS &middot; <b>{_html.escape(js["dataset"])}</b> &middot; {_html.escape(js["metric"])} ({ori}) &middot; {K} models &times; {T} {_plural(unit)} &middot; delete-unit: {unit}'
    caveat_bits = []
    if not js["winner_in_mcs"]:
        caveat_bits.append(
            'The nominal #1 (by mean score) is <b>NOT</b> in the computed tied set below &mdash; the '
            'package\'s winner-selection and its MCS elimination disagree on this panel (an adversarial '
            'near-exact tie). Treat this result as undetermined, not as a clean &ldquo;winner&rdquo; or '
            '&ldquo;tie&rdquo; either way.'
        )
    elif js["small_sample"]:
        if not js["identified"]:
            caveat_bits.append(
                f'Small sample (T/K &approx; {T / K:.1f}, package threshold T/K&lt;10): per the package\'s own '
                f'docs, a tied set this size can reflect <b>low power</b> as much as a genuine tie &mdash; read '
                f'it as &ldquo;cannot be distinguished at this sample size,&rdquo; not as a well-powered '
                f'&ldquo;these models are equivalent.&rdquo;'
            )
        else:
            caveat_bits.append(
                f'Small sample (T/K &approx; {T / K:.1f}, package threshold T/K&lt;10): per the package\'s own '
                f'docs, the elimination step itself over-rejects at small T on panels where models truly are '
                f'tied (&approx;2.6x oversized at K=6/T=30/&alpha;=0.10) &mdash; since correcting that can only '
                f'<b>enlarge</b> the surviving set, a singleton here is weaker evidence of point '
                f'identification than its own p-value suggests.'
            )
    if js.get("package_warnings"):
        caveat_bits.append(_html.escape(js["package_warnings"][0]))
    caveat_html = f'<div class="rf-caveat">{" ".join(caveat_bits)}</div>' if caveat_bits else ""
    source_html = f'<div class="rf-cfgtag" style="margin-left:0">{_html.escape(source_note)}</div>' if source_note else ""

    body = f"""<div class="rf-card">
  <div class="rf-config">{config_bits}</div>

  <div class="rf-verdict {vclass}">{icon} {verdict} <span class="chip">MCS={js['mcs_size']}/{K} &middot; k*={js['kstar']}/{T}</span></div>
  <div class="rf-meter"><span>TOO CLOSE</span><span class="rf-track"><span class="rf-mark" style="left:{pos}%"></span></span><span>CLEAR WINNER</span></div>
  {caveat_html}

  <div class="rf-tiles">
    <div class="rf-tile">
      <div class="lbl">Model Confidence Set</div><div class="sub">the inference gate</div>
      <div class="rf-mcsval">{js['mcs_size']} of {K} tied</div>
      <div class="rf-dots">{dots}</div>
      <div class="rf-gloss">{mcs_gloss}</div>
    </div>
    <div class="rf-tile">
      <div class="lbl">Breakdown point k*</div><div class="sub">robustness of the crown</div>
      <div class="rf-kbig {vclass if vclass != 'narrow' else 'fragile'}">{js['kstar']}</div>
      <div class="rf-kof">{k_gloss}</div>
    </div>
  </div>

  {_tie_band_svg(js)}

  <div class="rf-nominal"><b>Nominal #1: {_html.escape(str(js['nominal_winner']))}</b> &mdash; ahead by <b>{_fmt_num(js['gap_pct'], suffix='%')}</b> ({_fmt_num(js['gap_bootstrap_se_mult'])} bootstrap SE). <span class="mut">Descriptive, conditional on the realized winner &mdash; not a significance test.</span></div>

  <div class="rf-artifacts">
    <div><span class="rf-badge {vclass}"><span class="k">robustness</span><span class="v">{_html.escape(badge_label.split('robustness: ')[1])}</span></span><span class="rf-cfgtag">{_html.escape(badge_cfg)}</span></div>
    <div class="rf-line">&quot;{_html.escape(render_line(js)).replace('selectionfragility.org', '<span class="rf-u">selectionfragility.org</span>')}&quot;</div>
    <div class="rf-details">&#9656; details: {len(js['pivotal_labels'])} pivotal {unit}(s) &middot; MCS p &middot; means &middot; reps/block/seed &middot; JSON twin</div>
    {source_html}
  </div>
</div>"""

    # The <style> block is ALWAYS included inline, with standalone=False or True -- never under a
    # bare `:root` or `*` selector (each class is uniquely named with an `.rf-` prefix, so even the
    # handful that aren't literally written as descendants of `.rf-card` in the CSS source can't
    # collide with anything else on a real page). That makes every card self-contained: it renders
    # correctly in Colab, where each cell's output is sandboxed into its own iframe (a single
    # shared <style> injected by an earlier cell never reaches a later one there), without leaking
    # global styles into a non-sandboxed viewer (classic Jupyter, VS Code), which was the reason a
    # shared stylesheet was tried in the first place. The web-font <link> is included in both
    # branches too -- the fragment path (Colab) needs the real fonts just as much as the full
    # document does, since _label_width's per-character pixel estimate assumes the monospace font
    # actually loaded, not a generic fallback.
    _fonts = ('<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&'
              'family=Space+Grotesk:wght@500;600;700&family=JetBrains+Mono:wght@400;500;700&'
              'display=swap" rel="stylesheet"/>')
    if not standalone:
        return f"{_fonts}\n<style>{_CSS}</style>\n{body}"
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>Robustness report card — {_html.escape(js['dataset'])}</title>
{_fonts}
<style>body{{background:#f7f8fa;margin:0;padding:28px}}{_CSS}</style></head>
<body>{body}</body></html>
"""


if __name__ == "__main__":
    import sys

    import pandas as pd

    if len(sys.argv) < 2:
        print("Usage: python robustness_card.py <csv-file> [--higher-is-better]\n"
              "       CSV's first column = period labels, remaining columns = one model each.")
        raise SystemExit(1)
    df = pd.read_csv(sys.argv[1])
    labels = df.iloc[:, 0].astype(str).tolist()
    L = {c: df[c].to_numpy(float) for c in df.columns[1:]}
    text, js = card(L, labels, dataset=sys.argv[1], metric="score",
                     lower_is_better="--higher-is-better" not in sys.argv[2:])
    print(text)
    print("\n--- JSON twin ---")
    print(json.dumps(js, indent=None, default=str))
