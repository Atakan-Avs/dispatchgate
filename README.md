# DispatchGate

A server-side event collector and delivery gateway.

## Features

- Collects events per source, with API keys and rate limiting.
- Delivers events to a webhook with retries, delivery history, and replay.
- Detects traffic anomalies per source and sends alert notifications.
- Dashboard for events, analyses, and alerts.

## Run with Docker

Only Docker is needed.

1. Copy `.env.example` to `.env`.
2. Set the two API keys in `.env`, each to a separate `openssl rand -hex 32`.
3. Run `docker compose up --build`.

The dashboard is at `http://127.0.0.1:8080` and asks for the management key.
The API is at `http://127.0.0.1:8000`. The first build also trains the anomaly
model, so it takes longer than later ones.

Webhooks are not sent by default. To deliver them, set
`DISPATCHGATE_WEBHOOK_URL` in `.env` and add the `webhooks` profile:

`docker compose --profile webhooks up --build`

## Development requirements

- Python 3.14
- Poetry 2.4
- Docker, for PostgreSQL
- Node.js 24, for the dashboard

## Setup

1. Create the environment with `poetry env use python3.14`.
2. Install dependencies with `poetry install --with ml`.
3. Copy `.env.example` to `.env`.
4. Set two distinct API keys in `.env`:
   - `DISPATCHGATE_COLLECTION_API_KEY`: required for event collection.
   - `DISPATCHGATE_MANAGEMENT_API_KEY`: required for everything else.

   Generate each key independently:

   `poetry run python -c "import secrets; print(secrets.token_urlsafe(32))"`

5. Start PostgreSQL:

   `docker compose -p dispatchgate -f compose.yaml --env-file .env up -d --wait --wait-timeout 120 postgres`

6. Apply migrations with `poetry run alembic upgrade head`.

Keep API keys private and never commit `.env`.

The local database is available at `127.0.0.1:55432`.
Its data is stored in the `dispatchgate_postgres_data` Docker volume.

## Run

Start the API with `poetry run uvicorn app.main:app --reload`.

`GET http://127.0.0.1:8000/health` returns HTTP 200 and `{"status": "ok"}`.
Every other endpoint needs a key in the `X-API-Key` header.
Swagger UI at `/docs` supports it through Authorize.

Start the dashboard from `frontend` with `npm ci` and `npm run dev`.
It asks for the management key.

## Collect events

`POST /v1/collect` accepts the collection key or the key of a source.
Only events sent with a source key are analyzed for anomalies.

Sending the same event again is safe and returns HTTP 204.
Reusing its `event_id` for a different event returns HTTP 409.

## Workers

Each worker runs once by default and keeps running with `--watch`:

- `poetry run python -m app.webhook_worker <url> --watch` delivers events.
- `poetry run python -m app.notification_worker <url> --watch` delivers alerts.
- `poetry run python -m ml.worker <model> --watch` analyzes source traffic.

Deliveries can arrive more than once. Use the `Idempotency-Key` header to
recognize repeats.

`GET /v1/events/{event_id}/attempts` lists every recorded delivery attempt,
oldest first. `replay_generation` increases each time the event is replayed.

### Webhook signatures

Set `DISPATCHGATE_WEBHOOK_SIGNING_SECRET` to sign outgoing requests.
`X-DispatchGate-Signature` is then `sha256=` followed by the hex HMAC-SHA256 of
`<X-DispatchGate-Timestamp>.<raw request body>`.

## Anomaly detection

Train a model on synthetic traffic:

1. `poetry run python -m ml.generate_dataset ml/data/traffic.csv`
2. `poetry run python -m ml.features ml/data/traffic.csv ml/data/features.csv`
3. `poetry run python -m ml.train ml/data/features.csv --model-output ml/models/anomaly_model.pkl`

Model files are pickles, so load only files you created yourself.

A source is analyzed once it is four hours old. Rate-limited requests count as
traffic. Minutes are skipped while the source averages fewer than 3 events per
minute over the previous four hours.

## Checks

Run `./check.sh` for Poetry validation, Ruff, Pyright, and unit tests.

Integration tests use a separate, disposable database on port 55433:

1. `docker compose -f compose.test.yaml up -d --wait`
2. Apply migrations with the `DISPATCHGATE_DB_*` values from `compose.test.yaml`.
3. `poetry run python -m pytest tests/integration`

After changing a file in `queries`, run `./gensql.sh` to regenerate
`app/async_queries.py`. It needs a migrated database.
