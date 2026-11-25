FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Abhängigkeiten zuerst installieren
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# Frontend- & Push-Code kopieren
COPY . .

EXPOSE 8000

# Platzhalter-Webserver auf Port 8000, damit NGINX sofort routet,
# bis die FastAPI-App (main.py) angebunden ist
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]