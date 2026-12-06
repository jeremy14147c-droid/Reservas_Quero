-- Fase 3.12: días de atención cerrados.
-- Sin fila = día abierto según el horario normal.
-- Cerrar un día NO cancela las reservas que ya existen: solo bloquea la web
-- y avisa al staff cuántas reservas quedan afectadas.
-- Es repetible: se puede volver a ejecutar sin error.
CREATE TABLE IF NOT EXISTS dia_cerrado (
    fecha       DATE PRIMARY KEY,
    motivo      VARCHAR(100) NULL,
    creado_por  INT NULL REFERENCES personal(personal_id) ON DELETE SET NULL,
    creado_en   TIMESTAMPTZ NOT NULL DEFAULT now()
);
