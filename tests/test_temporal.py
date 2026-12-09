from app.temporal import FrameState, TemporalAnnouncer


def frame(value=None, count=1):
    detections = [] if value is None else [
        {"denomination": value, "confidence": 0.95, "box": [0, 0, 1, 1]}
    ] * count
    return {"detections": detections}


def test_announces_stable_single_note_once_and_on_return():
    now = [0.0]
    announcer = TemporalAnnouncer(clock=lambda: now[0])
    assert announcer.update(frame(20_000)) is None
    assert announcer.stable is False
    now[0] = 0.2
    assert announcer.update(frame(20_000)) == {"text": "Billete de veinte mil pesos."}
    assert announcer.stable is True
    now[0] = 0.4
    assert announcer.update(frame(20_000)) is None
    now[0] = 1.0
    announcer.update(frame())
    now[0] = 3.5
    assert announcer.update(frame(20_000)) is None
    now[0] = 3.7
    assert announcer.update(frame(20_000)) == {"text": "Billete de veinte mil pesos."}


def test_multiple_notes_prompts_one_at_a_time_with_cooldown():
    now = [0.0]
    announcer = TemporalAnnouncer(clock=lambda: now[0])
    assert announcer.update(frame(20_000, count=2)) == {
        "text": "Veo más de un billete. Preséntalos de a uno."
    }
    now[0] = 1.0
    assert announcer.update(frame(20_000, count=2)) is None


def test_low_confidence_candidate_asks_to_move_closer():
    now = [0.0]
    announcer = TemporalAnnouncer(clock=lambda: now[0])
    result = {
        "detections": [],
        "candidates": [{"denomination": 20_000, "confidence": 0.7, "box": [0, 0, 1, 1]}],
    }
    assert announcer.update(result) is None
    now[0] = 0.2
    message = announcer.update(result)
    assert message["kind"] == "nudge"
    assert "Acércalo" in message["text"]
    now[0] = 1.0
    assert announcer.update(result) is None
    now[0] = 9.0
    assert announcer.update(result)["kind"] == "nudge"
    now[0] = 9.2
    assert announcer.update(result) is None


def test_changed_denomination_requires_temporal_confirmation():
    now = [0.0]
    announcer = TemporalAnnouncer(clock=lambda: now[0])
    announcer.update(frame(20_000))
    now[0] = 0.1
    announcer.update(frame(20_000))
    now[0] = 0.2
    assert announcer.update(frame(5_000)) is None
    now[0] = 0.3
    assert announcer.update(frame(5_000)) == {"text": "Billete de cinco mil pesos."}


def test_static_photo_result_does_not_expire(monkeypatch):
    state = FrameState()
    result = {"detections": [{"denomination": 20_000}]}
    state.update(b"jpeg", result, persistent=True)
    monkeypatch.setattr("app.temporal.time.monotonic", lambda: 3_600.0)
    _, snapshot = state.snapshot(max_age=5)
    assert snapshot is result


def test_live_result_expires(monkeypatch):
    monkeypatch.setattr("app.temporal.time.monotonic", lambda: 100.0)
    state = FrameState()
    result = {"detections": [{"denomination": 20_000}]}
    state.update(b"jpeg", result, persistent=False)
    monkeypatch.setattr("app.temporal.time.monotonic", lambda: 3_600.0)
    _, snapshot = state.snapshot(max_age=5)
    assert snapshot is None
