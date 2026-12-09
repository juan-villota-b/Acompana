from app.ledger import CountLedger, ExpenseStore, ReminderStore


def test_counts_one_bill_per_presentation():
    ledger = CountLedger()
    ledger.start()
    first = ledger.observe([20_000], now=100.0)
    assert first.added == 20_000
    assert first.total == 20_000
    assert first.count == 1

    same = ledger.observe([20_000], now=100.4)
    assert same.added is None
    assert same.count == 1


def test_counts_again_after_the_bill_leaves():
    ledger = CountLedger()
    ledger.start()
    ledger.observe([20_000], now=100.0)
    ledger.observe([], now=101.2)
    again = ledger.observe([20_000], now=102.0)
    assert again.added == 20_000
    assert again.total == 40_000


def test_counts_a_different_bill_without_leaving():
    ledger = CountLedger()
    ledger.start()
    ledger.observe([20_000], now=100.0)
    change = ledger.observe([5_000], now=101.5)
    assert change.added == 5_000
    assert change.total == 25_000
    assert change.by_denomination == {5_000: 1, 20_000: 1}


def test_multiple_bills_are_not_counted():
    ledger = CountLedger()
    ledger.start()
    result = ledger.observe([5_000, 20_000], now=100.0)
    assert result.added is None
    assert result.count == 0


def test_undo_reset_and_persistence(tmp_path):
    path = tmp_path / "ledger.json"
    ledger = CountLedger(path)
    ledger.start()
    ledger.observe([10_000], now=100.0)
    ledger.observe([], now=401.0)
    ledger.observe([10_000], now=402.0)
    assert ledger.snapshot().total == 20_000

    reloaded = CountLedger(path)
    assert reloaded.snapshot().total == 20_000

    undo = reloaded.undo()
    assert undo.total == 10_000
    reset = reloaded.reset()
    assert reset.total == 0
    assert reset.count == 0


def test_reminders_due_once(tmp_path):
    store = ReminderStore(tmp_path / "reminders.json")
    store.add("tomar agua", 60, now=1_000.0)
    assert store.pending()[0].text == "tomar agua"
    assert store.due(now=1_030.0) == []
    ready = store.due(now=1_061.0)
    assert [item.text for item in ready] == ["tomar agua"]
    assert store.due(now=1_062.0) == []


def test_reminders_persist(tmp_path):
    path = tmp_path / "reminders.json"
    store = ReminderStore(path)
    store.add("llamar", 120, now=1_000.0)
    reloaded = ReminderStore(path)
    assert [item.text for item in reloaded.pending()] == ["llamar"]
    assert reloaded.clear() == 1
    assert reloaded.pending() == []


def test_reminder_kinds_reschedule_and_cancel():
    store = ReminderStore()
    store.add_at("tomar agua", 1_000, kind="recordatorio")
    store.add_at("llamar", 1_000, kind="alarma")
    moved = store.reschedule_matching("", 2_000, kind="alarma")
    assert len(moved) == 1 and moved[0].kind == "alarma"
    assert moved[0].due_at == 2_000
    removed = store.cancel_matching("agua")
    assert [item.text for item in removed] == ["tomar agua"]
    assert [item.text for item in store.pending()] == ["llamar"]


def test_expenses_today_and_persistence(tmp_path):
    path = tmp_path / "expenses.json"
    store = ExpenseStore(path)
    store.add(20_000, "taxi", now=1_000.0)
    store.add(15_000, "almuerzo", now=1_100.0)
    assert [item.concept for item in store.today(now=1_200.0)] == ["taxi", "almuerzo"]
    reloaded = ExpenseStore(path)
    assert sum(item.amount for item in reloaded.today(now=1_200.0)) == 35_000
    assert reloaded.clear() == 2
    assert reloaded.today(now=1_200.0) == []


def test_equal_bills_count_after_a_short_absence():
    ledger = CountLedger()
    ledger.start()
    ledger.observe([20_000], now=100.0)
    ledger.observe([], now=100.7)
    again = ledger.observe([20_000], now=101.2)
    assert again.added == 20_000
    assert again.total == 40_000
    assert again.count == 2


def test_manual_count_accepts_the_same_bill_twice():
    ledger = CountLedger()
    ledger.start()
    ledger.observe([10_000], now=100.0)
    first = ledger.add_manual(10_000)
    assert first.added == 10_000
    assert first.total == 20_000
    second = ledger.add_manual(10_000)
    assert second.total == 30_000
    assert second.by_denomination == {10_000: 3}
    ledger.stop()
    assert ledger.add_manual(10_000).added is None
