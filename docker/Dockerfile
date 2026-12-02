# One small image for the lab server, lab clients, collector and dashboard.
# Tag checked on Docker Hub on 2 Dec 2026.
FROM python:3.12.16-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY requirements/ requirements/
ARG PROFILE=light
RUN pip install -r requirements/${PROFILE}.txt
COPY pyproject.toml README.md ./
COPY src/ src/
COPY configs/ configs/
COPY dashboard/ dashboard/
RUN pip install --no-deps -e .
RUN useradd -m fg && chown -R fg /app
USER fg
