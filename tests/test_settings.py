import json

import pytest

from app.settings import SettingsStore


def test_defaults_and_validation(tmp_path):
    store = SettingsStore(tmp_path / "settings.json")
    values = store.snapshot()
    assert values["confidence_threshold"] == 0.9
    assert values["camera_fps"] == 6
    assert values["context_mode"] == "off"
    updated = store.update({"confidence_threshold": 0.93, "camera_fps": 4})
    assert updated["confidence_threshold"] == 0.93
    assert updated["camera_fps"] == 4
    with pytest.raises(ValueError):
        store.update({"confidence_threshold": 1.5})
    with pytest.raises(ValueError):
        store.update({"camera_fps": 7})
    with pytest.raises(ValueError):
        store.update({"context_mode": "otro"})


def test_candidate_threshold_follows_low_announce_threshold(tmp_path):
    store = SettingsStore(tmp_path / "settings.json")
    updated = store.update({"confidence_threshold": 0.50})
    assert updated["confidence_threshold"] == 0.5
    assert updated["candidate_threshold"] < 0.5


def test_low_power_and_persistence(tmp_path):
    path = tmp_path / "settings.json"
    store = SettingsStore(path)
    store.update({"low_power": True, "theme": "light", "text_scale": 1.3})
    assert store.effective_fps() == 2
    reloaded = SettingsStore(path)
    assert reloaded.snapshot()["low_power"] is True
    assert reloaded.snapshot()["theme"] == "light"
    assert reloaded.snapshot()["text_scale"] == 1.3
    assert json.loads(path.read_text(encoding="utf-8"))["theme"] == "light"


def test_invalid_file_falls_back_to_defaults(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text("{no es json", encoding="utf-8")
    store = SettingsStore(path)
    assert store.snapshot()["confidence_threshold"] == 0.9
