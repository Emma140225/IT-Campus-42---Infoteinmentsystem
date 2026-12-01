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

CMD ["python", "main.py"]
