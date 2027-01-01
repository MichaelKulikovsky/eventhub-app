# EventHub

מערכת הרשמה לאירועים. האתר (`web`) מדבר רק עם ה-API, וה-API (`api`) הוא היחיד שמדבר עם MongoDB.

ריפו ה-GitOps, עם קובצי ה-Kubernetes: [eventhub-gitops](https://github.com/MichaelKulikovsky/eventhub-gitops).

## ארכיטקטורה

```mermaid
flowchart LR
    dev([מפתח]) -->|push ל-main| app[eventhub-app]
    app --> ci[GitHub Actions<br/>בדיקות ובנייה]
    ci -->|image לפי commit SHA| ecr[(ECR)]
    ci -->|commit עם התגית החדשה| gitops[eventhub-gitops]

    user([משתמש]) -->|port 80| ingress
    subgraph aws [AWS]
        ecr
        s3[(S3 גיבויים)]
        subgraph k3s [EC2 עם k3s]
            argo[ArgoCD]
            ingress[Ingress] --> web[web] --> api[api] --> db[(MongoDB)]
            cron[backup CronJob] --> db
        end
    end
    argo -->|קורא כל דקה| gitops
    argo -.->|מעדכן| web & api
    ecr -.->|images| k3s
    cron --> s3
```

Terraform מקים את המשאבים ב-AWS, ‏Ansible מתקין את השרת, ומשם ArgoCD דואג שהאשכול יהיה זהה למה שכתוב בריפו ה-GitOps.

## הרצה מקומית

דרוש Docker עם Compose.

```bash
docker compose up --build
```

האתר עולה בכתובת http://localhost:8080. דף הניהול נמצא ב-`/admin`: המשתמש `admin` והסיסמה `local` (אפשר להחליף עם `ADMIN_PASSWORD`). עצירה: `docker compose down`. הנתונים נשמרים ב-volume.

## בדיקות

```bash
python3 -m venv .venv
.venv/bin/pip install -r api/requirements-dev.txt -r web/requirements-dev.txt -r scripts/requirements-dev.txt
.venv/bin/ruff check .
.venv/bin/pytest api
.venv/bin/pytest web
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
| `test` | Pull Request ו-`main` | `ruff`, ואז `pytest` ל-API, לאתר ולסקריפט הגיבוי |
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

### הקמה מאפס

דרושים: חשבון AWS עם הרשאות מנהל והתראת תקציב, AWS CLI מחובר (`aws configure`), ‏Terraform, ‏Ansible ומפתח SSH.

**1. תשתית**

```bash
cd infra/terraform
cp terraform.tfvars.example terraform.tfvars   # ולעדכן את admin_cidr
terraform init
terraform apply
terraform output -raw ansible_inventory > ../ansible/inventory.ini
```

**2. images ראשונים.** מגדירים ב-GitHub את המשתנים מהטבלה [חיבור ל-AWS](#חיבור-ל-aws), ומריצים מחדש את ה-pipeline האחרון על `main`. הוא דוחף images ל-ECR ומעדכן את ריפו ה-GitOps.

**3. שרת**

```bash
cd ../ansible
ansible-playbook playbook.yml
```

בסוף ArgoCD מושך את ריפו ה-GitOps ומעלה את המערכת. כתובת האתר: `terraform output -raw website_url`.

**4. סיסמאות.** ‏Ansible יוצר סיסמאות אקראיות ושומר אותן רק באשכול, כ-Secret. סיסמת דף הניהול (המשתמש הוא `admin`):

```bash
ssh deploy@<server-ip> 'bash -lc "kubectl -n eventhub get secret eventhub-secrets -o jsonpath={.data.ADMIN_PASSWORD} | base64 -d"'
```

האתר עובד ב-HTTP בלי הצפנה, כי אין לפרויקט דומיין. לכן אין להשתמש בסיסמה הזו במקום אחר. במערכת אמיתית מוסיפים דומיין ותעודת TLS.

### כניסה ל-ArgoCD

הממשק לא פתוח לאינטרנט. מתחברים דרך מנהרת SSH:

```bash
ssh -L 8443:localhost:8443 deploy@<server-ip> 'bash -lc "kubectl -n argocd port-forward svc/argocd-server 8443:443"'
```

ואז נכנסים ל-https://localhost:8443 עם המשתמש `admin`. הסיסמה:

```bash
ssh deploy@<server-ip> 'bash -lc "kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath={.data.password} | base64 -d"'
```

### מחיקה

```bash
cd infra/terraform
terraform destroy
```

הפקודה מוחקת הכול, **כולל הגיבויים ב-S3 והאימג'ים ב-ECR**. אחריה כדאי למחוק ב-GitHub את המשתנה `AWS_ROLE_ARN`, כדי שה-pipeline לא ינסה לדחוף.

### עלות

מחירי המחירון של AWS בפרנקפורט (`eu-central-1`), לפני מע"מ, נכון לדצמבר 2026:

| משאב | מחיר | ליום |
|---|---|---|
| EC2 ‏t3.medium | $0.048 לשעה | $1.15 |
| כתובת IP ציבורית | $0.005 לשעה | $0.12 |
| דיסק gp3 של 30GB | כ-$0.095 ל-GB לחודש | $0.09 |
| ECR | $0.10 ל-GB לחודש | פחות מ-$0.01 |
| S3 | הגיבויים קטנים מאוד | פחות מ-$0.01 |
| **סך הכול** | | **כ-$1.4** |

הפעלה רצופה עולה כ-$42 לחודש, ולכן התשתית קמה לצורך הדמו ונמחקת מיד אחריו. העלות בפועל: _תתעדכן אחרי ההרצה ב-AWS_.

### מה Ansible מתקין

| Role | תפקיד |
|---|---|
| `common` | חבילות בסיס, עדכוני אבטחה אוטומטיים, משתמש `deploy` בלי sudo, וכניסה ב-SSH עם מפתח בלבד |
| `docker` | Docker מהריפו הרשמי, עם הגבלה על גודל הלוגים |
| `k3s` | k3s בגרסה קבועה, ורכיב שמושך אימג'ים מ-ECR בעזרת ה-IAM Role של השרת |
| `argocd` | ArgoCD, ה-Secret עם הסיסמאות, שם דלי הגיבויים, וה-Application שמצביע לריפו ה-GitOps |

הרצה שנייה של ה-playbook לא משנה כלום (`changed=0`). אין role ל-Jenkins, כי ה-CI רץ ב-GitHub Actions.

בדיקת האשכול מהמחשב שלך:

```bash
ssh deploy@<server-ip> -t 'bash -lc "kubectl get nodes"'
```
