"""DAO para la entidad ComprobantePago (tabla comprobante_pago).
Todo el SQL parametrizado de comprobantes vive aquí.
Regla AGENTS.md: Las consultas de listas y metadatos NUNCA deben incluir 'contenido' (BYTEA).
"""
from app.db import consultar_todos, consultar_uno, ejecutar, ejecutar_retornando


class ComprobanteDAO:
    """Acceso a datos de comprobantes de pago."""

    def insertar(self, pedido_id, contenido_bytes, tipo_mime, total_bytes):
        """Inserta un nuevo comprobante en estado 'pendiente'."""
        return ejecutar_retornando(
            """
            INSERT INTO comprobante_pago (pedido_id, contenido, tipo_mime, bytes, estado)
            VALUES (%s, %s, %s, %s, 'pendiente')
            RETURNING comprobante_id, pedido_id, tipo_mime, bytes, estado, subido_en
            """,
            (pedido_id, contenido_bytes, tipo_mime, total_bytes)
        )

    def contar_pendientes_por_pedido(self, pedido_id):
        """Cuenta cuántos comprobantes en estado 'pendiente' tiene un pedido."""
        fila = consultar_uno(
            "SELECT count(*)::INT AS cantidad FROM comprobante_pago WHERE pedido_id = %s AND estado = 'pendiente'",
            (pedido_id,)
        )
        return fila["cantidad"] if fila else 0

    def obtener_ultimo_por_pedido(self, pedido_id):
        """Obtiene los metadatos del último comprobante subido para un pedido (EXCLUYE 'contenido')."""
        return consultar_uno(
            """
            SELECT comprobante_id, pedido_id, tipo_mime, bytes, estado,
                   motivo_rechazo, subido_en, revisado_por, revisado_en
            FROM comprobante_pago
            WHERE pedido_id = %s
            ORDER BY comprobante_id DESC
            LIMIT 1
            """,
            (pedido_id,)
        )

    def obtener_por_id(self, comprobante_id):
        """Obtiene el comprobante completo incluyendo el contenido BYTEA para servir la imagen."""
        return consultar_uno(
            """
            SELECT comprobante_id, pedido_id, contenido, tipo_mime, bytes,
                   estado, motivo_rechazo, subido_en, revisado_por, revisado_en
            FROM comprobante_pago
            WHERE comprobante_id = %s
            """,
            (comprobante_id,)
        )

    def actualizar_estado(self, comprobante_id, nuevo_estado, revisado_por=None, motivo_rechazo=None):
        """Actualiza el estado de revisión de un comprobante ('aprobado' o 'rechazado')."""
        return ejecutar_retornando(
            """
            UPDATE comprobante_pago
            SET estado = %s,
                revisado_por = %s,
                revisado_en = now(),
                motivo_rechazo = %s
            WHERE comprobante_id = %s
            RETURNING comprobante_id, pedido_id, estado, revisado_por, revisado_en, motivo_rechazo
            """,
            (nuevo_estado, revisado_por, motivo_rechazo, comprobante_id)
        )

    def limpiar_antiguos(self, dias=30):
        """Elimina comprobantes de pedidos ya cerrados (entregado, rechazado, cancelado)
        con más de `dias` de antigüedad. Retorna el número de comprobantes eliminados.
        """
        fila = ejecutar_retornando(
            f"""
            WITH eliminados AS (
                DELETE FROM comprobante_pago cp
                USING pedido p
                WHERE cp.pedido_id = p.pedido_id
                  AND p.estado IN ('entregado', 'rechazado', 'cancelado')
                  AND cp.subido_en < now() - make_interval(days => %s)
                RETURNING cp.comprobante_id
            )
            SELECT count(*)::INT AS total FROM eliminados;
            """,
            (dias,)
        )
        return fila["total"] if fila else 0
