import json
import re
from pathlib import Path

import pytest

WEB = Path(__file__).resolve().parents[1] / "src" / "web"
HTML = (WEB / "index.html").read_text(encoding="utf-8")
CSS = (WEB / "styles.css").read_text(encoding="utf-8")
JS = (WEB / "app.js").read_text(encoding="utf-8")


def test_static_references_resolve_to_files():
    refs = set(re.findall(r'"(/static/[^"?#]+)"', HTML))
    assert refs, "index.html should reference the static bundle"
    for ref in refs:
        assert (WEB / ref.removeprefix("/static/")).is_file(), ref


def test_css_urls_resolve_next_to_the_stylesheet():
    for ref in set(re.findall(r'url\("([^"]+)"\)', CSS)):
        if ref.startswith(("data:", "http", "//")):
            continue
        assert (WEB / ref).is_file(), ref


def test_audio_worklet_is_served_from_the_root():
    assert 'new URL("/audio-worklet.js", window.location.origin)' in JS
    assert (WEB / "audio-worklet.js").is_file()


def test_ids_are_unique():
    ids = re.findall(r'\bid="([^"]+)"', HTML)
    duplicates = {value for value in ids if ids.count(value) > 1}
    assert not duplicates, duplicates


def test_no_relative_top_level_assets():
    # Regression: /styles.css or /app.js at the root produced 404s.
    for legacy in ('href="/styles.css"', 'src="/app.js"', 'href="/favicon.svg"'):
        assert legacy not in HTML


def test_shell_has_tabs_views_and_accessible_landmarks():
    assert HTML.count('role="tab"') == 5
    for view in ("now", "chats", "metrics", "settings", "help"):
        assert f'id="view-{view}"' in HTML
        assert f'id="tab-{view}"' in HTML
    assert 'role="tablist"' in HTML
    assert 'aria-live="polite"' in HTML
    assert 'aria-live="assertive"' in HTML
    assert 'id="talk"' in HTML
    assert 'id="talk-wave"' in HTML
    assert 'id="hands-free"' not in HTML
    assert "Mantén presionada" in HTML
    assert "beginTalkHold" in JS
    assert "state.asr.handsFree" not in JS
    assert 'id="agent-log"' in HTML
    assert 'id="chat-list"' in HTML
    assert 'id="metrics-recent"' in HTML
    assert 'id="settings-form"' in HTML
    assert 'id="onboarding"' in HTML


def test_manifest_and_service_worker_are_local_and_valid():
    manifest = json.loads((WEB / "manifest.webmanifest").read_text(encoding="utf-8"))
    assert manifest["start_url"] == "/"
    assert manifest["display"] == "standalone"
    assert manifest["icons"][0]["src"].startswith("/static/")
    assert (WEB / "service-worker.js").is_file()
    assert "acompania-shell" in (WEB / "service-worker.js").read_text(encoding="utf-8")


def test_web_bundle_uses_the_new_local_apis():
    for endpoint in ("/api/chats", "/api/metrics", "/api/settings", "/api/self-test", "/api/diagnostics"):
        assert endpoint in JS
    assert 'navigator.serviceWorker.register("/service-worker.js")' in JS
    assert "onboarding" in JS
    assert "requestSubmit" not in HTML


def test_no_external_network_assets():
    combined = HTML + CSS + JS
    external = re.findall(r"https?://([^\s<>\"')]+)", combined)
    allowed = {"127.0.0.1:8010", "localhost", "127.0.0.1", "www.w3.org"}
    for host in external:
        host = host.split("/")[0].rstrip("<>.,;")
        assert host in allowed, host
