-- Fase 3.14: tope total de platos por pedido web.
-- El staff no tiene tope; este valor solo limita los pedidos que llegan por /pedir.
-- Es repetible: se puede volver a ejecutar sin error.
ALTER TABLE config_local
    ADD COLUMN IF NOT EXISTS max_platos_pedido SMALLINT NOT NULL DEFAULT 20
    CHECK (max_platos_pedido >= 1);
