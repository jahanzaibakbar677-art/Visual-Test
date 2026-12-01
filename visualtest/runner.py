"""
Ties capture + compare together into one "run": capture current
screenshots for a page/viewport matrix, compare each against its
baseline, and persist the full set of results as JSON so a report can be
(re)generated later without recomputing anything.
"""

from __future__ import annotations

import datetime as _dt
import json
from dataclasses import dataclass, field

from visualtest import baseline as baseline_mod
from visualtest import config
from visualtest.capture import capture_matrix
from visualtest.compare import ComparisonResult, compare_pages


@dataclass
class RunSummary:
    run_id: str
    started_at: str
    finished_at: str
    variant: str
    pages: list[str]
    viewports: list[str]
    threshold_percent: float
    ignore_regions: list[str]
    results: list[ComparisonResult] = field(default_factory=list)

    @property
    def total(self) -> int:
        return len(self.results)

    @property
    def passed_count(self) -> int:
        return sum(1 for r in self.results if r.passed)

    @property
    def failed_count(self) -> int:
        return self.total - self.passed_count

    def to_dict(self) -> dict:
        return {
            "run_id": self.run_id,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "variant": self.variant,
            "pages": self.pages,
            "viewports": self.viewports,
            "threshold_percent": self.threshold_percent,
            "ignore_regions": self.ignore_regions,
            "summary": {
                "total": self.total,
                "passed": self.passed_count,
                "failed": self.failed_count,
            },
            "results": [r.to_dict() for r in self.results],
        }


def new_run_id() -> str:
    return _dt.datetime.now().strftime("run_%Y%m%d_%H%M%S")


def run_comparison(
    *,
    run_id: str | None = None,
    pages: list[str] | None = None,
    viewports: list[str] | None = None,
    variant: str = "baseline",
    base_url: str = config.BASE_URL,
    threshold_percent: float = config.DEFAULT_THRESHOLD_PERCENT,
    ignore_regions: list[str] | None = None,
) -> RunSummary:
    pages = pages or config.DEFAULT_PAGE_IDS
    viewports = viewports or config.DEFAULT_VIEWPORT_IDS
    ignore_regions = ignore_regions if ignore_regions is not None else ["dynamic_footer"]
    config.ensure_directories()

    run_id = run_id or new_run_id()
    started_at = _dt.datetime.now().isoformat(timespec="seconds")

    current_dir = config.SCREENSHOTS_DIR / run_id
    capture_matrix(
        out_dir=current_dir,
        pages=pages,
        viewports=viewports,
        variant=variant,
        base_url=base_url,
    )

    run_reports_dir = config.REPORTS_DIR / "runs" / run_id
    results: list[ComparisonResult] = []

    for viewport_id in viewports:
        for page_id in pages:
            baseline_image, baseline_meta = baseline_mod.baseline_paths(page_id, viewport_id)
            current_image = current_dir / viewport_id / f"{page_id}.png"
            current_meta = current_dir / viewport_id / f"{page_id}.json"

            diff_path = run_reports_dir / "diffs" / viewport_id / f"{page_id}_diff.png"
            side_by_side_path = run_reports_dir / "diffs" / viewport_id / f"{page_id}_side_by_side.png"

            result = compare_pages(
                page_id=page_id,
                viewport_id=viewport_id,
                baseline_image_path=baseline_image,
                current_image_path=current_image,
                baseline_metadata_path=baseline_meta,
                current_metadata_path=current_meta,
                diff_output_path=diff_path,
                side_by_side_output_path=side_by_side_path,
                ignore_region_names=ignore_regions,
                threshold_percent=threshold_percent,
            )
            results.append(result)

    finished_at = _dt.datetime.now().isoformat(timespec="seconds")

    summary = RunSummary(
        run_id=run_id,
        started_at=started_at,
        finished_at=finished_at,
        variant=variant,
        pages=pages,
        viewports=viewports,
        threshold_percent=threshold_percent,
        ignore_regions=ignore_regions,
        results=results,
    )

    run_reports_dir.mkdir(parents=True, exist_ok=True)
    results_path = run_reports_dir / "results.json"
    results_path.write_text(json.dumps(summary.to_dict(), indent=2))

    return summary


def load_run_results(run_id: str) -> dict:
    results_path = config.REPORTS_DIR / "runs" / run_id / "results.json"
    if not results_path.exists():
        raise FileNotFoundError(f"No stored results for run '{run_id}' at {results_path}")
    return json.loads(results_path.read_text())


def list_runs() -> list[str]:
    runs_dir = config.REPORTS_DIR / "runs"
    if not runs_dir.exists():
        return []
    return sorted((p.name for p in runs_dir.iterdir() if p.is_dir()), reverse=True)
