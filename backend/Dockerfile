FROM python:3.12-slim

# Verhindert .pyc-Dateiern und sorgt für sofortige Log-Ausgabe in Docker/Portainer
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Abhängigkeiten zuerst installieren
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# Backend Code kopieren
COPY . .

# Sobald der JobManager/main.py fertig ist Zeile mit CMD ["python", "main.py"] ersetzen
CMD ["python", "-c", "import time; print('Backend container ready - waiting for Jobmanager'); time.sleep(3600)"]
