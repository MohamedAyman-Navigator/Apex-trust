"""Offline QA with synthetic Traditional JSON groups. No access to lab exports."""

import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "summarize_zap_reports.py"
spec = importlib.util.spec_from_file_location("apextrust_reports", SCRIPT)
reports = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reports)
BEFORE = "http://127.0.0.1:5000"
AFTER = "https://127.0.0.1:8443"


@pytest.fixture()
def folders(monkeypatch):
    scratch = ROOT / ".venv-temp"
    scratch.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=scratch) as directory:
        base = Path(directory)
        monkeypatch.setattr(reports, "SCANS", base)
        inputs = []
        for name in ("before", "after"):
            (base / name).mkdir()
            inputs.append(base / name / "zap_report.json")
        yield inputs


def example(origin, *risks):
    return {
        "site": [
            {
                "@name": origin,
                "alerts": [
                    {"riskcode": risk, "count": "3", "instances": [{}, {}, {}], "desc": "private"}
                    for risk in risks
                ],
            }
        ]
    }


def test_markdown_counts_groups_without_details_or_instance_multiplication(folders, capsys):
    before, after = folders
    before.write_text(json.dumps(example(BEFORE, "3", "2", 2, "1", 0)), encoding="utf-8-sig")
    after.write_text(json.dumps(example(AFTER, 1, "0", 0)), encoding="utf-16")
    assert reports.main() == 0
    captured = capsys.readouterr()
    assert not captured.err
    assert captured.out.splitlines() == [
        "| Alert severity | Before (v1) | After (v2) |",
        "| --- | ---: | ---: |",
        "| High | 1 | 0 |",
        "| Medium | 2 | 0 |",
        "| Low | 1 | 1 |",
        "| Informational | 1 | 2 |",
        "| Total | 5 | 3 |",
    ]


def test_absent_is_distinct_from_no_alerts(folders, capsys):
    before, after = folders
    assert reports.main() == 0
    assert "| Total | Pending | Pending |" in capsys.readouterr().out
    assert not before.exists() and not after.exists()
    after.write_text(json.dumps(example(AFTER)), encoding="utf-8")
    assert reports.main() == 0
    assert "| Total | Pending | 0 |" in capsys.readouterr().out


def test_separate_host_port_and_tls_metadata():
    site = {"@host": "127.0.0.1", "@port": 8443, "@ssl": True, "alerts": [{"riskcode": "1"}]}
    assert reports.count_alerts({"site": [site]}, AFTER) == {"Low": 1}


@pytest.mark.parametrize(
    "document",
    [
        {},
        {"site": []},
        {"site": [{"@name": BEFORE}]},
        {"site": [{"alerts": []}]},
        {"site": [{"@name": BEFORE, "alerts": None}]},
        {"site": [{"@name": BEFORE, "@ssl": "true", "alerts": []}]},
        {"site": example(BEFORE)["site"] + example(AFTER)["site"]},
        example(AFTER, 3),
        example(BEFORE, 4),
        example(BEFORE, False),
        example(BEFORE, None),
    ],
)
def test_ambiguous_or_invalid_data_cannot_produce_a_table(folders, document, capsys):
    before, _ = folders
    before.write_text(json.dumps(document), encoding="utf-8")
    assert reports.main() == 1
    captured = capsys.readouterr()
    assert not captured.out
    assert "scans/before/zap_report.json" in captured.err
    assert "private" not in captured.err


def test_malformed_json_does_not_disclose_raw_content(folders, capsys):
    before, after = folders
    before.write_text(json.dumps(example(BEFORE, 2)), encoding="utf-8")
    after.write_text("private incomplete document", encoding="utf-8")
    assert reports.main() == 1
    captured = capsys.readouterr()
    assert not captured.out and "invalid JSON" in captured.err
    assert "private" not in captured.err
