from app.agent import LocalAgent


class FakeResponse:
    def __init__(self, status_code):
        self.status_code = status_code


def test_ping_caches_the_last_result(monkeypatch):
    agent = LocalAgent("http://127.0.0.1:9")
    calls = []

    def fake_get(url, timeout=None):
        calls.append(url)
        return FakeResponse(200)

    monkeypatch.setattr(agent.client, "get", fake_get)
    assert agent.ping() is True
    assert agent.ping() is True
    assert len(calls) == 1


def test_ping_refreshes_after_the_cache_window(monkeypatch):
    agent = LocalAgent("http://127.0.0.1:9")
    responses = [FakeResponse(200), FakeResponse(503)]

    monkeypatch.setattr(agent.client, "get", lambda url, timeout=None: responses.pop(0))
    assert agent.ping(max_age=0) is True
    assert agent.ping(max_age=0) is False
    assert responses == []
