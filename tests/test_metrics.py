import json

from app.metrics import MetricsStore


def test_records_agent_vision_asr_and_ui(tmp_path):
    store = MetricsStore(tmp_path / "metrics.jsonl")
    store.record("agent", ms=120.0, action="time", source="hands_free", ok=True)
    store.record("agent", ms=80.0, action="inspect_money", source="text", ok=True)
    store.record(
        "vision",
        ms=40.0,
        status="single",
        detections=1,
        candidates=0,
        denomination=20_000,
        confidence=0.98,
    )
    store.record("asr", ms=900.0, final_ms=250.0, partials=4, chars=10, ok=True)
    store.record("tts", ms=60.0, chars=30, ok=True)
    store.record_ui("hands_free_start", view="now")
    summary = store.snapshot(limit=10)
    assert summary["totals"]["agent_calls"] == 2
    assert summary["totals"]["vision_frames"] == 1
    assert summary["totals"]["asr_finals"] == 1
    assert summary["totals"]["tts_calls"] == 1
    assert summary["totals"]["ui_events"] == 1
    assert summary["agent"]["p50_ms"] == 100.0
    assert summary["agent"]["actions"]["time"] == 1
    assert summary["vision"]["denominations"]["20000"] == 1
    assert summary["vision"]["detections_total"] == 1
    assert summary["asr_final"]["p50_ms"] == 250.0
    assert summary["ui"]["names"]["hands_free_start"] == 1
    assert summary["recent"][0]["event"] == "ui"


def test_vision_sampling_avoids_flooding(tmp_path):
    store = MetricsStore(tmp_path / "metrics.jsonl")
    empty = {"status": "empty", "inference_ms": 10, "detections": [], "candidates": []}
    store.record_vision(empty, 0.9)
    store.record_vision(empty, 0.9)
    store.record_vision(empty, 0.9)
    assert store.snapshot()["totals"]["vision_frames"] == 1


def test_exports_reset_and_persistence(tmp_path):
    path = tmp_path / "metrics.jsonl"
    store = MetricsStore(path)
    store.record("agent", ms=10, action="help", source="text", ok=True)
    export = store.export_json()
    assert json.loads(export)["summary"]["totals"]["agent_calls"] == 1
    assert "agent" in store.export_csv()
    reloaded = MetricsStore(path)
    assert reloaded.snapshot()["totals"]["agent_calls"] == 1
    store.reset()
    assert store.snapshot()["totals"]["events"] == 0
    assert path.read_text(encoding="utf-8") == ""


def test_window_filter(tmp_path):
    store = MetricsStore(tmp_path / "metrics.jsonl")
    store.record("agent", ms=10, action="help", source="text", ok=True)
    assert store.snapshot(window="today")["totals"]["agent_calls"] == 1
    assert store.snapshot(window="all")["totals"]["agent_calls"] == 1
