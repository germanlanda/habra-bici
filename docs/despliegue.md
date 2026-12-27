# Desplegarlo en un servidor

Sirve cualquier máquina Linux con Docker, en Azure, AWS u otro proveedor. **Antes de crear nada, mira el precio y pon una alerta de gasto.**

## 1. La máquina
Una máquina virtual pequeña con Ubuntu. Funciona en una de Azure con 2 núcleos y 1 GB de memoria (Standard_B2ats_v2), con 2 GB de memoria de intercambio. Abre solo estos puertos:

- **22** (SSH), si se puede solo desde tu dirección.
- **80** y **443** (la página).

El de PostgreSQL, 5432, **no se abre**.

## 2. Instalar y arrancar
Instala Docker con [la guía oficial para Ubuntu](https://docs.docker.com/engine/install/ubuntu/). Después:

```sh
git clone https://github.com/germanlanda/habra-bici.git
cd habra-bici
cp .env.example .env
nano .env        # contraseña larga (solo letras y números) y API_BIND=80
sudo docker compose up --build --detach
```

La contraseña se fija la primera vez que arranca la base de datos.

## 3. Comprobar

```sh
sudo docker compose ps
sudo docker compose logs collector --tail 5
curl http://localhost/api/status
```

`up_to_date` debe ser `true`.

## 4. Importar el historial

```sh
sudo docker compose run --rm --build importer
```

Descarga los tres últimos meses de CityBikes. En las pruebas usó unos 360 MB de memoria.

## 5. HTTPS
Hace falta un nombre que apunte al servidor; Azure da uno gratis en la configuración de la IP pública. En `.env`:

```sh
API_BIND=127.0.0.1:8000
DOMAIN=mi-nombre.example.com
COMPOSE_FILE=compose.yml:compose.https.yml
```

Y después `sudo docker compose up --build --detach`. [Caddy](https://caddyserver.com/) pide el certificado, lo renueva y recibe las visitas. Desde el servidor, la comprobación pasa a ser `curl http://localhost:8000/api/status`.

## 6. Copias de seguridad
Lo recogido por ti no se puede volver a descargar. Para guardar una copia:

```sh
sudo docker compose exec -T db pg_dump -U bici -Fc bici > bici.dump
```

Llévatela a otro sitio. Para recuperarla en una base de datos vacía:

```sh
sudo docker compose exec -T db pg_restore -U bici -d bici --clean --if-exists < bici.dump
```

**`docker compose down -v` borra el historial.** Sin `-v`, se conserva.

## 7. Actualizar

```sh
git pull
sudo docker compose up --build --detach
```
