from app.agent import LocalAgent
from app.tools import system_time


def test_money_routes_are_immediate_and_extract_amount():
    agent = LocalAgent("http://127.0.0.1:1")
    decision = agent.decide("¿Qué billete tengo en la mano?", [])
    assert decision.action == "inspect_money"
    assert decision.arguments["expected_amount_text"] == ""
    decision = agent.decide("¿Este billete es de veinte mil pesos?", [])
    assert decision.action == "inspect_money"
    assert decision.arguments["expected_amount_text"] == "veinte mil pesos"


def test_amount_comparison_extracts_each_denomination():
    agent = LocalAgent("http://127.0.0.1:1")
    for words in ("mil", "dos mil", "cinco mil", "diez mil", "veinte mil", "cincuenta mil", "cien mil"):
        decision = agent.decide(f"¿Este billete es de {words} pesos?", [])
        assert decision.arguments["expected_amount_text"] == f"{words} pesos"


def test_ocr_repeat_and_stop_routes():
    agent = LocalAgent("http://127.0.0.1:1")
    assert agent.decide("Lee el documento", []).action == "read_text"
    assert agent.decide("Repite, por favor", []).action == "repeat_last"
    assert agent.decide("Detén el audio", []).action == "stop_audio"


def test_counting_and_change_routes_survive_asr_noise():
    agent = LocalAgent("http://127.0.0.1:1")
    assert agent.decide("Empieza a contar", []).action == "count_start"
    assert agent.decide("Cuenta este billete", []).action == "count_add"
    assert agent.decide("¿Cuánto llevo?", []).action == "count_total"
    assert agent.decide("Deshaz el último", []).action == "ledger_undo"
    decision = agent.decide("pare con cincuenta mil iba de treinta y dos", [])
    assert decision.action == "calc_change"
    assert decision.arguments == {"paid": 50_000, "price": 32_000}
    decision = agent.decide("pared con cincuenta mínima de treinta y dos", [])
    assert decision.arguments == {"paid": 50_000, "price": 32_000}
    decision = agent.decide("pagué con 50 y vale 32", [])
    assert decision.arguments == {"paid": 50_000, "price": 32_000}


def test_absolute_reminder_and_time_routes():
    agent = LocalAgent("http://127.0.0.1:1")
    reminder = agent.decide("Configura un recordatorio para tomar agua a las 4 y media de la mañana", [])
    assert reminder.action == "reminder_set"
    assert reminder.arguments["kind"] == "recordatorio"
    assert reminder.arguments["text"] == "tomar agua"
    assert isinstance(reminder.arguments["due_at"], float)

    alarm = agent.decide("Pon una alarma a las cinco de la tarde para llamar a mamá", [])
    assert alarm.action == "reminder_set"
    assert alarm.arguments["kind"] == "alarma"
    assert "llamar" in alarm.arguments["text"]

    timer = agent.decide("Programa un temporizador de 10 minutos", [])
    assert timer.action == "reminder_set"
    assert timer.arguments["kind"] == "temporizador"

    assert agent.decide("¿A qué hora es?", []).action == "time"
    assert agent.decide("¿A qué hora es el recordatorio?", []).action == "reminder_list"
    assert agent.decide("¿Cuánto falta para las 5 de la tarde?", []).action == "time_until"
    assert agent.decide("Cancela el recordatorio de tomar agua", []).action == "reminder_cancel"
    assert agent.decide("Borra el último recordatorio", []).action == "reminder_cancel_last"


def test_camera_control_routes_do_not_collide_with_stop_audio():
    agent = LocalAgent("http://127.0.0.1:1")
    assert agent.decide("Abre la cámara", []).action == "camera_start"
    assert agent.decide("Detén la cámara", []).action == "camera_stop"
    assert agent.decide("Detén el audio", []).action == "stop_audio"
    assert agent.decide("Activa manos libres", []).action == "hands_free_start"
    assert agent.decide("Desactiva manos libres", []).action == "hands_free_stop"


