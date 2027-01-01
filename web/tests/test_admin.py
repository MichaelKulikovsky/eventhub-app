import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
import app as web  # noqa: E402

ADMIN_PAGES = [("GET", "/admin"), ("POST", "/admin"), ("GET", "/admin/events/1")]
EVENT = {"id": "1", "title": "Meetup", "date": "2099-01-01T18:00", "location": "TLV"}


class FakeResponse:
    def __init__(self, status_code, body):
        self.status_code = status_code
        self.body = body

    def json(self):
        return self.body


@pytest.fixture
def api_calls(monkeypatch):
    """Replace the API with canned answers and record what was called."""
    calls = []

    def fake_call(method, path, body=None):
        calls.append((method, path))
        if method == "POST":
            return FakeResponse(201, EVENT)
        if path.endswith("/attendees"):
            return FakeResponse(200, [{"name": "Dana", "email": "dana@example.com"}])
        return FakeResponse(200, [EVENT] if path == "/events" else EVENT)

    monkeypatch.setattr(web, "call_api", fake_call)
    return calls


@pytest.fixture
def client(api_calls, monkeypatch):
    monkeypatch.setattr(web, "ADMIN_PASSWORD", "correct")
    return web.app.test_client()


@pytest.mark.parametrize("auth", [None, ("admin", "wrong"), ("other", "correct"), ("admin", "")])
@pytest.mark.parametrize(("method", "path"), ADMIN_PAGES)
def test_admin_pages_reject_bad_login(client, api_calls, method, path, auth):
    response = client.open(path, method=method, auth=auth)
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"].startswith("Basic")
    assert api_calls == []


@pytest.mark.parametrize(("method", "path"), ADMIN_PAGES)
def test_admin_is_closed_without_a_configured_password(client, monkeypatch, method, path):
    monkeypatch.setattr(web, "ADMIN_PASSWORD", "")
    assert client.open(path, method=method, auth=("admin", "")).status_code == 401


def test_admin_can_manage_events(client, api_calls):
    login = ("admin", "correct")
    assert client.get("/admin", auth=login).status_code == 200
    assert client.post("/admin", data={"title": "x"}, auth=login).status_code == 302
    assert ("POST", "/events") in api_calls
    assert "dana@example.com" in client.get("/admin/events/1", auth=login).text


def test_public_pages_need_no_login(client):
    for path in ("/health", "/", "/events/1"):
        assert client.get(path).status_code == 200
