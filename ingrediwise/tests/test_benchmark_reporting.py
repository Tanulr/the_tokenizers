"""Portable output paths and unavailable-cost handling for benchmark reports."""
import json

from ingrediwise.eval import summarize_golden as summary


def test_report_defaults_to_selected_run_directory(tmp_path, monkeypatch):
    run_dir = tmp_path / "experiment"
    run_dir.mkdir()
    (run_dir / "frozen.json").write_text(json.dumps({
        "cases": [], "protocol": {}, "workbook_sha256": "source-hash", "workbook": "gold.xlsx",
    }), encoding="utf-8")
    monkeypatch.setattr("sys.argv", ["summarize_golden", "--out", str(run_dir)])
    summary.main()
    result = json.loads((run_dir / "report.json").read_text(encoding="utf-8"))
    assert result["summary"]["gemini_photo"]["checks"] == 0
    assert result["cost"]["gemini_paid_rate_estimate_usd"] is None


def test_unknown_price_is_not_reported_as_zero():
    assert summary.total_estimate([]) is None
    assert summary.total_estimate([{"api_cost_usd": None}]) is None
    assert summary.total_estimate([{"api_cost_usd": 0.2}, {"api_cost_usd": None}]) is None
    assert summary.total_estimate([{"api_cost_usd": 0}]) == 0
    assert summary.total_estimate([{"api_cost_usd": 0.1}, {"api_cost_usd": 0.2}]) == 0.1 + 0.2
