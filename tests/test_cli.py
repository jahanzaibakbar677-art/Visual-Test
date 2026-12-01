from __future__ import annotations

from click.testing import CliRunner

from visualtest import config
from visualtest.cli import cli


def _baseline_update_args(pages, viewports, base_url, confirm=True):
    args = ["baseline", "update", "--pages", pages, "--viewports", viewports, "--base-url", base_url]
    if confirm:
        args.append("--confirm")
    return args


def test_capture_command_writes_screenshots(live_server, isolated_dirs, tmp_path):
    runner = CliRunner()
    out_dir = tmp_path / "cli_capture"
    args = [
        "capture",
        "--pages", "home",
        "--viewports", "desktop",
        "--base-url", live_server,
        "--out", str(out_dir),
    ]
    result = runner.invoke(cli, args)
    assert result.exit_code == 0, result.output
    assert "Captured 1 screenshot" in result.output
    assert (out_dir / "desktop" / "home.png").exists()


def test_baseline_update_refuses_without_confirm(live_server, isolated_dirs):
    runner = CliRunner()
    args = _baseline_update_args("home", "desktop", live_server, confirm=False)
    result = runner.invoke(cli, args)
    assert result.exit_code == 2
    assert "--confirm" in result.output


def test_baseline_update_and_list(live_server, isolated_dirs):
    runner = CliRunner()
    args = _baseline_update_args("home,login", "desktop", live_server)
    update_result = runner.invoke(cli, args)
    assert update_result.exit_code == 0, update_result.output
    assert "Updated 2 baseline" in update_result.output

    list_result = runner.invoke(cli, ["baseline", "list"])
    assert list_result.exit_code == 0
    assert "home" in list_result.output
    assert "login" in list_result.output


def test_compare_command_passes_on_unchanged_page(live_server, isolated_dirs):
    runner = CliRunner()
    runner.invoke(cli, _baseline_update_args("home", "desktop", live_server))

    compare_args = [
        "compare",
        "--pages", "home",
        "--viewports", "desktop",
        "--base-url", live_server,
        "--run-id", "cli_test_run",
    ]
    compare_result = runner.invoke(cli, compare_args)
    assert compare_result.exit_code == 0, compare_result.output
    assert "1/1 passed" in compare_result.output

    report_html = config.REPORTS_DIR / "runs" / "cli_test_run" / "report.html"
    report_json = config.REPORTS_DIR / "runs" / "cli_test_run" / "report.json"
    assert report_html.exists()
    assert report_json.exists()


def test_compare_command_fails_on_changed_page(live_server, isolated_dirs):
    runner = CliRunner()
    runner.invoke(cli, _baseline_update_args("home", "desktop", live_server))

    compare_args = [
        "compare",
        "--pages", "home",
        "--viewports", "desktop",
        "--variant", "color_change",
        "--base-url", live_server,
        "--run-id", "cli_test_run_fail",
    ]
    compare_result = runner.invoke(cli, compare_args)
    assert compare_result.exit_code == 1
    assert "FAIL" in compare_result.output


def test_report_command_regenerates_from_stored_run(live_server, isolated_dirs):
    runner = CliRunner()
    runner.invoke(cli, _baseline_update_args("home", "desktop", live_server))
    compare_args = [
        "compare",
        "--pages", "home",
        "--viewports", "desktop",
        "--base-url", live_server,
        "--run-id", "report_regen",
    ]
    runner.invoke(cli, compare_args)

    report_html = config.REPORTS_DIR / "runs" / "report_regen" / "report.html"
    report_html.unlink()
    assert not report_html.exists()

    result = runner.invoke(cli, ["report", "--run-id", "report_regen"])
    assert result.exit_code == 0, result.output
    assert report_html.exists()


def test_report_command_unknown_run_id_errors(live_server, isolated_dirs):
    runner = CliRunner()
    result = runner.invoke(cli, ["report", "--run-id", "does_not_exist"])
    assert result.exit_code == 1
