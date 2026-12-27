FROM python:3.13-slim AS base

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /srv

# Primero las dependencias: así no se reinstalan cada vez que cambia el código.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt


# Solo para importar historial. Va aparte porque leer esos archivos necesita
# una librería grande que la página y el recolector no usan.
FROM base AS importer
COPY requirements-import.txt .
RUN pip install --no-cache-dir -r requirements-import.txt
COPY sql sql
COPY app app
USER nobody
CMD ["python", "-m", "app.importer"]


FROM base AS app
COPY sql sql
COPY app app
USER nobody
CMD ["uvicorn", "app.api:app", "--host", "0.0.0.0", "--port", "8000"]
