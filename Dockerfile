FROM python:3.14-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

FROM base AS dependencies
RUN pip install --no-cache-dir poetry==2.4.1
COPY pyproject.toml poetry.lock poetry.toml ./
RUN poetry install --only main --no-interaction --no-cache

# The model is trained here, so the image never loads a pickle from elsewhere.
FROM dependencies AS model
RUN poetry install --only main,ml --no-interaction --no-cache
COPY ml ml
RUN .venv/bin/python -m ml.generate_dataset /tmp/traffic.csv \
    && .venv/bin/python -m ml.features /tmp/traffic.csv /tmp/features.csv \
    && .venv/bin/python -m ml.train /tmp/features.csv --model-output /model/anomaly_model.pkl \
    && rm /tmp/traffic.csv /tmp/features.csv

FROM base AS runtime
RUN useradd --system --no-create-home dispatchgate
ENV PATH="/app/.venv/bin:$PATH"

FROM runtime AS ml
COPY --from=model /app/.venv .venv
COPY --from=model /model /model
COPY app app
COPY ml ml
USER dispatchgate
CMD ["python", "-m", "ml.worker", "/model/anomaly_model.pkl", "--watch"]

FROM runtime AS app
COPY --from=dependencies /app/.venv .venv
COPY alembic.ini ./
COPY migrations migrations
COPY app app
USER dispatchgate
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
