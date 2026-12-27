-- Se ejecuta al arrancar. Se puede repetir sin perder datos.

CREATE TABLE IF NOT EXISTS stations (
    id         integer PRIMARY KEY,          -- identificador de la fuente
    number     integer,                      -- número que ve la gente en la calle
    name       text NOT NULL,
    lat        double precision NOT NULL,
    lon        double precision NOT NULL,
    last_seen  timestamptz NOT NULL
);

-- Una fila por estación y momento. La clave evita guardar dos veces lo mismo
-- y sirve también de índice para las consultas de una estación.
CREATE TABLE IF NOT EXISTS readings (
    station_id  integer NOT NULL REFERENCES stations (id),
    observed_at timestamptz NOT NULL,        -- hora que da la fuente
    bikes       smallint NOT NULL CHECK (bikes >= 0),
    docks       smallint NOT NULL CHECK (docks >= 0),
    in_service  boolean NOT NULL,
    PRIMARY KEY (station_id, observed_at)
);

-- Diario de cada intento de recogida, también de los que fallan.
CREATE TABLE IF NOT EXISTS collections (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    started_at timestamptz NOT NULL,
    ok         boolean NOT NULL,
    received   integer NOT NULL DEFAULT 0,   -- estaciones válidas recibidas
    rejected   integer NOT NULL DEFAULT 0,   -- estaciones con datos incorrectos
    inserted   integer NOT NULL DEFAULT 0,   -- lecturas nuevas guardadas
    error      text
);

-- Meses de historial importados de CityBikes. Evita importar dos veces.
CREATE TABLE IF NOT EXISTS imports (
    month       date PRIMARY KEY,            -- primer día del mes
    imported_at timestamptz NOT NULL DEFAULT now(),
    readings    integer NOT NULL
);
