"""
Screenshot capture via Playwright.

This module knows how to start a single Chromium browser, open the demo
app at a given viewport size, and save full-page and element-level
screenshots to disk — plus a small JSON sidecar per page recording the
bounding boxes of any "named elements" from config.PAGE_ELEMENTS (used
later by compare.py to build ignore-region masks).

It deliberately does not know anything about baselines or comparisons;
it only produces a directory of PNGs + JSON given a page/viewport/variant
matrix. baseline.py and compare.py build on top of it.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from playwright.sync_api import sync_playwright

from visualtest import config


@dataclass
class CapturedScreenshot:
    page_id: str
    viewport_id: str
    variant: str
    image_path: Path
    metadata_path: Path

    def to_dict(self) -> dict:
        return {
            "page_id": self.page_id,
            "viewport_id": self.viewport_id,
            "variant": self.variant,
            "image_path": str(self.image_path),
            "metadata_path": str(self.metadata_path),
        }


def _page_url(page_id: str, variant: str, base_url: str) -> str:
    path = config.PAGES[page_id]
    separator = "&" if "?" in path else "?"
    return f"{base_url}{path}{separator}variant={variant}"


def capture_matrix(
    *,
    out_dir: Path,
    pages: list[str] | None = None,
    viewports: list[str] | None = None,
    variant: str = "baseline",
    base_url: str = config.BASE_URL,
    element_screenshots: bool = True,
) -> list[CapturedScreenshot]:
    """Capture every (page, viewport) combination into ``out_dir``.

    Layout on disk: ``out_dir/<viewport>/<page>.png`` plus a matching
    ``<page>.json`` metadata sidecar. Element-level crops (when a page has
    named elements configured) are saved alongside as
    ``<page>__<element_name>.png``.
    """
    pages = pages or config.DEFAULT_PAGE_IDS
    viewports = viewports or config.DEFAULT_VIEWPORT_IDS
    out_dir.mkdir(parents=True, exist_ok=True)

    results: list[CapturedScreenshot] = []

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            for viewport_id in viewports:
                viewport = config.VIEWPORTS[viewport_id]
                viewport_dir = out_dir / viewport_id
                viewport_dir.mkdir(parents=True, exist_ok=True)

                context = browser.new_context(viewport=viewport)
                page = context.new_page()
                try:
                    for page_id in pages:
                        results.append(
                            _capture_one(
                                page=page,
                                page_id=page_id,
                                viewport_id=viewport_id,
                                variant=variant,
                                base_url=base_url,
                                viewport_dir=viewport_dir,
                                element_screenshots=element_screenshots,
                            )
                        )
                finally:
                    context.close()
        finally:
            browser.close()

    return results


def _capture_one(
    *,
    page,
    page_id: str,
    viewport_id: str,
    variant: str,
    base_url: str,
    viewport_dir: Path,
    element_screenshots: bool,
) -> CapturedScreenshot:
    url = _page_url(page_id, variant, base_url)
    page.goto(url, wait_until="networkidle")

    image_path = viewport_dir / f"{page_id}.png"
    page.screenshot(path=str(image_path), full_page=True)

    elements_meta: dict[str, dict] = {}
    named_elements = config.PAGE_ELEMENTS.get(page_id, {})
    for element_name, selector in named_elements.items():
        locator = page.locator(selector).first
        if locator.count() == 0:
            continue
        box = locator.bounding_box()
        if box is None:
            continue
        elements_meta[element_name] = {
            "selector": selector,
            "x": box["x"],
            "y": box["y"],
            "width": box["width"],
            "height": box["height"],
        }
        if element_screenshots:
            element_path = viewport_dir / f"{page_id}__{element_name}.png"
            try:
                locator.screenshot(path=str(element_path))
            except Exception:
                # Element-level capture is a best-effort extra; never let
                # it break the main full-page capture for this page.
                pass

    metadata_path = viewport_dir / f"{page_id}.json"
    metadata = {
        "page_id": page_id,
        "viewport_id": viewport_id,
        "variant": variant,
        "url": url,
        "viewport": config.VIEWPORTS[viewport_id],
        "elements": elements_meta,
    }
    metadata_path.write_text(json.dumps(metadata, indent=2))

    return CapturedScreenshot(
        page_id=page_id,
        viewport_id=viewport_id,
        variant=variant,
        image_path=image_path,
        metadata_path=metadata_path,
    )


def load_metadata(metadata_path: Path) -> dict:
    return json.loads(metadata_path.read_text())
