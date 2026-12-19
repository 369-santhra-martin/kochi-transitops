FROM node:24-alpine AS ui
WORKDIR /ui
COPY frontend/package*.json ./
RUN --mount=type=secret,id=ca,target=/run/secrets/ca.pem if [ -f /run/secrets/ca.pem ]; then export NODE_EXTRA_CA_CERTS=/run/secrets/ca.pem; fi; npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 TRANSIT_DB=/data/lagoon.db
COPY requirements.txt ./
RUN --mount=type=secret,id=ca,target=/run/secrets/ca.pem if [ -f /run/secrets/ca.pem ]; then export PIP_CERT=/run/secrets/ca.pem; fi; pip install --no-cache-dir -r requirements.txt && useradd -u 10001 -m lagoon && mkdir /data && chown lagoon /data
COPY --chown=lagoon *.py ./
COPY --chown=lagoon agents/ agents/
COPY --chown=lagoon pipelines/ pipelines/
COPY --chown=lagoon backend/ backend/
COPY --from=ui --chown=lagoon /ui/dist/ frontend/dist/
USER lagoon
EXPOSE 8080
CMD ["python","-m","uvicorn","backend.api:app","--host","0.0.0.0","--port","8080","--no-access-log"]
