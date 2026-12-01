"""
Baseline management.

Baselines are the "approved, known-good" screenshots everything else is
compared against. They live under ``baselines/<viewport>/<page>.png`` (plus
a ``.json`` metadata sidecar written by capture.py).

Design rules enforced here, straight from the project spec:

* Baselines are only ever written by an explicit call to
  :func:`update_baselines` (wired to the CLI's ``baseline update`` command,
  which itself requires ``--confirm``). Nothing in capture.py or compare.py
  touches the ``baselines/`` directory.
* A baseline that is about to be overwritten is archived first, under
  ``baselines/_archive/<timestamp>/``, never deleted outright — so a bad
  baseline update can always be inspected or manually restored.
* If a comparison run fails, the existing baseline is left completely
  untouched; "updating" is a separate, deliberate step.
"""

from __future__ import annotations

import datetime as _dt
import shutil
from dataclasses import dataclass
from pathlib import Path

from visualtest import config
from visualtest.capture import CapturedScreenshot, capture_matrix


@dataclass
class BaselineEntry:
    page_id: str
    viewport_id: str
    image_path: Path
    metadata_path: Path
    size_bytes: int
    modified: str


def list_baselines() -> list[BaselineEntry]:
    """Return every baseline currently on disk, newest-updated first."""
    entries: list[BaselineEntry] = []
    if not config.BASELINES_DIR.exists():
        return entries

    for viewport_dir in sorted(config.BASELINES_DIR.iterdir()):
        if not viewport_dir.is_dir() or viewport_dir.name == "_archive":
            continue
        for image_path in sorted(viewport_dir.glob("*.png")):
            if "__" in image_path.stem:
                # Skip element-level crops in the top-level listing; they
                # are supplementary, not a page baseline in their own right.
                continue
            metadata_path = viewport_dir / f"{image_path.stem}.json"
            stat = image_path.stat()
            entries.append(
                BaselineEntry(
                    page_id=image_path.stem,
                    viewport_id=viewport_dir.name,
                    image_path=image_path,
                    metadata_path=metadata_path,
                    size_bytes=stat.st_size,
                    modified=_dt.datetime.fromtimestamp(stat.st_mtime).isoformat(timespec="seconds"),
                )
            )
    entries.sort(key=lambda e: e.modified, reverse=True)
    return entries


def _archive_existing_baselines(pages: list[str], viewports: list[str]) -> Path | None:
    """Move any currently-approved baselines for this page/viewport set
    into a timestamped archive folder before they are replaced.

    Returns the archive directory used, or None if there was nothing to
    archive (e.g. first-ever baseline capture).
    """
    to_archive: list[Path] = []
    for viewport_id in viewports:
        viewport_dir = config.BASELINES_DIR / viewport_id
        if not viewport_dir.exists():
            continue
        for page_id in pages:
            for suffix in (".png", ".json"):
                candidate = viewport_dir / f"{page_id}{suffix}"
                if candidate.exists():
                    to_archive.append(candidate)

    if not to_archive:
        return None

    stamp = _dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    archive_dir = config.BASELINE_ARCHIVE_DIR / stamp
    for path in to_archive:
        relative = path.relative_to(config.BASELINES_DIR)
        destination = archive_dir / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, destination)

    return archive_dir


def update_baselines(
    *,
    pages: list[str] | None = None,
    viewports: list[str] | None = None,
    variant: str = "baseline",
    base_url: str = config.BASE_URL,
    confirm: bool = False,
) -> dict:
    """Capture fresh screenshots and promote them to approved baselines.

    This is the *only* function in the whole framework allowed to write
    into ``baselines/``. ``confirm`` exists so a caller can't trigger this
    by accident — the CLI maps it to a required ``--confirm`` flag.
    """
    if not confirm:
        raise ValueError(
            "update_baselines() requires confirm=True — baselines are only ever "
            "updated through an explicit, confirmed action (see: "
            "`visualtest baseline update --confirm`)."
        )

    pages = pages or config.DEFAULT_PAGE_IDS
    viewports = viewports or config.DEFAULT_VIEWPORT_IDS
    config.ensure_directories()

    archive_dir = _archive_existing_baselines(pages, viewports)

    captured: list[CapturedScreenshot] = capture_matrix(
        out_dir=config.BASELINES_DIR,
        pages=pages,
        viewports=viewports,
        variant=variant,
        base_url=base_url,
    )

    return {
        "updated_count": len(captured),
        "pages": pages,
        "viewports": viewports,
        "variant": variant,
        "archived_to": str(archive_dir) if archive_dir else None,
        "captured": [c.to_dict() for c in captured],
    }


def baseline_paths(page_id: str, viewport_id: str) -> tuple[Path, Path]:
    viewport_dir = config.BASELINES_DIR / viewport_id
    return viewport_dir / f"{page_id}.png", viewport_dir / f"{page_id}.json"


def has_baseline(page_id: str, viewport_id: str) -> bool:
    image_path, _ = baseline_paths(page_id, viewport_id)
    return image_path.exists()
