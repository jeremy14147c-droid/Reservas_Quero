-- Fase 3.10: contador de gente SIN reserva (aforo en sala).
-- Reemplaza la mala practica de crear reservas falsas para contar ocupacion.
-- Repetible: se puede ejecutar dos veces sin error.
-- Usa hora LOCAL de Lima (sin zona), igual que reserva.fecha + reserva.hora.
CREATE TABLE IF NOT EXISTS ocupacion_sin_reserva (
  ocupacion_id  INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  personas      INT NOT NULL CHECK (personas > 0),
  desde         TIMESTAMP NOT NULL DEFAULT (now() AT TIME ZONE 'America/Lima'),
  hasta         TIMESTAMP NOT NULL,
  creado_por    INT NULL REFERENCES personal (personal_id),
  CHECK (hasta > desde)
);
CREATE INDEX IF NOT EXISTS ix_ocupacion_sin_reserva_vigente ON ocupacion_sin_reserva (desde, hasta);

-- La carga del dia suma tambien a las personas sin reserva que ocupan mesa.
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
           (r.fecha + r.hora) + make_interval(mins => fn_duracion_estadia(r.cantidad_personas)) AS fin,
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
           COALESCE(SUM(a.mesas_req), 0)::INT         AS mesas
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
