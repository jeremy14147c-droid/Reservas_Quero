"""Pruebas unitarias puras para el estado abierto/cerrado según horario (Fase 3.8)."""
from datetime import datetime, time
from app.servicios.marca import esta_abierto_ahora


def test_abierto_ahora_depende_de_flag_y_horario():
    """Solo está abierto si config.abierto es True Y la hora actual está en [apertura, cierre)."""
    cfg = {
        "abierto": True,
        "hora_apertura": time(12, 0),
        "hora_cierre": time(23, 0),
    }
    # Antes de apertura -> False
    assert esta_abierto_ahora(cfg, datetime(2026, 12, 1, 10, 30)) is False
    # Exactamente a la apertura -> True
    assert esta_abierto_ahora(cfg, datetime(2026, 12, 1, 12, 0)) is True
    # Dentro del horario -> True
    assert esta_abierto_ahora(cfg, datetime(2026, 12, 1, 18, 15)) is True
    # Exactamente al cierre -> False
    assert esta_abierto_ahora(cfg, datetime(2026, 12, 1, 23, 0)) is False
    # Después del cierre -> False
    assert esta_abierto_ahora(cfg, datetime(2026, 12, 1, 23, 30)) is False

    # Si config.abierto es False, aunque sea horario de atención -> False
    cfg_cerrado = {**cfg, "abierto": False}
    assert esta_abierto_ahora(cfg_cerrado, datetime(2026, 12, 1, 18, 15)) is False
