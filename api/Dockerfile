FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends libpq-dev gcc && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Include analytics bottleneck module (for mission bottleneck queries)
COPY ../analytics/analytics/bottleneck.py ./analytics/bottleneck.py
RUN touch analytics/__init__.py 2>/dev/null || true

COPY api/ ./api/

EXPOSE 8000
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "4"]
