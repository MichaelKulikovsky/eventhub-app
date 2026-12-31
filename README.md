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

## תשתית ב-AWS

הקוד ב-`infra/terraform` מקים VPC עם subnet ציבורי, שרת EC2 אחד ל-k3s, ריפואי ECR, דלי S3 לגיבויים והרשאות IAM לשרת.

### פורטים פתוחים

| פורט | פתוח ל | למה |
|---|---|---|
| 80 | כולם | האתר, דרך ה-Ingress |
| 22 | כתובת המנהל בלבד (`admin_cidr`) | Ansible וניהול השרת ב-SSH |

כל שאר הפורטים סגורים מבחוץ, כולל MongoDB (27017), ה-API (5000) וה-API של Kubernetes (6443). התעבורה היוצאת פתוחה, כי השרת מוריד חבילות ואימג'ים ופונה ל-GitHub ול-AWS.

### בדיקה בלי חשבון AWS

```bash
cd infra/terraform
terraform init
terraform fmt -check
terraform validate
terraform test
```

`terraform test` רץ מול ספק AWS מדומה, בלי הרשאות ובלי עלות.

### הקמה ומחיקה

```bash
cd infra/terraform
cp terraform.tfvars.example terraform.tfvars   # ולעדכן את admin_cidr
terraform init
terraform apply
terraform output -raw ansible_inventory > ../ansible/inventory.ini
cd ../ansible
ansible-playbook playbook.yml
```

מחיקה: `terraform destroy`. היא מוחקת הכול, **כולל הגיבויים ב-S3 והאימג'ים ב-ECR**.

### מה Ansible מתקין

| Role | תפקיד |
|---|---|
| `common` | חבילות בסיס, עדכוני אבטחה אוטומטיים, משתמש `deploy` בלי sudo, וכניסה ב-SSH עם מפתח בלבד |
| `docker` | Docker מהריפו הרשמי, עם הגבלה על גודל הלוגים |
| `k3s` | k3s בגרסה קבועה, ורכיב שמושך אימג'ים מ-ECR בעזרת ה-IAM Role של השרת |

הרצה שנייה של ה-playbook לא משנה כלום (`changed=0`). אין role ל-Jenkins, כי ה-CI רץ ב-GitHub Actions.

בדיקת האשכול מהמחשב שלך:

```bash
ssh deploy@<server-ip> -t 'bash -lc "kubectl get nodes"'
```
