# syntax=docker/dockerfile:1
# Build a partir da raiz do repositório: docker build -f rpa/Dockerfile .
# O navegador NÃO fica nesta imagem: o robô usa o Selenium remoto (serviço `selenium`).

FROM python:3.12-slim AS deps
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN python -m venv /opt/venv
COPY requirements-rpa.txt .
RUN /opt/venv/bin/pip install -r requirements-rpa.txt

FROM python:3.12-slim
ENV PATH=/opt/venv/bin:$PATH PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv
COPY --from=deps /opt/venv /opt/venv
COPY rpa ./rpa
RUN useradd --create-home --uid 10001 robot
USER robot
EXPOSE 9000
# Padrão: uma coleta e sai. Para o runner HTTP: `python -m rpa serve`.
CMD ["python", "-m", "rpa", "run"]
