# selection-fragility — website & live demo

The adoption hero for [`selection-fragility`](https://github.com/sudhanshurai360/selection-fragility)
(Python) and [`selectionfragility`](https://github.com/sudhanshurai360/selectionfragility) (R):
a hand-built static hero + live in-browser demo, with generated API docs at `/docs/`.

**Is your leaderboard winner real?** Paste a model leaderboard, drag the slider to
delete its luckiest periods, and watch whether the #1 holds — or flips. The hero is
instant (pre-computed sweeps baked to JSON); pasting your own CSV runs the **real
Python package** in your browser via Pyodide. Nothing is uploaded.

## Layout

```
index.html            hero + live demo (hand-built, vanilla JS)
css/tokens.css        design tokens (light default + dark)
css/site.css          layout + components
js/engine.js          Pyodide adapter (boots lazily for user data)
js/demo.js            demo island: slider, flip animation, share/PNG export
data/examples.json    baked N-sweeps of the example datasets
docs/                 Quarto + quartodoc API reference (built in CI)
scripts/fetch-pyodide.sh   optional self-hosted, pinned Pyodide
.github/workflows/deploy.yml   GitHub Pages build + deploy
```

## Local preview

```bash
python3 -m http.server 8778   # then open http://localhost:8778/
```

The hero works fully offline from baked JSON. The "Analyze" path needs network
access the first time (to fetch Pyodide + the scientific stack).

## Package source

The "Analyze" path installs the real package in the browser via `js/engine.js`
(`PKG_SOURCE`):

- `"pypi"` (current) — `micropip` installs `selection-fragility==2.0.2` straight from
  PyPI with `deps=False`. No wheel lives in this repo. Works because 2.0.1+ vendors its
  `arch` dependency, so in Pyodide (where `arch` can't be built) the package falls back
  to the vendored copy. `deps=False` must be passed via `callKwargs` — a plain JS object
  is passed positionally by Pyodide, which would leave `deps=True` and try to build `arch`.
- `"bundled"` — load a committed wheel instead. None ships now; to use this, re-add a
  wheel next to `index.html` and point `WHEEL_URL` at it.

Bump `PKG_PYPI_SPEC` in `js/engine.js` when a newer release is published.

## Deploy

Pushing to `main` triggers `.github/workflows/deploy.yml`, which assembles the
static site, builds the API docs with quartodoc, and publishes to GitHub Pages.

**Self-hosting Pyodide** (recommended before launch, for reproducibility): set the
repo variable `SELF_HOST_PYODIDE=true`. The build then runs `scripts/fetch-pyodide.sh`
to vendor the pinned Pyodide release and points the engine at `./pyodide/`. The
version in that script must match `PYODIDE_VERSION` in `js/engine.js`.

## License

MIT · built by Sudhanshu Rai.
