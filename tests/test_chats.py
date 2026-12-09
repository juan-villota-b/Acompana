import json

from app.chats import ChatStore


def test_every_call_is_its_own_chat(tmp_path):
    store = ChatStore(tmp_path / "chats.json")
    first = store.create("¿Qué hora es?", "Son las dos.", action="time", source="voice")
    second = store.create("¿Qué billete tengo?", "Veinte mil.", action="inspect_money", source="hands_free")
    assert first.id != second.id
    assert len(store.list()) == 2
    assert store.list()[0]["id"] == second.id
    assert store.list()[0]["source"] == "hands_free"
    assert store.get(first.id)["messages"][0]["content"] == "¿Qué hora es?"


def test_continue_appends_and_keeps_metadata(tmp_path):
    store = ChatStore(tmp_path / "chats.json")
    chat = store.create("¿Qué hora es?", "Son las dos.", action="time", source="voice")
    same = store.append(chat.id, "¿Y la fecha?", "Hoy es martes.", action="time", source="text")
    assert same.id == chat.id
    assert len(same.messages) == 4
    loaded = store.get(chat.id)
    assert [message["role"] for message in loaded["messages"]] == [
        "user",
        "assistant",
        "user",
        "assistant",
    ]
    assert loaded["message_count"] == 4


def test_search_delete_and_clear(tmp_path):
    store = ChatStore(tmp_path / "chats.json")
    one = store.create("Busca el taxi", "Anotado.", action="expense_add")
    store.create("Pon una alarma", "Listo.", action="reminder_set")
    assert len(store.list(query="taxi")) == 1
    assert store.list(query="taxi")[0]["id"] == one.id
    assert store.delete(one.id) is True
    assert store.delete(one.id) is False
    assert store.clear() == 1
    assert store.list() == []


def test_exports_and_persistence(tmp_path):
    path = tmp_path / "chats.json"
    store = ChatStore(path)
    store.create("Pregunta", "Respuesta", action="help", source="text", meta={"latency_ms": 12.5})
    reloaded = ChatStore(path)
    assert reloaded.stats()["total"] == 1
    assert "Pregunta" in reloaded.export_markdown()
    assert "Respuesta" in reloaded.export_json()
    assert "latency_ms" in reloaded.export_csv()
    assert json.loads(reloaded.export_json())["chats"][0]["title"] == "Pregunta"


def test_text_is_bounded_and_whitespace_is_collapsed(tmp_path):
    store = ChatStore(tmp_path / "chats.json")
    chat = store.create("  hola \n mundo  ", " respuesta\n larga ", action="x" * 200)
    assert chat.title == "hola mundo"
    assert chat.messages[0]["content"] == "hola mundo"
    assert chat.action == "x" * 60
