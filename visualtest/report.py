"""
HTML + JSON report generation.

Takes the plain-dict shape produced by runner.RunSummary.to_dict() (either
fresh off a run, or reloaded later from a stored results.json) and renders
it as a self-contained HTML report plus a JSON copy. No templating
dependency is used — the HTML is built with plain string formatting,
the same approach used elsewhere in this portfolio where an extra
dependency wasn't available/needed.
"""

from __future__ import annotations

import html
import json
import os
from pathlib import Path


def generate_json_report(summary: dict, output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(summary, indent=2))
    return output_path


def _rel(report_dir: Path, target: str | None) -> str | None:
    if not target:
        return None
    try:
        return os.path.relpath(Path(target).resolve(), report_dir.resolve())
    except ValueError:
        return target


def _status_badge(passed: bool, error: str | None) -> str:
    if error:
        return '<span class="badge badge-error">NO BASELINE</span>'
    if passed:
        return '<span class="badge badge-pass">PASS</span>'
    return '<span class="badge badge-fail">FAIL</span>'


def _result_card(report_dir: Path, result: dict) -> str:
    page_id = html.escape(result["page_id"])
    viewport_id = html.escape(result["viewport_id"])
    diff_percent = result["diff_percent"]
    threshold = result["threshold_percent"]
    error = result.get("error")

    current_rel = _rel(report_dir, result.get("current_path"))
    side_by_side_rel = _rel(report_dir, result.get("side_by_side_path"))

    if error == "no_baseline":
        body = (
            '<p class="muted">No approved baseline exists yet for this page/viewport. '
            "Run <code>visualtest baseline update --confirm</code> once you're happy "
            "with how it looks.</p>"
        )
        if current_rel:
            body += f'<img class="thumb" src="{html.escape(current_rel)}" alt="current screenshot">'
    elif side_by_side_rel:
        body = (
            f'<img class="side-by-side" src="{html.escape(side_by_side_rel)}" '
            f'alt="baseline vs current vs diff for {page_id} ({viewport_id})">'
        )
    else:
        body = '<p class="muted">No comparison image available.</p>'

    ignore_regions = result.get("ignore_regions_applied") or []
    ignore_note = ""
    if ignore_regions:
        ignore_note = (
            '<p class="muted small">Ignored regions: '
            + html.escape(", ".join(ignore_regions))
            + f" ({result.get('ignored_pixel_count', 0):,} px excluded)</p>"
        )

    return f"""
    <article class="card {'fail' if (not result['passed'] and not error) else ''} {'error' if error else ''}">
      <header>
        <h3>{page_id} <span class="viewport-tag">{viewport_id}</span></h3>
        {_status_badge(result['passed'], error)}
      </header>
      <p class="metric">Diff: <strong>{diff_percent:.3f}%</strong> (threshold {threshold:.2f}%)
         &middot; {result.get('diff_pixel_count', 0):,} / {result.get('total_pixels', 0):,} px</p>
      {ignore_note}
      {body}
    </article>
    """


def generate_html_report(summary: dict, output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    report_dir = output_path.parent

    total = summary["summary"]["total"]
    passed = summary["summary"]["passed"]
    failed = summary["summary"]["failed"]
    pass_rate = (passed / total * 100) if total else 0.0

    cards = "\n".join(_result_card(report_dir, r) for r in summary["results"])

    html_doc = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>VisualTest Report — {html.escape(summary['run_id'])}</title>
<style>
  :root {{
    --pass: #1a8a5f; --fail: #c0392b; --error: #b07d0e;
    --bg: #f5f6f8; --surface: #ffffff; --border: #e3e6ea; --text: #1f2430; --muted: #6b7280;
  }}
  * {{ box-sizing: border-box; }}
  body {{ font-family: -apple-system, "Segoe UI", Roboto, Arial, sans-serif; margin: 0; background: var(--bg); color: var(--text); }}
  header.top {{ background: var(--surface); border-bottom: 1px solid var(--border); padding: 28px 40px; }}
  header.top h1 {{ margin: 0 0 6px; font-size: 22px; }}
  header.top p {{ margin: 0; color: var(--muted); font-size: 13px; }}
  .summary-bar {{ display: flex; gap: 16px; padding: 24px 40px; flex-wrap: wrap; }}
  .stat {{ background: var(--surface); border: 1px solid var(--border); border-radius: 10px; padding: 16px 22px; min-width: 130px; }}
  .stat .n {{ font-size: 26px; font-weight: 700; }}
  .stat .l {{ font-size: 12px; color: var(--muted); text-transform: uppercase; letter-spacing: .04em; }}
  .stat.pass .n {{ color: var(--pass); }}
  .stat.fail .n {{ color: var(--fail); }}
  .grid {{ display: grid; grid-template-columns: 1fr; gap: 20px; padding: 0 40px 48px; }}
  .card {{ background: var(--surface); border: 1px solid var(--border); border-left: 5px solid var(--pass); border-radius: 10px; padding: 18px 22px; }}
  .card.fail {{ border-left-color: var(--fail); }}
  .card.error {{ border-left-color: var(--error); }}
  .card header {{ display: flex; align-items: center; justify-content: space-between; margin-bottom: 8px; }}
  .card h3 {{ margin: 0; font-size: 15px; }}
  .viewport-tag {{ font-size: 11px; color: var(--muted); font-weight: 400; margin-left: 8px; border: 1px solid var(--border); border-radius: 6px; padding: 1px 7px; }}
  .badge {{ font-size: 11px; font-weight: 700; padding: 3px 10px; border-radius: 999px; letter-spacing: .03em; }}
  .badge-pass {{ background: #e5f5ee; color: var(--pass); }}
  .badge-fail {{ background: #fbe9e7; color: var(--fail); }}
  .badge-error {{ background: #fdf3df; color: var(--error); }}
  .metric {{ font-size: 13px; color: var(--muted); margin: 0 0 6px; }}
  .muted {{ color: var(--muted); font-size: 13px; }}
  .muted.small {{ font-size: 12px; margin: 0 0 10px; }}
  img.side-by-side {{ max-width: 100%; border: 1px solid var(--border); border-radius: 6px; }}
  img.thumb {{ max-width: 320px; border: 1px solid var(--border); border-radius: 6px; }}
  code {{ background: #eef0f3; padding: 1px 5px; border-radius: 4px; }}
</style>
</head>
<body>
  <header class="top">
    <h1>VisualTest Report</h1>
    <p>Run <code>{html.escape(summary['run_id'])}</code> &middot; variant <code>{html.escape(summary['variant'])}</code>
       &middot; {html.escape(summary['started_at'])} &rarr; {html.escape(summary['finished_at'])}</p>
  </header>
  <section class="summary-bar">
    <div class="stat"><div class="n">{total}</div><div class="l">Checks run</div></div>
    <div class="stat pass"><div class="n">{passed}</div><div class="l">Passed</div></div>
    <div class="stat fail"><div class="n">{failed}</div><div class="l">Failed</div></div>
    <div class="stat"><div class="n">{pass_rate:.0f}%</div><div class="l">Pass rate</div></div>
    <div class="stat"><div class="n">{summary['threshold_percent']:.2f}%</div><div class="l">Diff threshold</div></div>
  </section>
  <section class="grid">
    {cards}
  </section>
</body>
</html>
"""
    output_path.write_text(html_doc)
    return output_path
