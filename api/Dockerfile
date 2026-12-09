# syntax=docker/dockerfile:1
# Build a partir da raiz do repositório: docker build -f api/Dockerfile .

# ---- estágio 1: dependências num venv isolado ----
FROM python:3.12-slim AS deps
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN python -m venv /opt/venv
COPY requirements-api.txt .
RUN /opt/venv/bin/pip install -r requirements-api.txt

# ---- estágio 2: imagem final enxuta, sem pip nem arquivos de build ----
FROM python:3.12-slim
ENV PATH=/opt/venv/bin:$PATH PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv
COPY --from=deps /opt/venv /opt/venv
COPY alembic.ini .
COPY migrations ./migrations
COPY api ./api
RUN useradd --create-home --uid 10001 appuser
USER appuser
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --retries=5 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health', timeout=2)"
# Migrations antes de subir o servidor; `exec` faz o uvicorn ser o PID 1 e receber os sinais.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn api.main:app --host 0.0.0.0 --port 8000 --proxy-headers"]
