# Decisiones de diseño

Cada decisión dice qué se eligió, por qué y qué se pierde a cambio.

## Datos

### 1. Guardar cada lectura, no solo las medias
Se guarda una fila por estación y momento. Las medias se calculan al consultar.

- **Por qué:** permite responder más adelante a preguntas que hoy no se han pensado. De una media no se puede volver a los datos.
- **A cambio:** ocupa más. Son unas 79.500 filas al día (276 estaciones, 288 recogidas). Con 90 días simulados (7,2 millones de filas, 740 MB), las consultas de la página tardaron menos de 30 milisegundos. Si creciera mucho, se añadiría una tabla resumen por horas.

### 2. Recoger cada 5 minutos
La fuente se renovó cada 2 minutos cuando se comprobó (26/12/2026).

- **Por qué:** para saber lo habitual en una hora bastan 12 lecturas, y se hacen menos peticiones a un servicio público.
- **A cambio:** una estación que se vacía y se llena entre dos lecturas no se ve.

### 3. Usar la hora de la fuente y no repetir lecturas
La clave de cada lectura es la estación más la hora que indica el Ayuntamiento.

- **Por qué:** si la fuente se queda parada, no se guarda diez veces el mismo dato como si fuera nuevo. También se puede repetir una recogida sin miedo.
- **A cambio:** hay que convertir la hora, porque llega sin zona horaria. La noche de octubre en que se atrasa el reloj, las 2:30 ocurren dos veces: se elige la más cercana al momento de la descarga.

### 4. Rechazar datos imposibles, pero no por uno tirar todos
Una estación con bicis negativas, fuera de Zaragoza o con una hora futura se descarta y se anota. Si falla más del 20 %, o si llegan menos estaciones de las que la fuente dice tener, se descarta la recogida entera.

- **Por qué:** un error suelto es normal. Muchos a la vez suelen significar que ha cambiado el formato.
- **A cambio:** el 20 % es un criterio propio, no sale de ningún estudio.

### 5. Entre dos campos que se contradicen, elegir uno
La fuente tiene dos campos de estado. En las tres estaciones que se revisaron enteras, `estado` dice que funcionan y `estadoEstacion`, que no están operativas. La descripción de la propia fuente dice «Operativa», así que se usa `estado`.

### 6. No dar porcentajes con pocos datos
Hacen falta tres días distintos. Antes, la página dice «Faltan datos».

- **Por qué:** 12 lecturas de una sola mañana parecen muchas, pero cuentan un único día.
- **A cambio:** sin historial importado, la página tarda unas tres semanas en ser útil. Tres sigue siendo poco, y por eso siempre se muestra en cuántos días se basa.

### 7. Importar historial de CityBikes, reconstruido cada 5 minutos
CityBikes guarda cada **cambio** de una estación, no una lectura cada cierto tiempo. Al importar se calcula qué había cada 5 minutos.

- **Por qué:** contando los cambios tal cual, una hora con mucho movimiento pesaría más que una tranquila. Así, el historial importado y el propio cuentan igual.
- **Lo que no se inventa:** no se rellena lo anterior al primer cambio del mes, ni los ratos en que nadie cambió en toda la ciudad durante más de 30 minutos, porque puede que no se estuviera recogiendo.
- **Sin duplicar:** donde ya hay una recogida propia, no se importa. Por eso sirve también para tapar los huecos de nuestro recolector.
- **A cambio:** se depende de los datos de un tercero, con licencia ODbL, que obliga a citarlo. Se importan 3 meses y no los 25 que hay, porque lo que pasaba cuando faltaban estaciones por instalar no representa lo que pasa ahora.

## Programa

### 8. PostgreSQL y no SQLite
- **Por qué:** el recolector escribe mientras la API lee, y maneja bien zonas horarias. Es además lo que ofrecen los servicios en la nube.
- **A cambio:** hay que tener un servicio más en marcha. Docker lo resuelve.

### 9. SQL escrito a mano y no un ORM
- **Por qué:** son pocas consultas y lo importante del proyecto está en ellas. Todas están en `app/db.py`.
- **A cambio:** si hubiera muchas tablas, habría más código repetido.

### 10. Recolector y API separados
Son dos contenedores creados con el mismo `Dockerfile`.

- **Por qué:** si la página falla, se siguen recogiendo datos, que es lo que no se puede recuperar.
- **A cambio:** los dos pueden querer crear las tablas a la vez. Un bloqueo en PostgreSQL hace que uno espere al otro.

### 11. Un bucle sencillo para recoger
- **Por qué:** herramientas como Airflow están pensadas para muchas tareas que dependen unas de otras. Aquí hay una.
- **A cambio:** reintentos y registro son propios. Cada intento queda apuntado en la tabla `collections`, también los que fallan.

### 12. La página, sin framework
HTML, CSS y JavaScript, con Leaflet para el mapa.

- **Por qué:** es una sola pantalla. No hay nada que compilar y la sirve la propia API.
- **A cambio:** con varias pantallas convendría React o similar.

### 13. Estaciones guardadas en el navegador, sin cuentas
- **Por qué:** saber qué estaciones usa alguien dice por dónde se mueve. Sin usuarios no hay datos personales que proteger.
- **A cambio:** hay que guardarlas una vez en cada dispositivo. Al consultar lo habitual, el servidor recibe el número de estación, como en cualquier otra consulta.

## Puesta en marcha

### 14. Un servidor con Docker Compose
- **Por qué:** se arranca igual en un portátil, en Azure o en AWS, con una sola orden y un coste bajo.
- **A cambio:** si el servidor cae, cae todo. Kubernetes lo evitaría, pero sería excesivo para esto. Las copias de seguridad hay que hacerlas aparte.

### 15. Por defecto, solo se abre en tu ordenador
La base de datos no se publica nunca. La página escucha en `127.0.0.1` hasta que se cambia `API_BIND`. Los contenedores no se ejecutan como administrador y no hay ninguna contraseña real en el repositorio.

### 16. Una demostración separada y avisada
La demo usa otra base de datos, muestra un aviso amarillo y se niega a funcionar sin `DEMO=true`.

- **Por qué:** quien visita el repositorio puede ver la página sin esperar tres semanas, y los datos inventados no se pueden mezclar con los reales.
