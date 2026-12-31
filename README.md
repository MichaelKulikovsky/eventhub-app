# EventHub

מערכת הרשמה לאירועים. האתר (`web`) מדבר רק עם ה-API, וה-API (`api`) הוא היחיד שמדבר עם MongoDB.

## הרצה מקומית

דרוש Docker עם Compose.

```bash
docker compose up --build
```

האתר עולה בכתובת http://localhost:8080. עצירה: `docker compose down`. הנתונים נשמרים ב-volume.

## בדיקות

```bash
python3 -m venv .venv
.venv/bin/pip install -r api/requirements-dev.txt
.venv/bin/ruff check .
.venv/bin/pytest api
```

הבדיקות רצות מול מסד נתונים בזיכרון ולא דורשות Docker.

## API

| Method | Path | תיאור |
|---|---|---|
| GET | `/health` | בדיקת חיות |
| GET | `/events` | כל האירועים, לפי תאריך |
| POST | `/events` | יצירת אירוע: `title`, `date`, `location`, `description` (לא חובה) |
| GET | `/events/<id>` | אירוע אחד |
| POST | `/events/<id>/register` | הרשמה: `name`, `email` |
| GET | `/events/<id>/attendees` | רשימת הנרשמים |
