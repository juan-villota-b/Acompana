from app.ledger import ExpenseStore
from app.wallet import WalletStore


def test_wallet_open_add_spend_history_and_reset(tmp_path):
    expenses = ExpenseStore(tmp_path / "expenses.json")
    wallet = WalletStore(tmp_path / "wallet.json")

    opened = wallet.open_cash(100_000, now=1_800_000_000)
    assert opened["opening_cash"] == 100_000
    added = wallet.add_cash(50_000, now=1_800_000_100)
    assert added["opening_cash"] == 150_000

    expenses.add(15_000, "taxi", now=1_800_000_200)
    summary = wallet.summary(expenses, now=1_800_000_300)
    assert summary["spent"] == 15_000
    assert summary["remaining"] == 135_000
    assert summary["purchases"] == 1

    history = wallet.history()
    assert [item["kind"] for item in history] == ["open", "add"]
    reloaded = WalletStore(tmp_path / "wallet.json")
    assert len(reloaded.history()) == 2

    reset = wallet.reset(now=1_800_000_400)
    assert reset["opening_cash"] == 0
    assert wallet.history()[-1]["kind"] == "reset"
