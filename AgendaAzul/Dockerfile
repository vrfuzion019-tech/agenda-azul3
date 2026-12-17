FROM node:22-slim AS frontend
WORKDIR /src
COPY web/package*.json ./
RUN npm ci --no-fund --no-audit
COPY web/ ./
RUN npm run build

FROM python:3.12-slim AS base
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY server/requirements.lock .
RUN pip install --no-cache-dir -r requirements.lock
RUN useradd -u 10001 --create-home azul && mkdir /vault && chown azul /vault
COPY --chown=azul:azul server/ server/
USER azul

FROM base AS agent
ENV VAULT=/vault
ENTRYPOINT ["python", "-m", "server.agent"]

FROM base AS worker
# Worker de envio programado (managed sessions)
CMD ["python", "-m", "server.agent"]

FROM base AS api
COPY --chown=azul:azul --from=frontend /src/dist web/dist
EXPOSE 8100
CMD ["uvicorn","server.api:app","--host","0.0.0.0","--port","8100","--no-access-log"]
