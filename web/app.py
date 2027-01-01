"""EventHub website: renders pages and talks only to the API."""

import hmac
import os
from datetime import datetime
from functools import wraps
from zoneinfo import ZoneInfo

import requests
from flask import Flask, abort, redirect, render_template, request, url_for

API_URL = os.environ.get("API_URL", "http://localhost:5000").rstrip("/")
TIMEZONE = ZoneInfo(os.environ.get("TIMEZONE", "Asia/Jerusalem"))
ADMIN_USER = "admin"
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "")

app = Flask(__name__)


def call_api(method, path, body=None):
    """Call the API. Client errors (4xx) are returned to the caller; a 5xx raises."""
    response = requests.request(method, f"{API_URL}{path}", json=body, timeout=10)
    if response.status_code >= 500:
        response.raise_for_status()
    return response


def get_event_or_404(event_id):
    response = call_api("GET", f"/events/{event_id}")
    if response.status_code == 404:
        abort(404)
    return response.json()


def admin_only(view):
    """Ask for the admin password. With no password configured, nobody gets in."""

    @wraps(view)
    def wrapper(*args, **kwargs):
        login = request.authorization
        allowed = (
            ADMIN_PASSWORD
            and login is not None
            and login.type == "basic"
            and login.username == ADMIN_USER
            and hmac.compare_digest((login.password or "").encode(), ADMIN_PASSWORD.encode())
        )
        if not allowed:
            page = render_template("error.html", message="הדף הזה למנהלים בלבד")
            return page, 401, {"WWW-Authenticate": 'Basic realm="EventHub admin", charset="UTF-8"'}
        return view(*args, **kwargs)

    return wrapper


@app.template_filter("nice_date")
def nice_date(value):
    return datetime.fromisoformat(value).strftime("%d.%m.%Y · %H:%M")


@app.errorhandler(404)
def not_found(_error):
    return render_template("error.html", message="העמוד או האירוע לא נמצאו"), 404


@app.errorhandler(requests.RequestException)
def api_unavailable(error):
    app.logger.error("API request failed: %s", error)
    return render_template("error.html", message="השירות לא זמין כרגע, נסו שוב בעוד רגע"), 503


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/")
def index():
    now = datetime.now(TIMEZONE).strftime("%Y-%m-%dT%H:%M")
    events = [event for event in call_api("GET", "/events").json() if event["date"] >= now]
    return render_template("index.html", events=events)


@app.get("/events/<event_id>")
def event_page(event_id):
    return render_template(
        "event.html",
        event=get_event_or_404(event_id),
        registered=request.args.get("registered") == "1",
        form={},
    )


@app.post("/events/<event_id>")
def register(event_id):
    form = {name: request.form.get(name, "") for name in ("name", "email")}
    response = call_api("POST", f"/events/{event_id}/register", form)
    if response.status_code == 201:
        return redirect(url_for("event_page", event_id=event_id, registered=1))
    if response.status_code == 404:
        abort(404)
    if response.status_code == 409:
        error = "כתובת המייל הזו כבר רשומה לאירוע"
    else:
        error = "הפרטים לא תקינים, בדקו את השם והמייל"
    event = get_event_or_404(event_id)
    return render_template("event.html", event=event, error=error, form=form), response.status_code


@app.get("/admin")
@admin_only
def admin():
    return render_template("admin.html", events=call_api("GET", "/events").json(), form={})


@app.post("/admin")
@admin_only
def create_event():
    form = {
        name: request.form.get(name, "") for name in ("title", "date", "location", "description")
    }
    response = call_api("POST", "/events", form)
    if response.status_code == 201:
        return redirect(url_for("admin"))
    events = call_api("GET", "/events").json()
    error = "הפרטים לא תקינים, בדקו את השדות ונסו שוב"
    return render_template("admin.html", events=events, error=error, form=form), 400


@app.get("/admin/events/<event_id>")
@admin_only
def attendees(event_id):
    event = get_event_or_404(event_id)
    people = call_api("GET", f"/events/{event_id}/attendees").json()
    return render_template("attendees.html", event=event, attendees=people)
