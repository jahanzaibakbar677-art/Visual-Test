# VisualTest — Visual Regression Testing Framework

A portfolio-ready visual regression testing framework: it captures
screenshots of a running web app with **Playwright**, compares them
pixel-by-pixel against approved baseline images with **Pillow/NumPy**,
and produces **HTML and JSON reports**. A small five-page demo
storefront (built with Flask) is included as the system under test,
with controlled, on-demand visual variations used to prove the
framework actually detects the kinds of changes it claims to.

## 1. Architecture

```
49_VisualTest/
├── app/                        # Demo "Havengoods" storefront (system under test)
│   ├── app.py                  # Flask routes + the `?variant=` mechanism
│   ├── templates/               # home, products, product_detail, login, dashboard
│   └── static/css/style.css    # Includes the color/layout-shift/missing-element variants
├── visualtest/                 # The framework itself
│   ├── config.py                # Pages, viewports, ignore regions, threshold — edit this
│   │                             # to point the framework at a different app
│   ├── capture.py               # Playwright screenshot capture (full-page + element-level)
│   ├── baseline.py              # Baseline promotion/archiving/listing
│   ├── compare.py               # Pillow/NumPy pixel diff, ignore regions, diff/side-by-side images
│   ├── runner.py                # Ties capture+compare into one "run", persists results.json
│   ├── report.py                # Renders HTML + JSON reports from a run's results
│   └── cli.py                   # `capture`, `baseline update/list`, `compare`, `report`
├── tests/                      # Pytest suite (see §5)
├── baselines/                  # Approved baseline screenshots (committed)
│   └── <viewport>/<page>.png + .json
├── screenshots/                # Scratch space for ad-hoc `capture` output (gitignored)
├── reports/
│   ├── sample/                  # Two real, committed example reports (see §9)
│   └── runs/<run-id>/           # Output of `compare` (gitignored — reproducible)
├── .github/workflows/visual-tests.yml
└── pytest.ini, ruff.toml, requirements.txt
```

**How it fits together:** `capture.py` opens the demo app in a headless
Chromium browser at a given viewport, takes a full-page screenshot, and
also records the bounding box of any "named elements" configured for that
page (see `config.PAGE_ELEMENTS`) into a JSON sidecar next to the PNG.
`baseline.py` is the *only* module allowed to write into `baselines/`,
and only when explicitly told to. `compare.py` loads a baseline/current
pair, pads them onto a common canvas if their sizes differ, masks out any
configured ignore regions (looked up from the JSON sidecars), and computes
a diff percentage plus a highlighted diff image and a baseline/current/diff
side-by-side image. `runner.py` runs that across a whole page × viewport
matrix and writes one `results.json` per run; `report.py` turns that into
HTML/JSON. `cli.py` wires all of it into five commands.

## 2. Installation

```bash
cd 49_VisualTest
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m playwright install chromium
```

## 3. Starting the demo website

The pytest suite starts it automatically (see §5), but to click through it
yourself:

```bash
python app/app.py
# then open http://127.0.0.1:5055
```

Every page accepts a `?variant=` query parameter: `baseline` (default),
`text_change`, `color_change`, `missing_element`, `layout_shift`. Try
`http://127.0.0.1:5055/?variant=color_change` to see the hero section
switch from blue to orange.

## 4. Capturing baselines

Baselines are only ever written through one explicit, confirmed command —
this is deliberate, not an oversight:

```bash
python -m visualtest.cli baseline update --confirm
# or target specific pages/viewports:
python -m visualtest.cli baseline update --pages home,login --viewports desktop --confirm
```

Running it again **without** `--confirm` refuses and exits non-zero.
Running it **with** `--confirm` archives whatever baselines already
existed for that page/viewport set into `baselines/_archive/<timestamp>/`
(a full copy, never a move) before writing the new ones — so a baseline
update can always be inspected or rolled back by hand afterwards.

List what's currently approved:

```bash
python -m visualtest.cli baseline list
```

## 5. Running comparisons

```bash
python -m visualtest.cli compare
# narrower, and against a specific variant:
python -m visualtest.cli compare --pages home --viewports desktop --variant color_change
```

This captures fresh "current" screenshots, compares each against its
baseline, writes `reports/runs/<run-id>/{results.json,report.html,report.json}`,
prints a pass/fail summary, and **exits non-zero if anything failed** —
so it plugs directly into CI as a quality gate.

## 6. Understanding diff scores

Each comparison reports a **diff percentage**: the share of pixels (after
excluding any ignored regions) that differ by more than a small
per-channel sensitivity (`PIXEL_DIFF_SENSITIVITY = 18`, out of 255) between
the baseline and the current screenshot. A comparison **passes** when that
percentage is at or below `DEFAULT_THRESHOLD_PERCENT = 0.10` — chosen
low-but-nonzero because real rendered screenshots carry a small amount of
anti-aliasing/font-hinting noise even when nothing meaningful changed.
Both the sensitivity and the threshold are adjustable in
`visualtest/config.py`, or per-run via `compare --threshold`.

