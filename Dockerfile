FROM python:3.11-slim

WORKDIR /app

# Install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application
COPY . .

# Seed demo data and export to JSON for static dashboard
RUN python scripts/seed_demo_data.py --reset && \
    python scripts/export_data.py

EXPOSE 8080

HEALTHCHECK CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8080')" || exit 1

CMD ["python", "-m", "http.server", "8080"]
