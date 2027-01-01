# DispatchGate

A server-side event collector and delivery gateway.

## Features

- Collects events per source, with API keys and rate limiting.
- Delivers events to one or more webhooks with retries, delivery history, and replay.
- Detects traffic anomalies per source and sends alert notifications.
- Dashboard for events, analyses, and alerts.

![Traffic chart with a spike and an outage marked as anomalies](docs/images/analyses.png)

![Event details with three failed delivery attempts and a successful replay](docs/images/event-details.png)

The screenshots show synthetic traffic, analyzed by the trained model.

## Architecture

```mermaid
flowchart LR
    client[Event sources] -->|POST /v1/collect| api[FastAPI]
    dashboard[React dashboard] -->|/v1| api
    api --> db[(PostgreSQL)]
    api -->|rate limits| redis[(Redis)]
    db <--> webhook[Webhook worker]
    db <--> ml[ML worker]
    db <--> notification[Notification worker]
    webhook -->|events| receiver[Webhook receivers]
    notification -->|alerts| receiver
```

- An event and its pending deliveries, one per destination, are saved in one
  transaction. Each destination has its own status and retries.
- PostgreSQL is also the queue. Workers claim rows with `FOR UPDATE SKIP LOCKED`,
  so several can run at once, and a claim expires if its worker stops.
- Redis counts requests per source, so several API processes share one limit. If
  Redis is down, events are still accepted and the limit is skipped.
- Failed deliveries are retried up to three attempts in total, with exponential
  backoff, jitter, and support for `Retry-After`.
- The ML worker scores each minute of a source's traffic. Consecutive anomalies
  extend one alert, which is resolved when traffic returns to normal.

## Run with Docker

Only Docker is needed.

1. Copy `.env.example` to `.env`.
2. Set the two API keys in `.env`, each to a separate `openssl rand -hex 32`.
3. Run `docker compose up --build`.

The dashboard is at `http://127.0.0.1:8080` and asks for the management key.
The API is at `http://127.0.0.1:8000`. The first build also trains the anomaly
model, so it takes longer than later ones.

Webhooks are not sent by default. To deliver events, add a
[destination](#webhook-destinations) and start the `webhooks` profile. Set
`DISPATCHGATE_WEBHOOK_URL` in `.env` to also send alerts:

`docker compose --profile webhooks up --build`

## Development requirements

- Python 3.14
- Poetry 2.4
- Docker, for PostgreSQL and Redis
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

5. Start PostgreSQL and Redis:

   `docker compose -p dispatchgate -f compose.yaml --env-file .env up -d --wait --wait-timeout 120 postgres redis`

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

- `poetry run python -m app.webhook_worker --watch` delivers events.
- `poetry run python -m app.notification_worker <url> --watch` delivers alerts.
- `poetry run python -m ml.worker <model> --watch` analyzes source traffic.

The two delivery workers send one request at a time. Add `--concurrency <n>`, up to
20, to send several at once, so a slow response does not hold up the queue. The
Docker webhook worker uses 10.

Deliveries can arrive more than once and out of order. Use the `Idempotency-Key`
header to recognize repeats.

`GET /v1/events/{event_id}/attempts` lists every recorded delivery attempt,
oldest first for each destination. `replay_generation` increases each time the
event is replayed. A replay only sends to the destinations that failed.

### Webhook destinations

Every new event is delivered to all active destinations. Add one with the
management key:

```bash
curl http://127.0.0.1:8000/v1/destinations -H "X-API-Key: $MANAGEMENT_KEY" \
  -H 'Content-Type: application/json' \
  -d '{"name": "accounting", "url": "https://example.com/events"}'
```

`GET /v1/destinations` lists them. `PATCH /v1/destinations/{name}` changes the
`url` or `is_active`. An inactive destination gets no new events, but deliveries
that are already queued are still sent. Events collected before a destination was
added are not sent to it.

Deliveries created before destinations existed belong to one named `webhook`. Add
a destination with that name to send the ones that are still pending.

### Webhook signatures

Set `DISPATCHGATE_WEBHOOK_SIGNING_SECRET` to sign outgoing requests.
`X-DispatchGate-Signature` is then `sha256=` followed by the hex HMAC-SHA256 of
`<X-DispatchGate-Timestamp>.<raw request body>`.

## Monitoring

`GET /metrics` returns two gauges for Prometheus:

- `dispatchgate_pending_deliveries`: webhook deliveries that are not finished.
- `dispatchgate_oldest_delivery_delay_seconds`: how late the most overdue one is.

Alert on the delay, not on the count. A long queue can be a short burst, but a
growing delay means that the webhook worker has stopped or cannot keep up.

To start Prometheus with the rest of the stack:

`docker compose --profile webhooks --profile monitoring up --build`

Open http://127.0.0.1:9090/alerts. An alert fires when a delivery is more than
five minutes late, or when the metrics cannot be read, for at least one minute.
Alerts are only shown there; no notifications are sent.

Prometheus reads the metrics with the management key from `.env`. The settings
are in [monitoring/](monitoring/).

## Anomaly detection

Train a model on synthetic traffic:

1. `poetry run python -m ml.generate_dataset ml/data/traffic.csv`
2. `poetry run python -m ml.features ml/data/traffic.csv ml/data/features.csv`
3. `poetry run python -m ml.train ml/data/features.csv --model-output ml/models/anomaly_model.pkl`

Model files are pickles, so load only files you created yourself.

On the synthetic test split, the model reaches 89.6% precision and 81.9% recall.
It has not been evaluated on real traffic.

A source is analyzed once it is four hours old. Rate-limited requests count as
traffic. Minutes are skipped while the source averages fewer than 3 events per
minute over the previous four hours.

## Benchmark

`POST /v1/collect` with one API process, median of six runs of 3,000 requests:

| Concurrency | Throughput | p50 | p95 | p99 |
| --- | --- | --- | --- | --- |
| 10 | 649 req/s | 15 ms | 19 ms | 28 ms |
| 50 | 665 req/s | 52 ms | 187 ms | 328 ms |

Every request succeeded. The client, API, PostgreSQL 18, and Redis 8 shared one
laptop (Core i5-12450H, WSL 2), and PostgreSQL wrote to disk with `fsync` on.

Throughput is limited by the CPU of the API process. Keeping database connections
open and using `uvloop` and `httptools` made it about 30% higher.

Counting requests in Redis costs about 17% compared to counting them in the memory
of the API process, but the limit is now shared. With three API processes and a
limit of 100, the old version accepted 300 requests and this one accepts 100. A
counter in PostgreSQL was also tried, and it was slower than Redis.

To repeat it, start Redis and use an empty database, because the events are stored.
Export `DISPATCHGATE_COLLECTION_API_KEY`, then run:

1. `DISPATCHGATE_RATE_LIMIT_REQUESTS=1000000 poetry run uvicorn app.main:app --port 8001`
2. `poetry run python -m benchmarks.collection --requests 3000 --concurrency 10`

On the same laptop, one webhook worker delivered 15 events per second to a receiver
that takes 50 ms to respond, and about 106 per second with `--concurrency 10`.

## Checks

Run `./check.sh` for Poetry validation, Ruff, Pyright, and unit tests.

Integration tests use a separate, disposable database on port 55433:

1. `docker compose -f compose.test.yaml up -d --wait`
2. Apply migrations with the `DISPATCHGATE_DB_*` values from `compose.test.yaml`.
3. `poetry run python -m pytest tests/integration`

After changing a file in `queries`, run `./gensql.sh` to regenerate
`app/async_queries.py`. It needs a migrated database.
