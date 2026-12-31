import pytest
from app import create_app
from pymongo.errors import ServerSelectionTimeoutError

MISSING_ID = "0123456789abcdef01234567"
DANA = {"name": "Dana", "email": "dana@example.com"}


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.get_json() == {"status": "ok"}


def test_events_empty_at_start(client):
    response = client.get("/events")
    assert response.status_code == 200
    assert response.get_json() == []


def test_create_event(client):
    response = client.post(
        "/events",
        json={
            "title": "  סדנת Docker ",
            "date": "2027-02-01T09:30",
            "location": "תל אביב",
            "description": "למתחילים",
        },
    )
    assert response.status_code == 201
    created = response.get_json()
    assert created.pop("id")
    assert created == {
        "title": "סדנת Docker",
        "date": "2027-02-01T09:30",
        "location": "תל אביב",
        "description": "למתחילים",
    }


@pytest.mark.parametrize(
    "change",
    [
        {"title": ""},
        {"title": "   "},
        {"title": 5},
        {"title": "x" * 121},
        {"location": ""},
        {"date": ""},
        {"date": "tomorrow"},
        {"date": "2027-02-01T09:30+02:00"},
    ],
)
def test_create_event_rejects_bad_fields(client, change):
    body = {"title": "A", "date": "2027-02-01T09:30", "location": "B", **change}
    assert client.post("/events", json=body).status_code == 400
    assert client.get("/events").get_json() == []


@pytest.mark.parametrize("body", ["not json", "[]", "null"])
def test_create_event_rejects_bad_body(client, body):
    response = client.post("/events", data=body, content_type="application/json")
    assert response.status_code == 400


def test_events_sorted_by_date(client):
    for title, date in [("late", "2027-03-01T10:00"), ("early", "2027-01-01T10:00")]:
        client.post("/events", json={"title": title, "date": date, "location": "x"})
    assert [e["title"] for e in client.get("/events").get_json()] == ["early", "late"]


def test_get_event(client, event):
    response = client.get(f"/events/{event['id']}")
    assert response.status_code == 200
    assert response.get_json() == event


def test_register_and_list_attendees(client, event):
    response = client.post(f"/events/{event['id']}/register", json=DANA)
    assert response.status_code == 201
    response = client.get(f"/events/{event['id']}/attendees")
    assert response.status_code == 200
    assert response.get_json() == [DANA]


def test_register_twice_is_rejected(client, event):
    url = f"/events/{event['id']}/register"
    assert client.post(url, json=DANA).status_code == 201
    assert client.post(url, json={**DANA, "email": "DANA@example.com"}).status_code == 409
    assert len(client.get(f"/events/{event['id']}/attendees").get_json()) == 1


def test_attendees_belong_to_one_event(client, event):
    other = client.post(
        "/events", json={"title": "Other", "date": "2027-02-01T10:00", "location": "x"}
    ).get_json()
    client.post(f"/events/{event['id']}/register", json=DANA)
    assert client.get(f"/events/{other['id']}/attendees").get_json() == []
    assert client.post(f"/events/{other['id']}/register", json=DANA).status_code == 201


@pytest.mark.parametrize("change", [{"name": ""}, {"email": ""}, {"email": "not-an-email"}])
def test_register_rejects_bad_fields(client, event, change):
    response = client.post(f"/events/{event['id']}/register", json={**DANA, **change})
    assert response.status_code == 400


@pytest.mark.parametrize("event_id", [MISSING_ID, "bad-id"])
def test_unknown_event(client, event_id):
    assert client.get(f"/events/{event_id}").status_code == 404
    assert client.get(f"/events/{event_id}/attendees").status_code == 404
    assert client.post(f"/events/{event_id}/register", json=DANA).status_code == 404


def test_database_down_returns_503_but_health_stays_ok():
    class DownCollection:
        def find(self):
            raise ServerSelectionTimeoutError("down")

    class DownDb:
        events = DownCollection()

    client = create_app(DownDb()).test_client()
    assert client.get("/events").status_code == 503
    assert client.get("/health").status_code == 200
