-- Fase 3.16: liberar mesa y modificar una reserva.
-- Repetible: se puede ejecutar varias veces sin error.
--
-- a) reserva.duracion_manual_min: NULL = duración automática por tamaño del grupo.
--    Valores válidos: múltiplos de 5 entre 15 y 480 minutos.
-- b) Nuevo estado final 'finalizada' (el grupo ya se fue antes de su hora de fin).
--    El bucle borra SOLO el CHECK de los estados (busca 'no_llego'). Antes borraba
--    cualquier restricción con 'estado' y 'pendiente', y eso incluía
--    ck_reserva_forzar_solo_staff, que impide que la web fuerce el cupo.
-- c) fn_carga_dia usa la duración manual cuando existe.
-- d) fn_hay_cupo acepta una duración opcional (5.º argumento) y usa la manual.
--    El texto de las dos funciones es el mismo de schema.sql: una base creada con
--    la migración y otra creada desde cero quedan con las mismas funciones.

BEGIN;

-- a. Columna de duración manual (idempotente).
ALTER TABLE reserva
  ADD COLUMN IF NOT EXISTS duracion_manual_min SMALLINT NULL;

DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conrelid = 'reserva'::regclass
      AND conname = 'ck_reserva_duracion_manual_min'
  ) THEN
    ALTER TABLE reserva
      ADD CONSTRAINT ck_reserva_duracion_manual_min
      CHECK (
        duracion_manual_min IS NULL
        OR (duracion_manual_min BETWEEN 15 AND 480 AND duracion_manual_min % 5 = 0)
      );
  END IF;
END $$;

-- b. Reemplazar el CHECK del estado para incluir 'finalizada'.
--    Se identifica por 'no_llego': ese texto solo está en el CHECK de estados.
--    (Buscar 'pendiente' atrapaba también ck_reserva_forzar_solo_staff.)
DO $$
DECLARE
  restriccion record;
BEGIN
  FOR restriccion IN
    SELECT conname
    FROM pg_constraint
    WHERE conrelid = 'reserva'::regclass
      AND contype = 'c'
      AND pg_get_constraintdef(oid) ILIKE '%no_llego%'
  LOOP
    EXECUTE format('ALTER TABLE reserva DROP CONSTRAINT %I', restriccion.conname);
  END LOOP;
END $$;

ALTER TABLE reserva
  ADD CONSTRAINT reserva_estado_check
  CHECK (estado IN ('pendiente', 'confirmada', 'rechazada', 'cancelada',
                    'llego', 'no_llego', 'finalizada'));

-- b2. Reparación: las bases donde ya corrió la versión anterior de esta migración
--     se quedaron sin ck_reserva_forzar_solo_staff. Se vuelve a crear si falta.
DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conrelid = 'reserva'::regclass
      AND conname = 'ck_reserva_forzar_solo_staff'
  ) THEN
    ALTER TABLE reserva
      ADD CONSTRAINT ck_reserva_forzar_solo_staff
      CHECK (NOT (excede_cupo AND canal = 'web' AND creado_por IS NULL AND estado = 'pendiente'));
  END IF;
END $$;

