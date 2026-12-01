"""
Central, editable configuration for VisualTest.

Nothing in this file talks to Playwright or Pillow directly — it is pure
data, so a project adopting this framework for a real app only needs to
edit this file (page paths, viewports, ignore regions, threshold) rather
than touch the capture/compare/report modules.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BASELINES_DIR = PROJECT_ROOT / "baselines"
SCREENSHOTS_DIR = PROJECT_ROOT / "screenshots"
REPORTS_DIR = PROJECT_ROOT / "reports"
BASELINE_ARCHIVE_DIR = BASELINES_DIR / "_archive"

# ---------------------------------------------------------------------------
# Pages under test
# ---------------------------------------------------------------------------
# Maps a short page id (used everywhere in filenames and reports) to the
# path on the demo app. Adapting this framework to another app means
# changing this dict and BASE_URL below.

PAGES: dict[str, str] = {
    "home": "/",
    "products": "/products",
    "product_detail": "/products/1",
    "login": "/login",
    "dashboard": "/dashboard",
}

DEFAULT_PAGE_IDS: list[str] = list(PAGES.keys())

BASE_URL = "http://127.0.0.1:5055"

# ---------------------------------------------------------------------------
# Viewports
# ---------------------------------------------------------------------------

VIEWPORTS: dict[str, dict[str, int]] = {
    "desktop": {"width": 1440, "height": 900},
    "tablet": {"width": 768, "height": 1024},
    "mobile": {"width": 375, "height": 812},
}

DEFAULT_VIEWPORT_IDS: list[str] = list(VIEWPORTS.keys())

# ---------------------------------------------------------------------------
# Named elements, per page, available as ignore regions
# ---------------------------------------------------------------------------
# Every page in this demo app shares the same dynamic footer (server time +
# a random visitor count), so it is registered for all of them under the
# name "dynamic_footer". A real app would likely have different dynamic
# regions per page (ads, timestamps, carousels) — just add more entries.

PAGE_ELEMENTS: dict[str, dict[str, str]] = {
    page_id: {"dynamic_footer": "#dynamic-footer"} for page_id in PAGES
}

# ---------------------------------------------------------------------------
# Comparison defaults
# ---------------------------------------------------------------------------

# Percentage of differing pixels (0-100) at or below which a comparison is
# considered a PASS. Chosen deliberately low but non-zero: screenshots of
# real rendered pages carry a small amount of anti-aliasing / sub-pixel
# noise even when nothing meaningful changed.
DEFAULT_THRESHOLD_PERCENT = 0.10

# Per-channel absolute difference (0-255) below which a pixel is not
# counted as "different" at all. Filters out the faint 1-2 level noise
# that comes from font hinting/anti-aliasing on an otherwise identical
# render.
PIXEL_DIFF_SENSITIVITY = 18


@dataclass
class ScenarioConfig:
    """A convenience bundle describing one capture/compare run."""

    pages: list[str] = field(default_factory=lambda: list(DEFAULT_PAGE_IDS))
    viewports: list[str] = field(default_factory=lambda: list(DEFAULT_VIEWPORT_IDS))
    variant: str = "baseline"
    threshold_percent: float = DEFAULT_THRESHOLD_PERCENT
    ignore_regions: list[str] = field(default_factory=lambda: ["dynamic_footer"])


def ensure_directories() -> None:
    for path in (BASELINES_DIR, SCREENSHOTS_DIR, REPORTS_DIR, BASELINE_ARCHIVE_DIR):
        path.mkdir(parents=True, exist_ok=True)
