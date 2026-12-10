from app.nlu.router import IntentRouter, features, normalize


def test_router_matches_android_features():
    assert normalize("¿Qué HORA es?") == "que hora es"
    assert "w:que" in features("¿Qué hora es?")
    assert any(len(item) == 3 for item in features("hola") if not item.startswith("w:"))


def test_router_selects_mobile_tools():
    router = IntentRouter("app/nlu/intent_model.json")
    assert router.route("¿Qué hora es?").tool == "time_now"
    assert router.route("gasté doce mil en taxi").tool == "expense_add"
    assert router.route("recuérdame tomar agua en diez minutos").tool == "reminder"
    assert router.route("prende la linterna").tool == "torch"
    assert router.route("dame dos noticias").tool == "news"
    decision = router.route("cuéntame algo de Bogotá")
    assert decision is not None
    assert decision.label in {"chat", "unknown"} or decision.tool == "chat"