def test_percent_and_arithmetic_routes():
    agent = LocalAgent("http://127.0.0.1:1")
    percent = agent.decide("¿Cuánto es el 10 por ciento de 50 mil?", [])
    assert percent.action == "calc_percent"
    assert percent.arguments == {"rate": 10, "base": 50_000}
    product = agent.decide("¿Cuánto es 20 mil por 3?", [])
    assert product.arguments == {"left": 20_000, "right": 3, "operator": "mul"}
    share = agent.decide("50 mil entre 2", [])
    assert share.arguments == {"left": 50_000, "right": 2, "operator": "div"}
    half = agent.decide("La mitad de 50 mil", [])
    assert half.arguments == {"left": 50_000, "right": 0.5, "operator": "mul"}


def test_general_chat_fails_closed_without_llm():
    agent = LocalAgent("http://127.0.0.1:1")
    decision = agent.decide("Cuéntame algo sobre Bogotá", [])
    assert decision.action == "none"
    assert decision.fallback is True
    assert "billete" in decision.content

    unsupported = agent.decide("Pon música", [])
    assert unsupported.fallback is False
    assert "recordatorios" in unsupported.content


def test_navigation_and_settings_routes():
    agent = LocalAgent("http://127.0.0.1:1")
    assert agent.decide("Abre los chats", []).action == "view_chats"
    assert agent.decide("Abre las métricas", []).action == "view_metrics"
    assert agent.decide("Abre los ajustes", []).action == "view_settings"
    assert agent.decide("Abre la ayuda", []).action == "view_help"
    assert agent.decide("Vuelve al inicio", []).action == "view_now"
    assert agent.decide("Lee la pantalla", []).action == "read_view"
    assert agent.decide("Estado del sistema", []).action == "system_status"
    assert agent.decide("¿Qué modelos están listos?", []).action == "system_status"
    assert agent.decide("Autodiagnóstico", []).action == "self_test"
    assert agent.decide("Abre la guía", []).action == "open_onboarding"
    assert agent.decide("Pon el umbral en 95 por ciento", []).action == "threshold_set"
    assert agent.decide("Pon el umbral en noventa", []).arguments == {"value": 90}
    assert agent.decide("Sube el umbral", []).arguments == {"delta": 0.05}
    assert agent.decide("Baja el umbral", []).arguments == {"delta": -0.05}
    assert agent.decide("Desactiva los anuncios", []).action == "announce_off"
    assert agent.decide("Activa la voz de la interfaz", []).action == "interface_voice_on"
    assert agent.decide("Modo bajo consumo", []).action == "low_power_on"
    assert agent.decide("Recuerda el contexto", []).action == "context_on"
    assert agent.decide("Olvida el contexto", []).action == "context_off"
    assert agent.decide("Aumenta el texto", []).action == "text_large"
    assert agent.decide("Texto normal", []).action == "text_normal"
    assert agent.decide("Tema claro", []).action == "theme_light"
    assert agent.decide("Modo oscuro", []).action == "theme_dark"


def test_system_time_tool_and_llm_fallback():
    tool = system_time()
    assert tool["name"] == "system_time"
    assert tool["iso"]
    assert "Son" in tool["spoken"] or "Es" in tool["spoken"]
    agent = LocalAgent("http://127.0.0.1:1")
    fallback = agent.phrase_time("¿Qué hora es?", tool, "time")
    assert fallback == tool["spoken"]


def test_count_stop_classifier_falls_back_without_llm():
    agent = LocalAgent("http://127.0.0.1:1")
    assert agent.should_stop_counting("termina de contar", 2, 30_000) is None


def test_count_intent_classifier_handles_variants():
    agent = LocalAgent("http://127.0.0.1:1")
    for text in (
        "terminada de contar",
        "termine el conteo",
        "ya terminé",
        "suficiente",
        "ya está",
        "hasta aquí",
        "deja de contar",
        "listo",
    ):
        assert agent.classify_count_intent(text) == "stop", text
    for text in (
        "sigue contando",
        "no termines",
        "cuenta el siguiente",
        "un momento",
        "otro billete",
    ):
        assert agent.classify_count_intent(text) == "continue", text
    for text in ("¿cuánto llevo?", "¿qué billete es este?", "veinte mil"):
        assert agent.classify_count_intent(text) is None, text
