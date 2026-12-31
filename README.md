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
.venv/bin/pip install -r api/requirements-dev.txt -r scripts/requirements-dev.txt
.venv/bin/ruff check .
.venv/bin/pytest api
.venv/bin/pytest scripts
```

הבדיקות רצות מול מסד נתונים ו-S3 מדומים, ולא דורשות Docker או חשבון AWS.

## API

| Method | Path | תיאור |
|---|---|---|
| GET | `/health` | בדיקת חיות |
| GET | `/events` | כל האירועים, לפי תאריך |
| POST | `/events` | יצירת אירוע: `title`, `date`, `location`, `description` (לא חובה) |
| GET | `/events/<id>` | אירוע אחד |
| POST | `/events/<id>/register` | הרשמה: `name`, `email` |
| GET | `/events/<id>/attendees` | רשימת הנרשמים |

## CI/CD

ה-pipeline מוגדר ב-[`.github/workflows/ci.yml`](.github/workflows/ci.yml):

| שלב | מתי | מה קורה |
|---|---|---|
| `test` | Pull Request ו-`main` | `ruff`, ואז `pytest` ל-API ולסקריפט הגיבוי |
| `images` | `main` בלבד | בניית שלושת האימג'ים (`api`, `web`, `backup`), תיוג לפי ה-commit SHA ודחיפה ל-ECR |
| `update-gitops` | `main` בלבד | commit בריפו `eventhub-gitops` שמעדכן את התגית. משם ArgoCD מעדכן את האשכול |

כל שלב רץ רק אם הקודם הצליח.

### חיבור ל-AWS

ההתחברות היא ב-OIDC: ‏GitHub מקבל מ-AWS הרשאה זמנית, רק ל-branch ‏`main` של הריפו הזה, ולכן אין מפתח AWS לשמור. כל עוד `AWS_ROLE_ARN` לא מוגדר, הדחיפה ל-ECR ועדכון ה-GitOps מדולגים.

מגדירים ב-Settings → Secrets and variables → Actions:

| שם | סוג | ערך |
|---|---|---|
| `AWS_REGION` | Variable | האזור, למשל `eu-central-1` |
| `ECR_REGISTRY` | Variable | `terraform output -raw ecr_registry` |
| `AWS_ROLE_ARN` | Variable | `terraform output -raw ci_role_arn` (מגדירים אחרון, כי הוא מפעיל את הדחיפה) |
| `GITOPS_DEPLOY_KEY` | Secret | מפתח SSH פרטי עם הרשאת כתיבה לריפו `eventhub-gitops` בלבד |

## גיבוי

[`scripts/backup.py`](scripts/backup.py) מגבה את MongoDB לקובץ דחוס, מעלה אותו ל-S3 עם התאריך בשם, ומשאיר את 7 הגיבויים האחרונים. גיבוי ישן נמחק רק אחרי שהחדש עלה בהצלחה.

| משתנה | ברירת מחדל | תיאור |
|---|---|---|
| `BACKUP_BUCKET` | חובה | שם הדלי |
| `MONGO_URI` | `mongodb://localhost:27017` | כתובת מסד הנתונים |
| `MONGO_DB` | `eventhub` | המסד לגיבוי |
| `BACKUP_KEEP` | `7` | כמה גיבויים לשמור |

שחזור (מחליף את הנתונים הקיימים):

```bash
aws s3 cp s3://<bucket>/<backup-file> backup.archive.gz
mongorestore --uri "<mongo-uri>" --archive=backup.archive.gz --gzip --drop
```

## תשתית ב-AWS

הקוד ב-`infra/terraform` מקים VPC עם subnet ציבורי, שרת EC2 אחד ל-k3s, ריפואי ECR, דלי S3 לגיבויים והרשאות IAM לשרת ול-GitHub Actions.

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
