FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 KITE_ENV=production KITE_DB=/data/kite.db
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY kite ./kite
COPY web ./web
COPY extension ./extension
COPY scripts ./scripts
RUN useradd --create-home --uid 10001 kite && mkdir -p /data && chown kite /data
USER kite
VOLUME ["/data"]
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health').status==200 else 1)"
# one worker: the in-process reminder scheduler and SQLite writes expect a single process
CMD ["uvicorn", "kite.app:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
