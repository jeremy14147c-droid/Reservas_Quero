-- Fase 3.12 (ajuste): días de atención abiertos explícitamente.
-- Por defecto todos los días están CERRADOS. Solo se aceptan reservas y pedidos
-- web en las fechas registradas en dia_abierto.
-- Cerrar un día elimina su fila y NO cancela las reservas que ya existen.
-- Es repetible: se puede volver a ejecutar sin error.
CREATE TABLE IF NOT EXISTS dia_abierto (
    fecha       DATE PRIMARY KEY,
    motivo      VARCHAR(100) NULL,
    creado_por  INT NULL REFERENCES personal(personal_id) ON DELETE SET NULL,
    creado_en   TIMESTAMPTZ NOT NULL DEFAULT now()
);
