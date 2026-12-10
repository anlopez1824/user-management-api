# User Management API

RESTful API for user management (CRUD), built with **FastAPI**, **SQLAlchemy** and **PostgreSQL / SQLite**, tested with **pytest**, packaged with **Docker** and deployed to **Google Cloud Run** through **Cloud Build**.

- Live API: `<API_URL>`
- Swagger UI: `<API_URL>/docs` · ReDoc: `<API_URL>/redoc` · OpenAPI JSON: `<API_URL>/openapi.json`

## Architecture

```
app/
├── main.py            # FastAPI app, request-logging middleware, error handler, /health
├── config.py          # Settings from environment variables (pydantic-settings)
├── database.py        # SQLAlchemy engine, session and get_db dependency
├── models.py          # ORM model User + UserRole enum
├── schemas.py         # Pydantic request/response models (validation)
├── crud.py            # Data-access layer (queries, uniqueness checks)
├── logging_config.py  # JSON logs for Cloud Logging
└── routers/users.py   # /users endpoints
tests/                 # pytest suite (41 tests, ~94% coverage)
Dockerfile             # multi-stage: base -> test -> runtime
cloudbuild.yaml        # test -> build -> push -> deploy to Cloud Run
```

Design decisions:

- **Layers**: routers only handle HTTP; `crud.py` owns database logic; schemas own validation. This keeps each piece easy to test and change.
- **Database**: SQLAlchemy, so the same code runs on SQLite (local, tests) and PostgreSQL on Cloud SQL (production), selected with `DATABASE_URL`.
- **Validation**: email format, username `3-50` chars `[a-zA-Z0-9_.-]` (stored lowercase), non-blank names, role in `admin|user|guest`, unknown fields rejected.
- **Uniqueness**: `username` and `email` (case-insensitive) are checked before writing, and DB unique constraints catch race conditions; both return `409`.
- **Logging**: one JSON line per log, including every request with method, path, status, latency and `X-Request-ID`. Cloud Logging parses it automatically.
- **Security**: the container runs as a non-root user; unexpected errors return a generic `500` without stack traces.

## User model

| Field | Type | Notes |
|---|---|---|
| id | integer | generated |
| username | string | unique, 3-50 chars, lowercase |
| email | string | unique, valid email |
| first_name | string | required |
| last_name | string | required |
| role | enum | `admin`, `user` (default), `guest` |
| active | boolean | default `true` |
| created_at | datetime | set on create |
| updated_at | datetime | set on create and every update |

## Endpoints

| Method | Path | Description | Success | Errors |
|---|---|---|---|---|
| POST | `/users` | Create a user | 201 + `Location` header | 409, 422 |
| GET | `/users` | List users (`skip`, `limit` 1-100, `role`, `active`) | 200 | 422 |
| GET | `/users/{id}` | Get a user | 200 | 404, 422 |
| PUT | `/users/{id}` | Replace all editable fields | 200 | 404, 409, 422 |
| PATCH | `/users/{id}` | Update only the fields sent | 200 | 404, 409, 422 |
| DELETE | `/users/{id}` | Delete a user | 204 | 404 |
| GET | `/health` | Health check (includes DB) | 200 | 500 |

Errors use `{"detail": "..."}`; validation errors (`422`) use FastAPI's standard list of field errors.

## Example calls

Set the base URL first (`http://localhost:8000` locally or the Cloud Run URL):

```bash
export API=http://localhost:8000
```

**Create**

```bash
curl -X POST $API/users -H "Content-Type: application/json" -d '{
  "username": "jdoe",
  "email": "jdoe@example.com",
  "first_name": "John",
  "last_name": "Doe",
  "role": "admin"
}'
```

```json
{"id": 1, "username": "jdoe", "email": "jdoe@example.com", "first_name": "John", "last_name": "Doe",
 "role": "admin", "active": true, "created_at": "2026-12-10T20:46:23.951240", "updated_at": "2026-12-10T20:46:23.951240"}
```

**List (with pagination and filters)**

```bash
curl "$API/users?skip=0&limit=20&role=admin&active=true"
```

```json
{"total": 1, "skip": 0, "limit": 20, "items": [{"id": 1, "username": "jdoe", "...": "..."}]}
```

**Get one**

```bash
curl $API/users/1
```

**Replace (PUT)**

```bash
curl -X PUT $API/users/1 -H "Content-Type: application/json" -d '{
  "username": "jdoe",
  "email": "john.doe@example.com",
  "first_name": "John",
  "last_name": "Doe",
  "role": "user",
  "active": true
}'
```

