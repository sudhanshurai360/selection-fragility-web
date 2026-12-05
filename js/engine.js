// Pyodide engine adapter for selection-fragility.
// Lazy-boots on first intent; the hero runs on baked JSON without it.
// Exact-pinned Pyodide for reproducibility/citeability.

const PYODIDE_VERSION = "v314.0.8";
// Base is CDN by default; the deploy build injects window.SF_PYODIDE_BASE="./pyodide/"
// to serve a pinned, self-hosted copy (reproducibility / citeability / no 3rd-party dep).
const PYODIDE_BASE = (typeof window !== "undefined" && window.SF_PYODIDE_BASE)
  || `https://cdn.jsdelivr.net/pyodide/${PYODIDE_VERSION}/full/`;
const PYODIDE_URL = PYODIDE_BASE + "pyodide.mjs";

// Package source. Two modes:
//   "pypi"    — micropip installs the published wheel straight from PyPI (default; no
//               wheel committed to the repo). Works because selection-fragility >= 2.0.1
//               vendors its `arch` dependency, so `deps=False` installs with no arch build.
//   "bundled" — load a committed, vendored wheel from the repo. No wheel ships now, so to
//               use this you must re-add one next to index.html and point WHEEL_URL at it.
// Overridable at runtime via window.SF_PKG_SOURCE for testing.
const PKG_SOURCE = (typeof window !== "undefined" && window.SF_PKG_SOURCE) || "pypi";
const PKG_PYPI_SPEC = "selection-fragility==2.0.2";
const WHEEL_URL = new URL("../selection_fragility-2.0.2-py3-none-any.whl", import.meta.url).href;
const WHEEL_FS = "/tmp/selection_fragility-2.0.2-py3-none-any.whl";
const BOOT_TIMEOUT_MS = 12000;

const PY_GLUE = String.raw`
import json, warnings, numpy as np, pandas as pd
from io import StringIO
warnings.simplefilter("ignore")
import selection_fragility as sf

_NAME_HINTS = ("week","period","label","year","date","round","t","month","day",
               "quarter","time","idx","index","id","name","group","task",
               "horizon","location","region","season","fold")

def _parse(csv_text):
    text = (csv_text or "").strip()
    if not text:
        raise ValueError("No data. Paste a CSV with a header row.")
    df = pd.read_csv(StringIO(text))
    df = df.dropna(axis=1, how="all")
    cols = list(df.columns)
    if len(cols) == 0:
        raise ValueError("Could not read any columns.")
    first = df[cols[0]]
    first_num = pd.to_numeric(first, errors="coerce")
    non_numeric = bool(first_num.isna().any())
    name_hint = str(cols[0]).strip().lower() in _NAME_HINTS
    label_like = (non_numeric or name_hint) and len(cols) > 1
    if label_like:
        labels = [str(x) for x in first.tolist()]; modelcols = cols[1:]
    else:
        labels = [str(i + 1) for i in range(len(df))]; modelcols = cols
    if len(modelcols) < 2:
        raise ValueError("Need at least two model columns to compare.")
    if len(labels) < 2:
        raise ValueError("Need at least two periods (rows) to assess fragility.")
    Ld = {}
    for c in modelcols:
        col = pd.to_numeric(df[c], errors="coerce")
        if bool(col.isna().any()):
            bad = int(col.isna().idxmax())
            raise ValueError(f"Column '{c}': expected a number in row {bad + 1}.")
        Ld[str(c)] = col.to_numpy(dtype=float)
    return Ld, labels

def analyze(csv_text):
    Ld, labels = _parse(csv_text)
    models = list(Ld); arr = {m: np.asarray(Ld[m], float) for m in models}; T = len(labels)
    panel = sf.LossPanel.from_losses(Ld, labels=labels)
    rep = sf.report(panel); rep = rep if isinstance(rep, str) else str(rep)
    d = sf.fragility(Ld, labels=labels)
    base = {m: float(arr[m].mean()) for m in models}
    w0 = min(base, key=base.get)
    rival = sorted(models, key=lambda m: base[m])[1] if len(models) > 1 else w0
    adv = arr[rival] - arr[w0]
    order = [int(i) for i in np.argsort(-adv)]
    kstar = d.get("k_star", None)
    maxn = int(min(T - 1, max((kstar or 0) + 3, 6)))
    keep = np.ones(T, bool); curve = []
    for n in range(0, maxn + 1):
        if n > 0: keep[order[n - 1]] = False
        means = {m: float(arr[m][keep].mean()) for m in models}
        w = min(means, key=means.get)
        curve.append({"n": n, "winner": w, "means": means,
                      "deleted": [labels[order[j]] for j in range(n)]})
    import re as _re
    mcs_size = None
    _m = _re.search(r"MCS size\s+(\d+)\s+of\s+(\d+)", rep)
    if _m: mcs_size = int(_m.group(1))
    identified = None
    _v = _re.search(r"VERDICT:\s*(not identified|identified)", rep)
    if _v: identified = (_v.group(1) == "identified")
    return json.dumps({
        "report": rep, "models": models, "labels": labels,
        "kstar": int(kstar) if kstar is not None else None,
        "pooled_winner": w0, "rival": rival,
        "reversal": bool(d.get("reversal", False)),
        "concentration": float(d.get("concentration", float("nan"))),
        "mcs_size": mcs_size, "identified": identified,
        "curve": curve, "T": int(T),
    })
`;

