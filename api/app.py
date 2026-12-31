"""EventHub API: the only service that talks to the database."""

import os
import re
from datetime import datetime

from bson import ObjectId
from flask import Flask, jsonify, request
from pymongo import MongoClient
from pymongo.errors import DuplicateKeyError, PyMongoError
from werkzeug.exceptions import HTTPException

EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
MAX_LENGTH = {"title": 120, "location": 120, "description": 2000, "name": 80, "email": 254}


class ValidationError(Exception):
    """The request body is missing a field or holds a bad value."""


def read_fields(required, optional=()):
    """Return the trimmed text fields of the JSON body, or raise ValidationError."""
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        raise ValidationError("Request body must be a JSON object")

    fields = {}
    for name in (*required, *optional):
        value = body.get(name, "")
        if not isinstance(value, str):
            raise ValidationError(f"{name} must be text")
        value = value.strip()
        if name in required and not value:
            raise ValidationError(f"{name} is required")
        if len(value) > MAX_LENGTH.get(name, 50):
            raise ValidationError(f"{name} is too long")
        fields[name] = value
    return fields


def parse_date(value):
    """Normalize to local time as YYYY-MM-DDTHH:MM, which also sorts correctly as text."""
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        parsed = None
    if parsed is None or parsed.tzinfo is not None:
        raise ValidationError("date must look like 2027-01-17T18:00")
    return parsed.strftime("%Y-%m-%dT%H:%M")


def serialize_event(event):
    return {
        "id": str(event["_id"]),
        "title": event["title"],
        "date": event["date"],
        "location": event["location"],
        "description": event["description"],
    }


def create_app(db=None):
    app = Flask(__name__)
    app.json.ensure_ascii = False

    if db is None:
        client = MongoClient(
            os.environ.get("MONGO_URI", "mongodb://localhost:27017"),
            serverSelectionTimeoutMS=3000,
        )
        db = client[os.environ.get("MONGO_DB", "eventhub")]

    def find_event(event_id):
        if not ObjectId.is_valid(event_id):
            return None
        return db.events.find_one({"_id": ObjectId(event_id)})

    @app.errorhandler(ValidationError)
    def handle_validation_error(error):
        return jsonify(error=str(error)), 400

    @app.errorhandler(HTTPException)
    def handle_http_error(error):
        return jsonify(error=error.description), error.code

    @app.errorhandler(PyMongoError)
    def handle_db_error(error):
        app.logger.error("Database error: %s", error)
        return jsonify(error="Database is unavailable"), 503

    @app.get("/health")
    def health():
        # Deliberately does not touch the database: a database outage
        # must not make Kubernetes restart healthy API pods.
        return jsonify(status="ok")

    @app.get("/events")
    def list_events():
        return jsonify([serialize_event(event) for event in db.events.find().sort("date", 1)])

    @app.post("/events")
    def create_event():
        event = read_fields(required=("title", "date", "location"), optional=("description",))
        event["date"] = parse_date(event["date"])
        event["_id"] = db.events.insert_one(event).inserted_id
        return jsonify(serialize_event(event)), 201

    @app.get("/events/<event_id>")
    def get_event(event_id):
        event = find_event(event_id)
        if event is None:
            return jsonify(error="Event not found"), 404
        return jsonify(serialize_event(event))

    @app.post("/events/<event_id>/register")
    def register(event_id):
        event = find_event(event_id)
        if event is None:
            return jsonify(error="Event not found"), 404

        attendee = read_fields(required=("name", "email"))
        attendee["email"] = attendee["email"].lower()
        if not EMAIL_RE.fullmatch(attendee["email"]):
            raise ValidationError("email is not valid")

        # The unique index, not a prior lookup, is what stops double registration:
        # two simultaneous requests cannot both succeed. Creating it again is a no-op.
        db.attendees.create_index([("event_id", 1), ("email", 1)], unique=True)
        try:
            db.attendees.insert_one({"event_id": event["_id"], **attendee})
        except DuplicateKeyError:
            return jsonify(error="This email is already registered"), 409
        return jsonify(attendee), 201

    @app.get("/events/<event_id>/attendees")
    def list_attendees(event_id):
        event = find_event(event_id)
        if event is None:
            return jsonify(error="Event not found"), 404
        attendees = db.attendees.find({"event_id": event["_id"]}).sort("_id", 1)
        return jsonify([{"name": a["name"], "email": a["email"]} for a in attendees])

    return app
