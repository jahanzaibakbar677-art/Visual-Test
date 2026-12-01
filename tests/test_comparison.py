from __future__ import annotations

import json

from PIL import Image

from visualtest.compare import compare_pages


def _write_png(path, size=(200, 100), color=(255, 255, 255)):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, color=color).save(path)


def _write_metadata(path, elements=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"elements": elements or {}}))


def test_identical_images_pass_with_zero_diff(tmp_path):
    baseline_img = tmp_path / "baseline.png"
    current_img = tmp_path / "current.png"
    _write_png(baseline_img, color=(240, 240, 240))
    _write_png(current_img, color=(240, 240, 240))
    _write_metadata(tmp_path / "baseline.json")
    _write_metadata(tmp_path / "current.json")

    result = compare_pages(
        page_id="home",
        viewport_id="desktop",
        baseline_image_path=baseline_img,
        current_image_path=current_img,
        baseline_metadata_path=tmp_path / "baseline.json",
        current_metadata_path=tmp_path / "current.json",
    )

    assert result.passed is True
    assert result.diff_percent == 0.0
    assert result.error is None


def test_changed_image_is_detected_and_fails(tmp_path):
    baseline_img = tmp_path / "baseline.png"
    current_img = tmp_path / "current.png"
    _write_png(baseline_img, size=(200, 100), color=(255, 255, 255))

    # Paint half the "current" image a very different color — a large,
    # unmistakable visual change.
    current = Image.new("RGB", (200, 100), color=(255, 255, 255))
    for x in range(100):
        for y in range(100):
            current.putpixel((x, y), (10, 10, 10))
    current.save(current_img)

    _write_metadata(tmp_path / "baseline.json")
    _write_metadata(tmp_path / "current.json")

    result = compare_pages(
        page_id="home",
        viewport_id="desktop",
        baseline_image_path=baseline_img,
        current_image_path=current_img,
        baseline_metadata_path=tmp_path / "baseline.json",
        current_metadata_path=tmp_path / "current.json",
        threshold_percent=0.1,
    )

    assert result.passed is False
    assert result.diff_percent > 40  # roughly half the pixels changed


def test_missing_baseline_is_reported_as_error_not_crash(tmp_path):
    result = compare_pages(
        page_id="home",
        viewport_id="desktop",
        baseline_image_path=tmp_path / "does_not_exist.png",
        current_image_path=tmp_path / "current.png",
        baseline_metadata_path=tmp_path / "baseline.json",
        current_metadata_path=tmp_path / "current.json",
    )
    assert result.error == "no_baseline"
    assert result.passed is False


def test_ignore_region_excludes_masked_area_from_diff(tmp_path):
    baseline_img = tmp_path / "baseline.png"
    current_img = tmp_path / "current.png"
    _write_png(baseline_img, size=(200, 100), color=(255, 255, 255))

    current = Image.new("RGB", (200, 100), color=(255, 255, 255))
    # Change only the bottom strip — the region we'll mark as ignored.
    for x in range(200):
        for y in range(80, 100):
            current.putpixel((x, y), (0, 0, 0))
    current.save(current_img)

    footer_box = {"x": 0, "y": 80, "width": 200, "height": 20}
    _write_metadata(tmp_path / "baseline.json", elements={"dynamic_footer": footer_box})
    _write_metadata(tmp_path / "current.json", elements={"dynamic_footer": footer_box})

    without_ignore = compare_pages(
        page_id="home",
        viewport_id="desktop",
        baseline_image_path=baseline_img,
        current_image_path=current_img,
        baseline_metadata_path=tmp_path / "baseline.json",
        current_metadata_path=tmp_path / "current.json",
        ignore_region_names=[],
        threshold_percent=0.1,
    )
    assert without_ignore.passed is False

    with_ignore = compare_pages(
        page_id="home",
        viewport_id="desktop",
        baseline_image_path=baseline_img,
        current_image_path=current_img,
        baseline_metadata_path=tmp_path / "baseline.json",
        current_metadata_path=tmp_path / "current.json",
        ignore_region_names=["dynamic_footer"],
        threshold_percent=0.1,
    )
    assert with_ignore.passed is True
    assert with_ignore.diff_percent == 0.0
    assert with_ignore.ignored_pixel_count == 200 * 20


def test_different_sized_images_are_handled(tmp_path):
    baseline_img = tmp_path / "baseline.png"
    current_img = tmp_path / "current.png"
    _write_png(baseline_img, size=(200, 100), color=(255, 255, 255))

    # Taller than the baseline — e.g. a layout shift that pushed the page
    # height out. The extra 40px strip is filled with a color that is
    # neither the baseline's content color nor the white canvas padding
    # compare_pages() uses, so it is unambiguously "new content" rather
    # than an artifact of how mismatched canvases are padded.
    current = Image.new("RGB", (200, 140), color=(255, 255, 255))
    for x in range(200):
        for y in range(100, 140):
            current.putpixel((x, y), (20, 20, 20))
    current.save(current_img)

    _write_metadata(tmp_path / "baseline.json")
    _write_metadata(tmp_path / "current.json")

    result = compare_pages(
        page_id="home",
        viewport_id="desktop",
        baseline_image_path=baseline_img,
        current_image_path=current_img,
        baseline_metadata_path=tmp_path / "baseline.json",
        current_metadata_path=tmp_path / "current.json",
        threshold_percent=0.1,
    )

    assert result.width == 200
    assert result.height == 140
    assert result.passed is False  # the extra 40px strip counts as a real difference


def test_diff_and_side_by_side_images_are_written(tmp_path):
    baseline_img = tmp_path / "baseline.png"
    current_img = tmp_path / "current.png"
    _write_png(baseline_img, color=(255, 255, 255))
    _write_png(current_img, color=(0, 0, 0))
    _write_metadata(tmp_path / "baseline.json")
    _write_metadata(tmp_path / "current.json")

    diff_path = tmp_path / "out" / "diff.png"
    sbs_path = tmp_path / "out" / "sbs.png"

    result = compare_pages(
        page_id="home",
        viewport_id="desktop",
        baseline_image_path=baseline_img,
        current_image_path=current_img,
        baseline_metadata_path=tmp_path / "baseline.json",
        current_metadata_path=tmp_path / "current.json",
        diff_output_path=diff_path,
        side_by_side_output_path=sbs_path,
    )

    assert diff_path.exists()
    assert sbs_path.exists()
    assert result.diff_image_path == str(diff_path)
    assert result.side_by_side_path == str(sbs_path)
