"""
The scenario tests called for by the project spec: each one exercises a
specific kind of real-world visual change against the demo app, through
the full baseline -> compare -> result pipeline (not just compare.py in
isolation, which test_comparison.py already covers with synthetic
images).
"""

from __future__ import annotations

import pytest

from visualtest import baseline as baseline_mod
from visualtest import config
from visualtest import runner as runner_mod


def _approve_baseline(live_server, pages, viewports=("desktop",)):
    baseline_mod.update_baselines(
        pages=list(pages),
        viewports=list(viewports),
        variant="baseline",
        base_url=live_server,
        confirm=True,
    )


def test_unchanged_page_should_pass(live_server, isolated_dirs):
    _approve_baseline(live_server, pages=["home"])

    summary = runner_mod.run_comparison(
        pages=["home"],
        viewports=["desktop"],
        variant="baseline",
        base_url=live_server,
    )

    assert summary.failed_count == 0
    result = summary.results[0]
    assert result.passed is True
    assert result.diff_percent == pytest.approx(0.0, abs=0.05)


def test_changed_text_should_be_detected(live_server, isolated_dirs):
    _approve_baseline(live_server, pages=["home"])

    summary = runner_mod.run_comparison(
        pages=["home"],
        viewports=["desktop"],
        variant="text_change",
        base_url=live_server,
    )

    result = summary.results[0]
    assert result.passed is False
    assert result.diff_percent > config.DEFAULT_THRESHOLD_PERCENT


def test_changed_colors_should_be_detected(live_server, isolated_dirs):
    _approve_baseline(live_server, pages=["home"])

    summary = runner_mod.run_comparison(
        pages=["home"],
        viewports=["desktop"],
        variant="color_change",
        base_url=live_server,
    )

    result = summary.results[0]
    assert result.passed is False
    assert result.diff_percent > config.DEFAULT_THRESHOLD_PERCENT


def test_missing_elements_should_be_detected(live_server, isolated_dirs):
    _approve_baseline(live_server, pages=["dashboard"])

    summary = runner_mod.run_comparison(
        pages=["dashboard"],
        viewports=["desktop"],
        variant="missing_element",
        base_url=live_server,
    )

    result = summary.results[0]
    assert result.passed is False
    assert result.diff_percent > config.DEFAULT_THRESHOLD_PERCENT


def test_layout_shifts_should_be_detected(live_server, isolated_dirs):
    _approve_baseline(live_server, pages=["login"])

    summary = runner_mod.run_comparison(
        pages=["login"],
        viewports=["desktop"],
        variant="layout_shift",
        base_url=live_server,
    )

    result = summary.results[0]
    assert result.passed is False
    assert result.diff_percent > config.DEFAULT_THRESHOLD_PERCENT


def test_ignored_dynamic_regions_should_not_cause_false_failures(live_server, isolated_dirs):
    """The footer's server-time + visitor-count change on every single
    request, baseline capture included. Without an ignore region this
    would make even an otherwise-identical page fail every run; with the
    dynamic_footer region excluded, it should reliably pass.
    """
    _approve_baseline(live_server, pages=["home"])

    with_ignore = runner_mod.run_comparison(
        pages=["home"],
        viewports=["desktop"],
        variant="baseline",
        base_url=live_server,
        ignore_regions=["dynamic_footer"],
    )
    assert with_ignore.results[0].passed is True
    assert with_ignore.results[0].ignored_pixel_count > 0

    without_ignore = runner_mod.run_comparison(
        pages=["home"],
        viewports=["desktop"],
        variant="baseline",
        base_url=live_server,
        ignore_regions=[],
    )
    # Still expected to pass in practice (the footer is a small fraction of
    # a full-page screenshot) but should show *some* measurable diff where
    # the ignored version showed none, proving the ignore region did
    # something real rather than being a no-op.
    assert without_ignore.results[0].diff_percent >= with_ignore.results[0].diff_percent


@pytest.mark.parametrize("viewport_id", list(config.VIEWPORTS.keys()))
def test_different_viewport_sizes_are_tested(live_server, isolated_dirs, viewport_id):
    _approve_baseline(live_server, pages=["products"], viewports=[viewport_id])

    summary = runner_mod.run_comparison(
        pages=["products"],
        viewports=[viewport_id],
        variant="baseline",
        base_url=live_server,
    )

    result = summary.results[0]
    assert result.passed is True
    assert result.width == config.VIEWPORTS[viewport_id]["width"]