-- c. fn_carga_dia (mismo texto que schema.sql).
CREATE OR REPLACE FUNCTION fn_carga_dia(p_fecha DATE, p_excluir_reserva INT DEFAULT NULL)
RETURNS TABLE (
  franja_inicio TIME, franja_fin TIME,
  reservas INT, personas INT, mesas INT,
  limite_personas INT, limite_mesas INT,
  personas_libres INT, mesas_libres INT,
  limita TEXT,
  nivel TEXT
)
LANGUAGE sql STABLE AS $$
  WITH c AS (SELECT * FROM config_local WHERE config_id = 1),
  bloques AS (
    SELECT gs AS b_ini, gs + make_interval(mins => c.franja_min) AS b_fin
    FROM c,
         generate_series(p_fecha + c.hora_apertura,
                         p_fecha + c.hora_cierre - make_interval(mins => c.franja_min),
                         make_interval(mins => c.franja_min)) gs
  ),
  activas AS (
    SELECT r.reserva_id, r.cantidad_personas,
           (r.fecha + r.hora) AS ini,
           (r.fecha + r.hora) + make_interval(mins => COALESCE(
             r.duracion_manual_min,
             fn_duracion_estadia(r.cantidad_personas)
           )) AS fin,
           CEIL(r.cantidad_personas::numeric / c.personas_por_mesa)::INT AS mesas_req
    FROM reserva r, c
    WHERE r.fecha = p_fecha
      AND r.estado IN ('confirmada','llego')
      AND r.reserva_id IS DISTINCT FROM p_excluir_reserva
    UNION ALL
    SELECT NULL::INT, o.personas,
           o.desde, o.hasta,
           CEIL(o.personas::numeric / c.personas_por_mesa)::INT
    FROM ocupacion_sin_reserva o, c
    WHERE o.desde < (p_fecha + c.hora_cierre)
      AND o.hasta > (p_fecha + c.hora_apertura)
  ),
  carga AS (
    SELECT b.b_ini, b.b_fin,
           COUNT(a.reserva_id)::INT                 AS reservas,
           COALESCE(SUM(a.cantidad_personas), 0)::INT AS personas,
           COALESCE(SUM(a.mesas_req), 0)::INT AS mesas
    FROM bloques b
    LEFT JOIN activas a ON a.ini < b.b_fin AND a.fin > b.b_ini
    GROUP BY b.b_ini, b.b_fin
  )
  SELECT k.b_ini::TIME, k.b_fin::TIME, k.reservas, k.personas, k.mesas,
         lim.lp, lim.lm,
         lim.lp - k.personas,
         lim.lm - k.mesas,
         CASE WHEN (lim.lm - k.mesas) * c.personas_por_mesa < (lim.lp - k.personas)
              THEN 'mesas' ELSE 'personas' END,
         CASE WHEN k.personas > lim.lp OR k.mesas > lim.lm THEN 'excedido'
              WHEN GREATEST(k.personas::numeric / NULLIF(lim.lp, 0),
                            k.mesas::numeric    / NULLIF(lim.lm, 0)) * 100 >= c.umbral_alerta_pct
              THEN 'alerta'
              ELSE 'ok' END
  FROM carga k
  CROSS JOIN c
  CROSS JOIN LATERAL (
    SELECT FLOOR(c.aforo_personas * COALESCE(c.porcentaje_reservable, 100) / 100.0)::INT AS lp,
           FLOOR(c.total_mesas    * COALESCE(c.porcentaje_reservable, 100) / 100.0)::INT AS lm
  ) lim
  ORDER BY k.b_ini;
$$;

-- d. fn_hay_cupo con duración opcional (mismo texto que schema.sql).
--    IMPORTANTE: sin este DROP, la versión de 4 argumentos seguiría existiendo
--    y una llamada con 4 argumentos sería ambigua.
DROP FUNCTION IF EXISTS fn_hay_cupo(DATE, TIME, INT, INT);

CREATE OR REPLACE FUNCTION fn_hay_cupo(p_fecha DATE, p_hora TIME, p_personas INT,
                                       p_excluir_reserva INT DEFAULT NULL,
                                       p_duracion INT DEFAULT NULL)
RETURNS BOOLEAN
LANGUAGE sql STABLE AS $$
  SELECT COALESCE(bool_and(
           f.personas + p_personas <= f.limite_personas
       AND f.mesas + CEIL(p_personas::numeric / c.personas_por_mesa)::INT <= f.limite_mesas), FALSE)
  FROM fn_carga_dia(p_fecha, p_excluir_reserva) f, config_local c
  WHERE c.config_id = 1
    AND (p_fecha + f.franja_inicio) < (p_fecha + p_hora) + make_interval(
          mins => COALESCE(p_duracion, fn_duracion_estadia(p_personas)))
    AND (p_fecha + f.franja_fin)    > (p_fecha + p_hora);
$$;

COMMIT;
