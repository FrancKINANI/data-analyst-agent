"""Traces et assainissement des secrets (ADR-011, docs/security.md).

Une chaîne de connexion ou une clé qui apparaît dans une trace est une fuite :
ces tests la rendent impossible sans s'en apercevoir.
"""

from __future__ import annotations

import json

from agent.core.telemetry.span import REDACTED, Span, SpanRecorder, sanitize


def test_sanitize_redacts_sensitive_keys_at_any_depth() -> None:
    payload = {
        "dsn": "postgresql://user:pass@host/db",
        "nested": {"api_key": "nvapi-secret", "ok": 1},
        "list": [{"password": "p"}, {"token": "t"}],
        "question": "revenu 2017",
    }
    cleaned = sanitize(payload)
    assert cleaned["dsn"] == REDACTED
    assert cleaned["nested"] == {"api_key": REDACTED, "ok": 1}
    assert cleaned["list"] == [{"password": REDACTED}, {"token": REDACTED}]
    assert cleaned["question"] == "revenu 2017"


def test_sanitize_redacts_connection_strings_in_free_text() -> None:
    text = "connexion postgresql://postgres:secret@localhost:5432/olist refusée"
    cleaned = sanitize(text)
    assert "secret" not in cleaned
    assert "postgresql://" not in cleaned
    assert REDACTED in cleaned


def test_sanitize_redacts_nim_key_assignments_in_free_text() -> None:
    cleaned = sanitize("NVIDIA_NIM_API_KEY=nvapi-abc123")
    assert "nvapi-abc123" not in cleaned


def test_sanitize_leaves_ordinary_values_untouched() -> None:
    assert sanitize(42) == 42
    assert sanitize(None) is None
    assert sanitize(True) is True


def test_span_duration_is_measured_only_after_finish() -> None:
    span = Span(name="step")
    assert span.duration_ms is None
    span.finish(status="ok", rows=3)
    assert span.duration_ms is not None and span.duration_ms >= 0
    assert span.to_dict()["attributes"] == {"rows": 3}


def test_recorder_writes_one_json_line_per_span(tmp_path) -> None:
    path = tmp_path / "spans.jsonl"
    recorder = SpanRecorder(path)
    span = recorder.start("run", question="q", api_key="nvapi-secret")
    span.finish(status="done")
    assert recorder.spans == [span]
    recorder.record(span)
    assert recorder.spans == []

    with recorder.span("step.compute", rows=2) as inside:
        inside.finish(status="ok")

    lines = [json.loads(line) for line in path.read_text().splitlines()]
    assert [line["name"] for line in lines] == ["run", "step.compute"]
    assert lines[0]["attributes"]["api_key"] == REDACTED
    assert "nvapi-secret" not in path.read_text()


def test_span_context_records_error_status(tmp_path) -> None:
    path = tmp_path / "spans.jsonl"
    recorder = SpanRecorder(path)
    try:
        with recorder.span("step.failing"):
            raise ValueError("boom")
    except ValueError:
        pass

    [line] = [json.loads(line) for line in path.read_text().splitlines()]
    assert line["status"] == "error"
    assert "ValueError: boom" in line["attributes"]["error"]
