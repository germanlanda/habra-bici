FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /srv

# Primero las dependencias: así no se reinstalan cada vez que cambia el código.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY sql sql
COPY app app

USER nobody
CMD ["uvicorn", "app.api:app", "--host", "0.0.0.0", "--port", "8000"]
