# Live demo image: read-only sample data, AI answers from Groq, no receipt scanning.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DEMO_MODE=1 \
    AGENT_PROVIDER=groq \
    EXPENSES_DB=/app/demo.db

# run as a normal user, not root
RUN useradd --create-home app
WORKDIR /app

COPY requirements-demo.txt .
RUN pip install --no-cache-dir -r requirements-demo.txt

COPY --chown=app:app . .
USER app

# build the fake sample data (fixed random seed: the same 100 expenses every time)
RUN python scripts/seed_demo_data.py

EXPOSE 8080
# 1 worker (the saved answers and the per-visitor limit live in memory), 4 threads,
# 120 s timeout (an answer can wait for Groq's per-minute limit to reset)
CMD gunicorn app:app --bind 0.0.0.0:${PORT:-8080} --workers 1 --threads 4 --timeout 120 --access-logfile -
