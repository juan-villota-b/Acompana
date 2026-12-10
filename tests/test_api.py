from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app

SAMPLE = Path(__file__).resolve().parents[1] / "assets" / "samples" / "20000.jpg"


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as test_client:
        yield test_client


def test_health_and_index(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["local"] is True
    assert payload["vision"]["ready"] is True
    assert payload["vision"]["threshold"] == 0.90
    assert payload["asr"]["ready"] is True
    assert payload["tts"]["ready"] is True
    assert client.get("/").status_code == 200


def test_vision_http_and_websocket(client):
    response = client.post("/api/vision", content=SAMPLE.read_bytes())
    assert response.status_code == 200
    payload = response.json()
    assert payload["detections"][0]["denomination"] == 20_000
    with client.websocket_connect("/ws/vision") as socket:
        socket.send_bytes(SAMPLE.read_bytes())
        result = socket.receive_json()
    assert result["type"] == "detections"
    assert result["detections"][0]["confidence"] >= 0.90


def test_agent_uses_real_vision_result(client):
    client.post("/api/vision", content=SAMPLE.read_bytes())
    response = client.post("/api/agent", json={"text": "¿Qué billete tengo?", "history": []})
    assert response.status_code == 200
    payload = response.json()
    assert payload["action"] == "inspect_money"
    assert "veinte mil pesos" in payload["speak"]
    assert "50 pesos" not in payload["speak"]


def test_agent_audio_action_contract(client):
    repeat = client.post("/api/agent", json={"text": "Repite", "history": []}).json()
    stop = client.post("/api/agent", json={"text": "Detén el audio", "history": []}).json()
    assert repeat["action"] == "repeat"
    assert stop["action"] == "stop"
    assert repeat["speak"] == ""
    assert stop["speak"] == ""


def test_counting_flow_over_api(client):
    client.post("/api/ledger/reset")
    start = client.post("/api/agent", json={"text": "Empieza a contar", "history": []}).json()
    assert start["action"] == "count_start"
    assert start["count"]["counting"] is True

    with client.websocket_connect("/ws/vision") as socket:
        socket.send_bytes(SAMPLE.read_bytes())
        first = socket.receive_json()
        socket.send_bytes(SAMPLE.read_bytes())
        second = socket.receive_json()
        socket.send_bytes(SAMPLE.read_bytes())
        third = socket.receive_json()
    assert first["count"]["added"] is None
    assert second["count"]["added"] == 20_000
    assert third["count"]["added"] is None

    assert "1 de" not in second["announcement"]["text"]
    total = client.post("/api/agent", json={"text": "¿Cuánto llevo?", "history": []}).json()
    assert total["action"] == "count_total"
    assert "veinte mil pesos" in total["speak"]
    assert "1 de" not in total["speak"]
    assert total["count"]["count"] == 1

    undo = client.post("/api/agent", json={"text": "Deshaz el último", "history": []}).json()
    assert undo["count"]["count"] == 0

    stopped = client.post("/api/agent", json={"text": "Termina de contar", "history": []}).json()
    assert stopped["action"] == "count_stop"
    state = client.get("/api/ledger").json()
    assert state["counting"] is False


def test_manual_count_counts_equal_bills(client):
    client.post("/api/ledger/reset")
    client.post("/api/ledger/start")
    client.post("/api/vision", content=SAMPLE.read_bytes())
    first = client.post("/api/ledger/count")
    assert first.status_code == 200
    assert first.json()["added"] == 20_000
    second = client.post("/api/ledger/count")
    assert second.status_code == 200
    assert second.json()["added"] == 20_000
    assert second.json()["total"] == 40_000
    assert second.json()["count"] == 2
    client.post("/api/ledger/stop")


def test_count_summary_hides_breakdown_until_the_end():
    from app.ledger import CountUpdate
    from app.main import _count_summary

    update = CountUpdate(
        added=10_000,
        total=30_000,
        count=2,
        by_denomination={20_000: 1, 10_000: 1},
        counting=True,
    )
    assert "1 de" in _count_summary(update, detail=True)
    assert "1 de" not in _count_summary(update, detail=False)
    assert "treinta mil" in _count_summary(update, detail=False)


def test_count_stop_is_deterministic(client):
    """The phone resolves count intent without an LLM; the web does the same."""
    client.post("/api/ledger/start")
    keep = client.post("/api/agent", json={"text": "ya fue", "history": []}).json()
    assert keep["action"] != "count_stop"
    assert client.get("/api/ledger").json()["counting"] is True

    stop = client.post(
        "/api/agent", json={"text": "termina de contar", "history": []}
    ).json()
    assert stop["action"] == "count_stop"
    assert client.get("/api/ledger").json()["counting"] is False


def test_calculator_and_reminder_routes(client):
    change = client.post(
        "/api/agent",
        json={"text": "Pagué con cincuenta mil y vale treinta y dos mil", "history": []},
    ).json()
    assert change["action"] == "calc_change"
    assert "dieciocho mil pesos" in change["speak"]

    total = client.post(
        "/api/agent", json={"text": "¿Cuánto es cinco mil más veinte mil?", "history": []}
    ).json()
    assert total["action"] == "calc_sum"
    assert "veinticinco mil pesos" in total["speak"]

    percent = client.post(
        "/api/agent",
        json={"text": "¿Cuánto es el 10 por ciento de 50 mil?", "history": []},
    ).json()
    assert percent["action"] == "calc_percent"
    assert "cinco mil pesos" in percent["speak"]

    half = client.post(
        "/api/agent", json={"text": "La mitad de 50 mil", "history": []}
    ).json()
    assert half["action"] == "calc_math"
    assert "veinticinco mil pesos" in half["speak"]

    reminder = client.post(
        "/api/agent",
        json={"text": "Recuérdame en diez minutos tomar agua", "history": []},
    ).json()
    assert reminder["action"] == "reminder_set"
    assert "tomar agua" in reminder["speak"]

    pending = client.get("/api/reminders").json()["reminders"]
    assert any(item["text"] == "tomar agua" for item in pending)
    client.post("/api/agent", json={"text": "Cancela los recordatorios", "history": []})


def test_absolute_reminder_and_cancel_over_api(client):
    client.post("/api/agent", json={"text": "Cancela los recordatorios", "history": []})
    created = client.post(
        "/api/agent",
        json={
            "text": "Configura un recordatorio para tomar agua a las 4 y media de la mañana",
            "history": [],
        },
    ).json()
    assert created["action"] == "reminder_set"
    assert "tomar agua" in created["speak"]

    listed = client.post("/api/agent", json={"text": "¿Qué recordatorios tengo?", "history": []}).json()
    assert "tomar agua" in listed["speak"]

    cancelled = client.post(
        "/api/agent", json={"text": "Cancela el recordatorio de tomar agua", "history": []}
    ).json()
    assert cancelled["action"] == "reminder_cancel"
    assert "Cancelé" in cancelled["speak"]
    assert client.get("/api/reminders").json()["reminders"] == []


def test_expense_tracking_over_api(client):
    client.delete("/api/expenses")
    added = client.post(
        "/api/agent", json={"text": "Gasté 20 mil en taxi", "history": []}
    ).json()
    assert added["action"] == "expense_add"
    assert "veinte mil pesos" in added["speak"]
    assert "taxi" in added["speak"]

    total = client.post(
        "/api/agent", json={"text": "¿Cuánto he gastado hoy?", "history": []}
    ).json()
    assert total["action"] == "expense_total"
    assert "veinte mil pesos" in total["speak"]

    listing = client.post(
        "/api/agent", json={"text": "¿En qué he gastado?", "history": []}
    ).json()
    assert listing["action"] == "expense_list"
    assert "taxi" in listing["speak"]

    assert client.get("/api/expenses").json()["total"] == 20_000
    client.delete("/api/expenses")


def test_tts_returns_wav(client):
    response = client.post("/api/tts", json={"text": "Billete de veinte mil pesos."})
    assert response.status_code == 200
    assert response.content[:4] == b"RIFF"
    assert len(response.content) > 10_000


def test_asr_websocket_finishes_cleanly(client):
    with client.websocket_connect("/ws/asr") as socket:
        socket.send_bytes(b"\x00\x00" * 1600)
        socket.send_json({"type": "stop"})
        result = socket.receive_json()
    assert result["type"] == "final"
    assert isinstance(result["text"], str)


def test_time_uses_system_time_tool(client):
    response = client.post("/api/agent", json={"text": "¿Qué hora es?", "source": "voice"})
    assert response.status_code == 200
    payload = response.json()
    assert payload["action"] == "time"
    assert payload["tool"]["tool"] == "system_time"
    assert payload["tool"]["iso"]
    assert payload["speak"]
    assert payload["chat"]["meta"]["tool"] == "system_time"
    client.delete(f"/api/chats/{payload['chat']['id']}")


def test_agent_creates_one_chat_per_call(client):
    response = client.post(
        "/api/agent",
        json={"text": "¿Qué hora es?", "source": "voice", "view": "now"},
    )
    assert response.status_code == 200
    payload = response.json()
    chat = payload["chat"]
    assert chat["title"] == "¿Qué hora es?"
    assert chat["source"] == "voice"
    assert chat["action"] == "time"
    assert len(chat["messages"]) == 2
    assert payload["latency_ms"] >= 0

    fetched = client.get(f"/api/chats/{chat['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["messages"][0]["role"] == "user"
    assert client.delete(f"/api/chats/{chat['id']}").status_code == 200


def test_chats_search_export_and_create(client):
    created = client.post(
        "/api/chats",
        json={
            "user_text": "Prueba de búsqueda única",
            "answer": "Respuesta de prueba",
            "action": "help",
            "source": "system",
            "status": "ok",
            "meta": {"latency_ms": 5},
        },
    )
    assert created.status_code == 200
    chat = created.json()
    found = client.get("/api/chats", params={"query": "búsqueda única"}).json()
    assert any(item["id"] == chat["id"] for item in found["chats"])
    assert "Prueba de búsqueda única" in client.get("/api/chats/export?format=md").text
    assert "Prueba de búsqueda única" in client.get("/api/chats/export?format=csv").text
    assert chat["id"] in client.get("/api/chats/export?format=json").text
    assert client.delete(f"/api/chats/{chat['id']}").status_code == 200


def test_metrics_diagnostics_and_ui_event(client):
    before = client.get("/api/metrics").json()
    assert before["totals"]["agent_calls"] >= 0
    event = client.post("/api/metrics/event", json={"name": "test_event", "data": {"view": "now"}})
    assert event.status_code == 200
    after = client.get("/api/metrics").json()
    assert after["totals"]["ui_events"] >= before["totals"]["ui_events"] + 1
    assert after["ui"]["names"].get("test_event", 0) >= 1
    diagnostics = client.get("/api/diagnostics").json()
    assert diagnostics["platform"]["machine"]
    assert diagnostics["memory"]["total_bytes"] > 0
    assert client.get("/api/metrics/export?format=csv").status_code == 200
    assert client.get("/api/metrics/export?format=json").status_code == 200


def test_settings_roundtrip_and_validation(client):
    original = client.get("/api/settings").json()["settings"]
    updated = client.put(
        "/api/settings",
        json={"confidence_threshold": 0.91, "camera_fps": 4, "theme": "light"},
    )
    assert updated.status_code == 200
    values = updated.json()["settings"]
    assert values["confidence_threshold"] == 0.91
    assert values["camera_fps"] == 4
    assert values["theme"] == "light"
    assert client.put("/api/settings", json={"confidence_threshold": 1.5}).status_code == 422
    restored = client.put(
        "/api/settings",
        json={
            "confidence_threshold": original["confidence_threshold"],
            "camera_fps": original["camera_fps"],
            "theme": original["theme"],
        },
    )
    assert restored.status_code == 200


def test_self_test_is_independent_of_the_announcement_threshold(client):
    original = client.get("/api/settings").json()["settings"]["confidence_threshold"]
    client.put("/api/settings", json={"confidence_threshold": 0.94})
    result = client.get("/api/self-test").json()
    assert result["ok"] is True
    assert result["threshold"] == 0.90
    assert result["configured_threshold"] == 0.94
    client.put("/api/settings", json={"confidence_threshold": original})


def test_voice_navigation_and_self_test(client):
    navigation = client.post(
        "/api/agent", json={"text": "Abre los chats", "source": "hands_free"}
    ).json()
    assert navigation["action"] == "view_chats"
    assert navigation["chat"]["source"] == "hands_free"
    client.delete(f"/api/chats/{navigation['chat']['id']}")

    original_theme = client.get("/api/settings").json()["settings"]["theme"]
    theme = client.post(
        "/api/agent", json={"text": "Tema claro", "source": "hands_free"}
    ).json()
    assert theme["action"] == "theme_light"
    assert theme["settings"]["theme"] == "light"
    client.delete(f"/api/chats/{theme['chat']['id']}")
    client.put("/api/settings", json={"theme": original_theme})

    result = client.get("/api/self-test")
    assert result.status_code == 200
    payload = result.json()
    assert payload["ok"] is True
    assert len(payload["checks"]) >= 7
    assert all("label" in check and "ms" in check for check in payload["checks"])


def test_wallet_multi_and_memory_endpoints(client):
    client.delete("/api/wallet")
    opened = client.post(
        "/api/agent", json={"text": "empecé el día con cien mil pesos", "history": []}
    ).json()
    assert opened["action"] == "wallet_open"
    added = client.post(
        "/api/agent", json={"text": "agrega cincuenta mil a la billetera", "history": []}
    ).json()
    assert added["action"] == "wallet_add"
    summary = client.get("/api/wallet").json()
    assert summary["opening_cash"] == 150_000

    multi = client.post(
        "/api/agent",
        json={"text": "dime la hora y anota cinco mil en pan", "history": []},
    ).json()
    assert multi["action"] == "multi"
    assert "cinco mil" in multi["response"]

    memory = client.post(
        "/api/agent", json={"text": "¿qué me dijiste?", "history": []}
    ).json()
    assert memory["action"] == "memory"
    assert "última respuesta" in memory["response"]