If the baseline and current screenshots are different sizes (e.g. a
genuine layout shift changed the page height), both are padded onto a
white canvas sized to the larger of the two before diffing — the padding
itself never counts as a difference, but real content in the extra space
does.

## 7. Ignoring dynamic regions

Every page in the demo app renders a footer with the server's current
time and a randomized "visitors online" count — content that is, by
design, different on every single request, baseline capture included.
`capture.py` records that footer's on-page bounding box (via the
`#dynamic-footer` selector, registered under the name `dynamic_footer` in
`config.PAGE_ELEMENTS`) into the JSON sidecar next to each screenshot.
`compare --ignore-dynamic` (the default) masks that region out of the
diff entirely before computing the percentage, so the inherently-changing
footer never causes a false failure. Run with `--no-ignore-dynamic` to see
the difference. Adding another ignore region for a real app is one line in
`config.PAGE_ELEMENTS` — any CSS selector works, resolved fresh on every
capture.

## 8. Updating baselines safely

1. Review what actually changed — open the HTML report for a failing run
   (`reports/runs/<run-id>/report.html`) and look at the side-by-side image.
2. If the new rendering is correct and intentional, approve it:
   `python -m visualtest.cli baseline update --pages <page> --viewports <viewport> --confirm`.
3. The previous baseline is archived automatically — nothing is lost even
   if the update turns out to be wrong.

Baselines are never updated automatically by `compare`, by a failing test,
or by CI (see §10).

## 9. Viewing reports

`reports/sample/` contains two real, already-executed runs committed to
the repo so the report format is visible without running anything first:

- `unchanged_run_passing/` — all 5 pages × 3 viewports compared against
  themselves; 15/15 pass.
- `color_change_run_failing/` — the home page under `?variant=color_change`
  against its baseline; fails with a 27% diff, visible in the side-by-side
  image.

Open either `report.html` directly in a browser.

## 10. CI workflow

`.github/workflows/visual-tests.yml` runs on every push/PR to `main`:

1. Checks out the repo, sets up Python, installs dependencies.
2. Installs Playwright's Chromium browser (`--with-deps`).
3. Lints with **Ruff**.
4. Runs the full Pytest suite (`--junitxml=reports/junit.xml`).
5. Uploads `screenshots/` and `reports/` as workflow artifacts, even on
   failure.

CI only ever **compares** against whatever baselines are already
committed to the repository — it never runs `baseline update`, so an
approved baseline can only change through a deliberate, reviewed commit.

## 11. Testing and verification

All of the following were actually executed, not just written — see the
commands and output in this project's build log:

- `pytest` — **28/28 tests passed**, covering: screenshot capture (image +
  metadata sidecar correctness, multiple pages/viewports), baseline
  management (confirm requirement, archiving on update, listing), the
  comparison engine in isolation with synthetic images (identical images
  pass, a clear change fails, a missing baseline is reported as an error
  not a crash, ignore regions genuinely exclude pixels, differently-sized
  images are handled), the CLI (every command, including the refused
  unconfirmed baseline update and a failing comparison's exit code), and
  the full set of required real-world scenarios against the live demo
  app — unchanged-passes, text-change-detected, color-change-detected,
  missing-element-detected, layout-shift-detected,
  ignored-region-prevents-false-failure, and all three viewport sizes.
- `ruff check .` — **all checks passed**, zero errors, zero ignores
  beyond the one documented CSS-in-Python-string exception in `ruff.toml`.
- End-to-end CLI workflow, run manually against the live demo app:
  capture baseline (15 screenshots) → run comparison with no changes
  (15/15 passed) → run comparison against each variant in turn
  (`text_change` 0.73% diff, `color_change` 27.1% diff, `missing_element`
  0.81% diff, `layout_shift` 8.02% diff — all correctly failed) → HTML/JSON
  reports generated and inspected, including the rendered side-by-side
  diff images.

## 12. Known limitations

- **Single browser engine**: only Chromium was exercised (the only
  browser binary installed in the environment this was built in).
  Playwright supports Firefox and WebKit identically; nothing in
  `capture.py` is Chromium-specific, but those engines were not verified
  here.
- **Perceptual vs. pixel diffing**: comparison is strict per-pixel (with a
  small per-channel sensitivity), not a perceptual/SSIM-style metric. A
  1px anti-aliasing shift from a font or OS rendering difference between
  machines could, in principle, push a borderline page over the default
  0.10% threshold — in practice this wasn't observed in the 28 real test
  runs, but it's why the threshold is configurable rather than hardcoded.
- **Demo app is intentionally minimal**: static in-memory data, no real
  authentication or persistence — it exists to exercise the visual
  testing framework, not to be a real storefront.
- **`--variant` is a query parameter, not a deployment**: this keeps the
  demo app to one running process for the whole framework, but a real
  adopting project comparing across actual deployed versions would drive
  `config.BASE_URL` instead (already fully supported — `capture`/`compare`
  both accept `--base-url`).
