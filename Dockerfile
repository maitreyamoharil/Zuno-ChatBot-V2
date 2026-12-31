FROM python:3.14-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DATABASE_FILE=/data/zuno.db

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

RUN groupadd --gid 10001 zuno \
    && useradd --uid 10001 --gid zuno --create-home --no-log-init zuno \
    && install -d -o zuno -g zuno -m 0750 /data

COPY app.py config.py graph.py state.py SystemPrompt.py ./
COPY Nodes/ ./Nodes/
COPY Orchestration/ ./Orchestration/
COPY Services/ ./Services/

USER zuno
EXPOSE 8000

# Session locks are process-local; use one worker with SQLite.
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
