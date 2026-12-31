import sys
from pathlib import Path

import mongomock
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import create_app  # noqa: E402


@pytest.fixture
def client():
    """API client backed by an in-memory database, fresh for every test."""
    return create_app(mongomock.MongoClient().eventhub).test_client()


@pytest.fixture
def event(client):
    response = client.post(
        "/events",
        json={"title": "DevOps Meetup", "date": "2027-01-17T18:00", "location": "Ramat Gan"},
    )
    return response.get_json()
