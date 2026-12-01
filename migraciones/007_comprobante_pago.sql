-- Migración 007: Tabla comprobante_pago para adjuntar capturas de pago (Fase 3.7)
-- Repetible e idempotente.

CREATE TABLE IF NOT EXISTS comprobante_pago (
    comprobante_id INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    pedido_id INT NOT NULL REFERENCES pedido(pedido_id) ON DELETE CASCADE,
    contenido BYTEA NOT NULL,
    tipo_mime VARCHAR(20) NOT NULL,
    bytes INT NOT NULL,
    estado VARCHAR(10) NOT NULL DEFAULT 'pendiente' CHECK (estado IN ('pendiente', 'aprobado', 'rechazado')),
    motivo_rechazo VARCHAR(200) NULL,
    subido_en TIMESTAMPTZ NOT NULL DEFAULT now(),
    revisado_por INT NULL REFERENCES personal(personal_id) ON DELETE SET NULL,
    revisado_en TIMESTAMPTZ NULL
);

CREATE INDEX IF NOT EXISTS idx_comprobante_pedido ON comprobante_pago(pedido_id);
