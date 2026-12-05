-- Fase 3.13: margen para confirmar una solicitud pendiente antes de que venza.
-- Una reserva pendiente se rechaza recién cuando hora + margen_vencimiento_min ya pasó.
-- Editable en Administración > Configuración (0 a 60 minutos).
-- Es repetible: se puede volver a ejecutar sin error.
ALTER TABLE config_local
    ADD COLUMN IF NOT EXISTS margen_vencimiento_min SMALLINT NOT NULL DEFAULT 15
    CHECK (margen_vencimiento_min BETWEEN 0 AND 60);
