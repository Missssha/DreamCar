FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 DREAMCAR_DATA_DIR=/data
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt && \
    groupadd --system dreamcar && useradd --system --gid dreamcar dreamcar && \
    mkdir /data && chown dreamcar:dreamcar /data
COPY --chown=dreamcar:dreamcar app ./app
COPY --chown=dreamcar:dreamcar run.py ./run.py
USER dreamcar
EXPOSE 5000
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:5000/api/bootstrap', timeout=3)" || exit 1
CMD ["uvicorn", "run:app", "--host", "0.0.0.0", "--port", "5000"]
