"""
Pixel-level image comparison.

Given a baseline screenshot and a freshly captured "current" screenshot
(both produced by capture.py, which also wrote a JSON metadata sidecar
next to each), this module:

1. Aligns the two images onto a common canvas (handling the case where a
   layout change made one image a different size than the other).
2. Masks out any configured "ignore regions" (looked up by name from the
   metadata sidecars) so known-dynamic content doesn't trigger a false
   failure.
3. Computes a per-pixel difference, counts how many pixels differ by more
   than a small sensitivity threshold, and expresses that as a percentage
   of the (non-ignored) image area.
4. Renders a highlighted diff image (differences painted in magenta over a
   dimmed version of the current screenshot) and a side-by-side comparison
   image (baseline | current | diff).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from visualtest import config


@dataclass
class ComparisonResult:
    page_id: str
    viewport_id: str
    passed: bool
    diff_percent: float
    threshold_percent: float
    width: int
    height: int
    total_pixels: int
    diff_pixel_count: int
    ignored_pixel_count: int
    ignore_regions_applied: list[str]
    baseline_path: str
    current_path: str
    diff_image_path: str | None
    side_by_side_path: str | None
    error: str | None = None
    ignore_regions_detail: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "page_id": self.page_id,
            "viewport_id": self.viewport_id,
            "passed": self.passed,
            "diff_percent": round(self.diff_percent, 4),
            "threshold_percent": self.threshold_percent,
            "width": self.width,
            "height": self.height,
            "total_pixels": self.total_pixels,
            "diff_pixel_count": self.diff_pixel_count,
            "ignored_pixel_count": self.ignored_pixel_count,
            "ignore_regions_applied": self.ignore_regions_applied,
            "ignore_regions_detail": self.ignore_regions_detail,
            "baseline_path": self.baseline_path,
            "current_path": self.current_path,
            "diff_image_path": self.diff_image_path,
            "side_by_side_path": self.side_by_side_path,
            "error": self.error,
        }


def _load_metadata(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text())
    except json.JSONDecodeError:
        return {}


def _resolve_ignore_boxes(
    ignore_region_names: list[str],
    baseline_metadata: dict,
    current_metadata: dict,
) -> list[dict]:
    """Resolve named ignore regions to pixel boxes.

    Prefers the baseline's recorded element position; falls back to the
    current capture's position if the baseline has no record of it (e.g.
    the element is brand new). A name that resolves in neither metadata
    file is silently skipped rather than erroring, since a region simply
    not existing on a given page is a normal, harmless case.
    """
    boxes: list[dict] = []
    baseline_elements = baseline_metadata.get("elements", {})
    current_elements = current_metadata.get("elements", {})

    for name in ignore_region_names:
        box = baseline_elements.get(name) or current_elements.get(name)
        if box is None:
            continue
        boxes.append({"name": name, **box})
    return boxes


def _paste_on_canvas(image: Image.Image, size: tuple[int, int]) -> Image.Image:
    canvas = Image.new("RGB", size, color=(255, 255, 255))
    canvas.paste(image.convert("RGB"), (0, 0))
    return canvas


def compare_pages(
    *,
    page_id: str,
    viewport_id: str,
    baseline_image_path: Path,
    current_image_path: Path,
    baseline_metadata_path: Path,
    current_metadata_path: Path,
    diff_output_path: Path | None = None,
    side_by_side_output_path: Path | None = None,
    ignore_region_names: list[str] | None = None,
    threshold_percent: float = config.DEFAULT_THRESHOLD_PERCENT,
    sensitivity: int = config.PIXEL_DIFF_SENSITIVITY,
) -> ComparisonResult:
    ignore_region_names = ignore_region_names or []

    if not baseline_image_path.exists():
        return ComparisonResult(
            page_id=page_id,
            viewport_id=viewport_id,
            passed=False,
            diff_percent=100.0,
            threshold_percent=threshold_percent,
            width=0,
            height=0,
            total_pixels=0,
            diff_pixel_count=0,
            ignored_pixel_count=0,
            ignore_regions_applied=[],
            baseline_path=str(baseline_image_path),
            current_path=str(current_image_path),
            diff_image_path=None,
            side_by_side_path=None,
            error="no_baseline",
        )

    baseline_img = Image.open(baseline_image_path)
    current_img = Image.open(current_image_path)

    width = max(baseline_img.width, current_img.width)
    height = max(baseline_img.height, current_img.height)

    baseline_canvas = _paste_on_canvas(baseline_img, (width, height))
    current_canvas = _paste_on_canvas(current_img, (width, height))

    baseline_arr = np.asarray(baseline_canvas, dtype=np.int16)
    current_arr = np.asarray(current_canvas, dtype=np.int16)

    # Per-pixel diff = max channel-wise absolute difference. More sensitive
    # to a pure color change on one channel than averaging would be.
    diff_arr = np.abs(baseline_arr - current_arr).max(axis=2)
    diff_mask = diff_arr > sensitivity

    baseline_metadata = _load_metadata(baseline_metadata_path)
    current_metadata = _load_metadata(current_metadata_path)
    ignore_boxes = _resolve_ignore_boxes(ignore_region_names, baseline_metadata, current_metadata)

    ignored_mask = np.zeros_like(diff_mask, dtype=bool)
    for box in ignore_boxes:
        x0 = max(0, int(box["x"]))
        y0 = max(0, int(box["y"]))
        x1 = min(width, int(box["x"] + box["width"]))
        y1 = min(height, int(box["y"] + box["height"]))
        if x1 > x0 and y1 > y0:
            ignored_mask[y0:y1, x0:x1] = True

    counted_diff_mask = diff_mask & ~ignored_mask
    total_pixels = width * height
    ignored_pixel_count = int(ignored_mask.sum())
    diff_pixel_count = int(counted_diff_mask.sum())
    comparable_pixels = max(1, total_pixels - ignored_pixel_count)
    diff_percent = (diff_pixel_count / comparable_pixels) * 100.0

    passed = diff_percent <= threshold_percent

    diff_image_str = None
    side_by_side_str = None

    if diff_output_path is not None:
        diff_output_path.parent.mkdir(parents=True, exist_ok=True)
        diff_image = _render_diff_image(current_canvas, counted_diff_mask, ignored_mask)
        diff_image.save(diff_output_path)
        diff_image_str = str(diff_output_path)

    if side_by_side_output_path is not None:
        side_by_side_output_path.parent.mkdir(parents=True, exist_ok=True)
        diff_image = diff_image if diff_output_path is not None else _render_diff_image(
            current_canvas, counted_diff_mask, ignored_mask
        )
        side_by_side = _render_side_by_side(baseline_canvas, current_canvas, diff_image)
        side_by_side.save(side_by_side_output_path)
        side_by_side_str = str(side_by_side_output_path)

    return ComparisonResult(
        page_id=page_id,
        viewport_id=viewport_id,
        passed=passed,
        diff_percent=diff_percent,
        threshold_percent=threshold_percent,
        width=width,
        height=height,
        total_pixels=total_pixels,
        diff_pixel_count=diff_pixel_count,
        ignored_pixel_count=ignored_pixel_count,
        ignore_regions_applied=[b["name"] for b in ignore_boxes],
        ignore_regions_detail=ignore_boxes,
        baseline_path=str(baseline_image_path),
        current_path=str(current_image_path),
        diff_image_path=diff_image_str,
        side_by_side_path=side_by_side_str,
    )


def _render_diff_image(
    current_canvas: Image.Image, diff_mask: np.ndarray, ignored_mask: np.ndarray
) -> Image.Image:
    """Dim the current screenshot and paint counted differences in magenta,
    and ignored (masked-out) regions in a translucent yellow hatch, so a
    human looking at the report can see both what changed and what was
    deliberately excluded.
    """
    base = np.asarray(current_canvas.convert("RGB"), dtype=np.uint8).copy()
    dimmed = (base.astype(np.float32) * 0.45).astype(np.uint8)

    dimmed[diff_mask] = np.array([230, 30, 150], dtype=np.uint8)

    result = Image.fromarray(dimmed, mode="RGB")

    if ignored_mask.any():
        overlay = Image.new("RGBA", result.size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)
        ys, xs = np.where(ignored_mask)
        if len(xs):
            x0, x1 = int(xs.min()), int(xs.max())
            y0, y1 = int(ys.min()), int(ys.max())
            draw.rectangle([x0, y0, x1, y1], outline=(240, 200, 20, 255), width=2)
        result = Image.alpha_composite(result.convert("RGBA"), overlay).convert("RGB")

    return result


def _render_side_by_side(baseline: Image.Image, current: Image.Image, diff: Image.Image) -> Image.Image:
    gap = 12
    label_h = 28
    width = baseline.width + current.width + diff.width + gap * 2
    height = max(baseline.height, current.height, diff.height) + label_h

    canvas = Image.new("RGB", (width, height), color=(245, 246, 248))
    draw = ImageDraw.Draw(canvas)

    x = 0
    for label, img in (("Baseline", baseline), ("Current", current), ("Diff", diff)):
        draw.text((x + 4, 6), label, fill=(30, 30, 40))
        canvas.paste(img, (x, label_h))
        x += img.width + gap

    return canvas
