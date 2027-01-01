# Harbor environment image for Nest (#18266 / #09253).
# NOTE: provided for Harbor / containerised runs; NOT executed on the authoring host (no Docker available).
# The authoring host verified everything natively against PostgreSQL 16.10 (see task/docs/repro.md).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONUTF8=1 \
    DJANGO_SETTINGS_MODULE=nest.settings

RUN apt-get update && apt-get install -y --no-install-recommends git postgresql-client && rm -rf /var/lib/apt/lists/*

WORKDIR /workspace
COPY task/initial/requirements.txt task/initial/requirements-dev.txt ./
RUN pip install --no-cache-dir -r requirements-dev.txt
COPY task/initial/ /workspace/
COPY task/TASK.md /workspace/TASK.md

# A PostgreSQL 16 service is expected at NEST_DB_HOST:NEST_DB_PORT (default db:5432 in compose).
ENV NEST_DB_HOST=db \
    NEST_DB_PORT=5432 \
    NEST_DB_USER=postgres \
    NEST_DB_PASSWORD=postgres \
    NEST_DB_NAME=nest

EXPOSE 8000
CMD ["python", "manage.py", "runserver", "0.0.0.0:8000", "--noreload"]
