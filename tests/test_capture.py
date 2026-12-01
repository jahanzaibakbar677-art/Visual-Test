from __future__ import annotations

from visualtest.capture import capture_matrix, load_metadata


def test_capture_matrix_writes_image_and_metadata(live_server, isolated_dirs, tmp_path):
    out_dir = tmp_path / "capture_out"

    results = capture_matrix(
        out_dir=out_dir,
        pages=["home"],
        viewports=["desktop"],
        variant="baseline",
        base_url=live_server,
    )

    assert len(results) == 1
    shot = results[0]
    assert shot.page_id == "home"
    assert shot.viewport_id == "desktop"
    assert shot.image_path.exists()
    assert shot.image_path.stat().st_size > 0
    assert shot.metadata_path.exists()

    metadata = load_metadata(shot.metadata_path)
    assert metadata["page_id"] == "home"
    assert metadata["variant"] == "baseline"
    assert "dynamic_footer" in metadata["elements"]
    footer_box = metadata["elements"]["dynamic_footer"]
    assert footer_box["width"] > 0
    assert footer_box["height"] > 0


def test_capture_matrix_multiple_pages_and_viewports(live_server, isolated_dirs, tmp_path):
    out_dir = tmp_path / "capture_multi"

    results = capture_matrix(
        out_dir=out_dir,
        pages=["home", "login"],
        viewports=["desktop", "mobile"],
        variant="baseline",
        base_url=live_server,
    )

    assert len(results) == 4
    pairs = {(r.page_id, r.viewport_id) for r in results}
    assert pairs == {
        ("home", "desktop"),
        ("home", "mobile"),
        ("login", "desktop"),
        ("login", "mobile"),
    }

    from PIL import Image

    mobile_home = next(r for r in results if r.page_id == "home" and r.viewport_id == "mobile")
    desktop_home = next(r for r in results if r.page_id == "home" and r.viewport_id == "desktop")
    assert Image.open(mobile_home.image_path).width == 375
    assert Image.open(desktop_home.image_path).width == 1440
