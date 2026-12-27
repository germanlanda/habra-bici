# ¿Habrá bici?

[![Tests](https://github.com/germanlanda/habra-bici/actions/workflows/tests.yml/badge.svg)](https://github.com/germanlanda/habra-bici/actions/workflows/tests.yml)

A las ocho de la mañana, ¿suele haber bici donde sales y hueco donde llegas?

**[Abrir la aplicación](https://habra-bici.spaincentral.cloudapp.azure.com)**, funcionando en Azure con datos reales.

El Ayuntamiento de Zaragoza publica cuántas bicis hay **ahora** en cada una de las 276 estaciones de Bizi, pero no lo que es habitual a cada hora. Este proyecto lo va guardando y responde a esa pregunta con el historial.

```
API del Ayuntamiento ──> recolector ──> PostgreSQL ──> API ──> página con mapa
     (JSON)               (Python)                  (FastAPI)   (JavaScript)
```

![La página con el mapa de Zaragoza y el estado de cada estación](docs/captura.png)

Puedes guardar tus estaciones para verlas nada más abrir la página. La lista se queda en tu navegador, sin cuentas ni registro.

## Pruébalo en un minuto

Necesitas [Docker](https://www.docker.com/). La demostración usa 14 estaciones reales con un historial **inventado**:

```sh
docker compose -f compose.demo.yml up --build --wait api
```

Abre <http://localhost:8001>. Para borrarla: `docker compose -f compose.demo.yml down`.

## Úsalo con datos reales

```sh
cp .env.example .env      # y cambia la contraseña dentro
docker compose up --build --detach
```

Abre <http://localhost:8000>. El mapa funciona desde la primera recogida, pero los porcentajes necesitan lecturas de **tres días distintos** a la misma hora del mismo día de la semana. Para no esperar semanas, importa el historial de los tres últimos meses que ha publicado [CityBikes](https://data.citybik.es):

```sh
docker compose run --rm --build importer
```

Con `docker compose run --rm importer python -m app.importer --months 12` se importa un año. Repetirlo no duplica nada.

Para que recoja datos sin parar hace falta un servidor: [cómo desplegarlo](docs/despliegue.md).

## La API

| Dirección | Qué devuelve |
|---|---|
| `/api/stations` | Todas las estaciones con su última lectura |
| `/api/stations/85/week` | Lo habitual en una estación por día y hora |
| `/api/trip?origin=85&destination=77&weekday=1&hour=8` | Si suele haber bici al salir y hueco al llegar |
| `/api/status` | Si los datos están al día |
| `/docs` | Documentación interactiva |

## Cómo está hecho

- [Decisiones de diseño](docs/decisiones.md): qué se eligió, por qué y qué se pierde a cambio.
- `app/importer.py` reconstruye el historial de CityBikes.
- `app/source.py` descarga y valida, `app/collector.py` recoge cada 5 minutos, `app/db.py` contiene todo el SQL y `app/api.py` la API.

Las pruebas necesitan un PostgreSQL con una base de datos `bici_test`:

```sh
pip install -r requirements-dev.txt
pytest
```

En cada cambio, GitHub Actions pasa las pruebas con PostgreSQL y arranca los contenedores.

## Límites

- Dice lo que **ha pasado** otras veces, no predice. No tiene en cuenta la lluvia, los festivos ni los eventos.
- Si el recolector se para, ese rato falta hasta que CityBikes publica el mes y se importa.
- «Había bici» significa que la fuente contaba al menos una, aunque pudiera estar averiada.

## Datos y uso de IA

Origen de los datos: Ayuntamiento de Zaragoza, [condiciones de reutilización](https://www.zaragoza.es/sede/portal/aviso-legal#condiciones). La página muestra la fecha de la última actualización. Es un proyecto independiente, sin relación con el Ayuntamiento ni con Bizi.

Historial importado: *Bike-share data by CityBikes contributors and available from https://data.citybik.es.* Tiene licencia [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). Este repositorio no incluye esos datos: cada uno los descarga de su origen. Mapa de [OpenStreetMap](https://www.openstreetmap.org/copyright).

El código y la documentación se han escrito con un asistente de IA (Claude).