**Partial update (PATCH)**

```bash
curl -X PATCH $API/users/1 -H "Content-Type: application/json" -d '{"active": false}'
```

**Delete**

```bash
curl -X DELETE $API/users/1          # 204 No Content
curl $API/users/1                    # 404 {"detail": "User 1 not found"}
```

**Error examples**

```bash
# duplicate username -> 409 {"detail": "A user with this username already exists"}
# invalid email      -> 422 with the field and reason
curl -X POST $API/users -H "Content-Type: application/json" -d '{"username":"x1","email":"bad","first_name":"A","last_name":"B"}'
```

## Run locally

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload                        # http://localhost:8000/docs
```

With Docker:

```bash
docker build --target runtime -t user-api .
docker run -p 8080:8080 user-api                     # http://localhost:8080/docs
```

Configuration (environment variables):

| Variable | Default | Description |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./users.db` | SQLAlchemy URL. Cloud SQL example: `postgresql+psycopg2://USER:PASS@/DB?host=/cloudsql/PROJECT:REGION:INSTANCE` |
| `LOG_LEVEL` | `INFO` | Logging level |

## Tests

```bash
pytest -v --cov=app --cov-report=term-missing
```

Each test runs against a fresh in-memory SQLite database. The suite covers create, read, list (pagination and filters), PUT, PATCH, delete, validation (`422`), not found (`404`), conflicts (`409`), health check, request id header and the OpenAPI document.

## Deployment to GCP

The pipeline in `cloudbuild.yaml`:

1. Builds the `test` stage of the Docker image.
2. Runs the pytest suite inside it (a failure stops the pipeline).
3. Builds the slim `runtime` image.
4. Pushes it to Artifact Registry.
5. Deploys it to Cloud Run.

One-time setup:

```bash
PROJECT_ID=my-project
REGION=us-central1
gcloud config set project $PROJECT_ID
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com \
  sqladmin.googleapis.com secretmanager.googleapis.com
gcloud artifacts repositories create containers --repository-format=docker --location=$REGION

# Cloud Build service account needs to deploy to Cloud Run
PROJECT_NUMBER=$(gcloud projects describe $PROJECT_ID --format='value(projectNumber)')
for ROLE in roles/run.admin roles/iam.serviceAccountUser roles/artifactregistry.writer; do
  gcloud projects add-iam-policy-binding $PROJECT_ID \
    --member=serviceAccount:$PROJECT_NUMBER@cloudbuild.gserviceaccount.com --role=$ROLE
done
```

Optional PostgreSQL (Cloud SQL), recommended for persistent data:

```bash
gcloud sql instances create users-db --database-version=POSTGRES_16 --tier=db-f1-micro --region=$REGION
gcloud sql databases create users --instance=users-db
gcloud sql users create api --instance=users-db --password='CHANGE_ME'
printf 'postgresql+psycopg2://api:CHANGE_ME@/users?host=/cloudsql/%s:%s:users-db' $PROJECT_ID $REGION | \
  gcloud secrets create database-url --data-file=-
# Cloud Run runtime service account needs: roles/cloudsql.client and roles/secretmanager.secretAccessor
```

Deploy:

```bash
# SQLite demo mode (no Cloud SQL)
gcloud builds submit --config cloudbuild.yaml

# With Cloud SQL
gcloud builds submit --config cloudbuild.yaml \
  --substitutions=_CLOUDSQL_INSTANCE=$PROJECT_ID:$REGION:users-db
```

## Deployment evidence (GCP)

The API is deployed on **Google Cloud Run** through the `cloudbuild.yaml` pipeline.

- **Live API:**  https://user-management-api-gvfuzxv5xq-uc.a.run.app/
- **Swagger UI:**  https://user-management-api-gvfuzxv5xq-uc.a.run.app/docs

<img width="812" height="376" alt="image" src="https://github.com/user-attachments/assets/c2f5a778-64f6-4ce5-9dbf-c2083d8fb5a2" />


### 1. Cloud Build pipeline

<img width="510" height="217" alt="image" src="https://github.com/user-attachments/assets/d93f31d2-917b-4afa-bb97-0ded81de6998" />


### 2. Swagger documentation
<img width="813" height="464" alt="image" src="https://github.com/user-attachments/assets/601145ba-1a33-41d4-9d09-a6f8784afb6f" />


<img width="945" height="351" alt="image" src="https://github.com/user-attachments/assets/fdbbd011-fd1e-4a90-a702-e406be276f71" />