let _pyPromise = null;
let _analyze = null;
const _listeners = new Set();
function emit(status, detail) { for (const cb of _listeners) cb(status, detail || {}); }

export function onStatus(cb) { _listeners.add(cb); return () => _listeners.delete(cb); }

function withTimeout(promise, ms, label) {
  return Promise.race([
    promise,
    new Promise((_, rej) => setTimeout(() => rej(new Error(label || "timeout")), ms)),
  ]);
}

export function boot() {
  if (_pyPromise) return _pyPromise;
  _pyPromise = withTimeout((async () => {
    emit("downloading");
    const { loadPyodide } = await import(PYODIDE_URL);
    // indexURL tells Pyodide where to fetch its stdlib + package wheels; keep it
    // pinned to the same base as the runtime (CDN or self-hosted ./pyodide/).
    const py = await loadPyodide({ indexURL: PYODIDE_BASE });
    emit("init", { step: "Starting Python" });
    await py.loadPackage(["numpy", "pandas", "scipy", "micropip"]);
    emit("init", { step: "Loading selection-fragility" });
    const mp = py.pyimport("micropip");
    // NOTE: deps must be passed as a Python KEYWORD arg. A plain JS object is passed
    // positionally by Pyodide (becoming `keep_going`), leaving deps=True — which makes
    // micropip try to install `arch` (no pure-Python wheel) and fail. callKwargs fixes that.
    if (PKG_SOURCE === "pypi") {
      // Install the published wheel from PyPI. deps=False: skip arch (it's vendored into
      // the wheel and used as a runtime fallback); numpy/pandas/scipy are already loaded.
      await mp.install.callKwargs(PKG_PYPI_SPEC, { deps: false });
    } else {
      // Load a committed, vendored wheel bundled with the site.
      const wheelBytes = new Uint8Array(await (await fetch(WHEEL_URL)).arrayBuffer());
      py.FS.writeFile(WHEEL_FS, wheelBytes);
      await mp.install.callKwargs(`emfs:${WHEEL_FS}`, { deps: false });
    }
    await py.runPythonAsync(PY_GLUE);
    _analyze = py.globals.get("analyze");
    emit("ready");
    return py;
  })(), BOOT_TIMEOUT_MS, "Live engine couldn't load in time").catch((e) => {
    emit("unavailable", { error: String(e && e.message || e) });
    _pyPromise = null; // allow a later retry
    throw e;
  });
  return _pyPromise;
}

export async function analyze(csv) {
  await boot();
  try {
    return JSON.parse(_analyze(csv));
  } catch (e) {
    const msg = String(e && e.message || e);
    const m = msg.match(/ValueError:\s*(.+?)(?:\n|$)/);
    throw new Error(m ? m[1] : "Could not read this as a leaderboard.");
  }
}

export const meta = { PYODIDE_VERSION };
