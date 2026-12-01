-- Fase 3.9: máximo de personas por reserva pedida desde la web.
-- El staff no tiene tope; la web valida SIEMPRE en el servidor.
-- Es repetible: se puede volver a ejecutar sin error.
ALTER TABLE config_local
    ADD COLUMN IF NOT EXISTS max_personas_reserva INT NOT NULL DEFAULT 15
    CHECK (max_personas_reserva >= 1);
