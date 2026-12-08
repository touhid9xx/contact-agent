# Backend image. Build context is the REPO ROOT (the `backend` package
# lives at the root): docker build -f backend/Dockerfile .
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY backend ./backend
RUN pip install -e ./backend

EXPOSE 8000

HEALTHCHECK --interval=10s --timeout=3s --retries=12 --start-period=20s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/healthz', timeout=3)"

CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
