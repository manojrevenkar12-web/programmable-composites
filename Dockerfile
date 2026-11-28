FROM python:3.13-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir ".[api]"
COPY config ./config
ENV PCOMP_CONFIG_DIR=/app/config PCOMP_ARTIFACTS=/app/artifacts
RUN mkdir -p /app/artifacts && chown nobody /app/artifacts
USER nobody
EXPOSE 8000
CMD ["uvicorn", "pcomp.api.app:app", "--host", "0.0.0.0", "--port", "8000"]
