"""
Command-line interface for VisualTest.

    python -m visualtest.cli capture            # raw screenshots, no comparison
    python -m visualtest.cli compare             # capture + compare + report
    python -m visualtest.cli baseline update --confirm
    python -m visualtest.cli baseline list
    python -m visualtest.cli report --run-id run_20260101_120000

Run any command with --help for its full option list.
"""

from __future__ import annotations

import sys
from pathlib import Path

import click

from visualtest import baseline as baseline_mod
from visualtest import config
from visualtest import report as report_mod
from visualtest import runner as runner_mod
from visualtest.capture import capture_matrix

PAGE_CHOICES = list(config.PAGES.keys())
VIEWPORT_CHOICES = list(config.VIEWPORTS.keys())


def _split_csv(ctx, param, value):
    if not value:
        return None
    return [v.strip() for v in value.split(",") if v.strip()]


_pages_option = click.option(
    "--pages",
    callback=_split_csv,
    help=f"Comma-separated page ids to target. Default: all ({', '.join(PAGE_CHOICES)}).",
)
_viewports_option = click.option(
    "--viewports",
    callback=_split_csv,
    help=f"Comma-separated viewport ids to target. Default: all ({', '.join(VIEWPORT_CHOICES)}).",
)


@click.group()
@click.version_option(package_name="visualtest")
def cli():
    """VisualTest — visual regression testing CLI."""
    config.ensure_directories()


@cli.command()
@_pages_option
@_viewports_option
@click.option("--variant", default="baseline", help="Demo-app variant query param to request.")
@click.option("--base-url", default=config.BASE_URL, show_default=True)
@click.option(
    "--out",
    "out_dir",
    type=click.Path(path_type=Path),
    default=None,
    help="Output directory. Default: screenshots/<timestamped run id>/.",
)
def capture(pages, viewports, variant, base_url, out_dir):
    """Capture screenshots only — no baseline comparison, no report.

    Useful for inspecting what a given page/variant/viewport combination
    actually renders as before deciding whether it should become a
    baseline.
    """
    out_dir = out_dir or (config.SCREENSHOTS_DIR / runner_mod.new_run_id())
    results = capture_matrix(
        out_dir=out_dir,
        pages=pages,
        viewports=viewports,
        variant=variant,
        base_url=base_url,
    )
    click.echo(f"Captured {len(results)} screenshot(s) to {out_dir}")


@cli.group()
def baseline():
    """Manage approved baseline screenshots."""


@baseline.command("update")
@_pages_option
@_viewports_option
@click.option("--variant", default="baseline", show_default=True)
@click.option("--base-url", default=config.BASE_URL, show_default=True)
@click.option(
    "--confirm",
    is_flag=True,
    default=False,
    help="Required. Confirms you intend to overwrite approved baselines.",
)
def baseline_update(pages, viewports, variant, base_url, confirm):
    """Capture fresh screenshots and promote them to approved baselines.

    Any baseline being replaced is archived first under
    baselines/_archive/<timestamp>/ — nothing is ever silently lost.
    """
    if not confirm:
        click.echo(
            "Refusing to update baselines without --confirm. "
            "This is deliberate: baseline updates must be an explicit action.",
            err=True,
        )
        sys.exit(2)

    result = baseline_mod.update_baselines(
        pages=pages,
        viewports=viewports,
        variant=variant,
        base_url=base_url,
        confirm=True,
    )
    click.echo(f"Updated {result['updated_count']} baseline(s) (variant='{result['variant']}').")
    if result["archived_to"]:
        click.echo(f"Previous baselines archived to {result['archived_to']}")
    else:
        click.echo("No previous baselines existed for this set — this was an initial capture.")


@baseline.command("list")
def baseline_list():
    """List every approved baseline currently on disk."""
    entries = baseline_mod.list_baselines()
    if not entries:
        click.echo("No baselines captured yet. Run `visualtest baseline update --confirm` first.")
        return

    click.echo(f"{'PAGE':<18}{'VIEWPORT':<12}{'SIZE':<10}LAST UPDATED")
    for e in entries:
        size_kb = f"{e.size_bytes / 1024:.1f} KB"
        click.echo(f"{e.page_id:<18}{e.viewport_id:<12}{size_kb:<10}{e.modified}")
    click.echo(f"\n{len(entries)} baseline(s) total.")


@cli.command()
@_pages_option
@_viewports_option
@click.option("--variant", default="baseline", show_default=True, help="Variant to capture as 'current'.")
@click.option("--base-url", default=config.BASE_URL, show_default=True)
@click.option("--threshold", default=config.DEFAULT_THRESHOLD_PERCENT, show_default=True, type=float)
@click.option(
    "--ignore-dynamic/--no-ignore-dynamic",
    default=True,
    help="Whether to exclude the known dynamic_footer region from comparison.",
)
@click.option("--run-id", default=None, help="Override the generated run id.")
def compare(pages, viewports, variant, base_url, threshold, ignore_dynamic, run_id):
    """Capture current screenshots and compare them against baselines.

    Writes reports/runs/<run-id>/results.json plus an HTML+JSON report,
    and exits non-zero if any comparison failed (CI-friendly).
    """
    ignore_regions = ["dynamic_footer"] if ignore_dynamic else []
    summary = runner_mod.run_comparison(
        run_id=run_id,
        pages=pages,
        viewports=viewports,
        variant=variant,
        base_url=base_url,
        threshold_percent=threshold,
        ignore_regions=ignore_regions,
    )
    _write_reports(summary.to_dict())

    click.echo(
        f"Run {summary.run_id}: {summary.passed_count}/{summary.total} passed, "
        f"{summary.failed_count} failed."
    )
    for result in summary.results:
        if not result.passed:
            tag = "NO BASELINE" if result.error else "FAIL"
            click.echo(f"  [{tag}] {result.page_id} ({result.viewport_id}) — diff {result.diff_percent:.3f}%")

    if summary.failed_count:
        sys.exit(1)


@cli.command()
@click.option(
    "--run-id",
    required=True,
    help="A run id as produced by `compare` (see folder names under reports/runs/).",
)
def report(run_id):
    """(Re)generate the HTML/JSON report for an already-executed run."""
    try:
        summary = runner_mod.load_run_results(run_id)
    except FileNotFoundError as exc:
        click.echo(str(exc), err=True)
        sys.exit(1)
    paths = _write_reports(summary)
    click.echo(f"Report written to {paths['html']}")


def _write_reports(summary: dict) -> dict:
    run_dir = config.REPORTS_DIR / "runs" / summary["run_id"]
    html_path = report_mod.generate_html_report(summary, run_dir / "report.html")
    json_path = report_mod.generate_json_report(summary, run_dir / "report.json")
    return {"html": html_path, "json": json_path}


if __name__ == "__main__":
    cli()
