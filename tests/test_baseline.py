from __future__ import annotations

import pytest

from visualtest import baseline as baseline_mod


def test_update_baselines_requires_confirm(live_server, isolated_dirs):
    with pytest.raises(ValueError):
        baseline_mod.update_baselines(
            pages=["home"], viewports=["desktop"], base_url=live_server, confirm=False
        )


def test_update_baselines_creates_files(live_server, isolated_dirs):
    result = baseline_mod.update_baselines(
        pages=["home", "login"],
        viewports=["desktop"],
        base_url=live_server,
        confirm=True,
    )

    assert result["updated_count"] == 2
    assert result["archived_to"] is None  # first-ever capture, nothing to archive

    image_path, metadata_path = baseline_mod.baseline_paths("home", "desktop")
    assert image_path.exists()
    assert metadata_path.exists()
    assert baseline_mod.has_baseline("home", "desktop")
    assert baseline_mod.has_baseline("login", "desktop")
    assert not baseline_mod.has_baseline("dashboard", "desktop")


def test_update_baselines_archives_previous_version(live_server, isolated_dirs):
    baseline_mod.update_baselines(pages=["home"], viewports=["desktop"], base_url=live_server, confirm=True)
    image_path, _ = baseline_mod.baseline_paths("home", "desktop")
    first_bytes = image_path.read_bytes()

    result = baseline_mod.update_baselines(
        pages=["home"],
        viewports=["desktop"],
        variant="color_change",
        base_url=live_server,
        confirm=True,
    )

    assert result["archived_to"] is not None
    from pathlib import Path

    archived_home = Path(result["archived_to"]) / "desktop" / "home.png"
    assert archived_home.exists()
    assert archived_home.read_bytes() == first_bytes

    # The baseline itself now reflects the new ("color_change") capture,
    # and the previous bytes live only in the archive.
    assert image_path.read_bytes() != first_bytes


def test_list_baselines_reports_pages_and_viewports(live_server, isolated_dirs):
    baseline_mod.update_baselines(
        pages=["home", "products"],
        viewports=["desktop", "mobile"],
        base_url=live_server,
        confirm=True,
    )

    entries = baseline_mod.list_baselines()
    pairs = {(e.page_id, e.viewport_id) for e in entries}
    assert pairs == {
        ("home", "desktop"),
        ("home", "mobile"),
        ("products", "desktop"),
        ("products", "mobile"),
    }
    assert all(e.size_bytes > 0 for e in entries)
