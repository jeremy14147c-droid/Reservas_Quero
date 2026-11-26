"""Pruebas unitarias para el procesamiento seguro de imágenes de comprobantes.
Fase 3.7: Pago con comprobante.
Pruebas PURAS con Pillow (sin base de datos):
- Valida tamaño máximo (5 MB).
- Detecta y rechaza archivos que no son imágenes reales (incluso si tienen extensión .jpg).
- Convierte a JPEG (calidad ~70), lado máximo 1200 px.
- Elimina metadatos EXIF / GPS por privacidad.
"""
import io
import pytest
from PIL import Image
from app.servicios.archivos import procesar_imagen_comprobante


def _crear_imagen_en_memoria(formato="JPEG", tamano=(800, 600), color=(255, 0, 0), exif=None):
    """Crea una imagen sintética en memoria para pruebas."""
    img = Image.new("RGB", tamano, color=color)
    buffer = io.BytesIO()
    if exif:
        img.save(buffer, format=formato, exif=exif)
    else:
        img.save(buffer, format=formato)
    buffer.seek(0)
    return buffer


def test_rechaza_archivo_no_imagen():
    """Un archivo de texto o binario corrupto que no es imagen debe rechazarse con mensaje claro."""
    datos_falsos = io.BytesIO(b"Esto no es una imagen, es texto plano fingiendo ser .jpg")
    with pytest.raises(ValueError, match="no es una imagen v[aá]lida"):
        procesar_imagen_comprobante(datos_falsos)


def test_rechaza_archivo_mayor_a_5mb():
    """Un archivo que excede el límite de 5 MB debe rechazarse."""
    buffer_grande = io.BytesIO(b"0" * (5 * 1024 * 1024 + 10))
    with pytest.raises(ValueError, match="tamaño m[aá]ximo permitido"):
        procesar_imagen_comprobante(buffer_grande)


def test_procesa_imagen_valida_y_retorna_jpeg():
    """Una imagen válida (PNG, JPG o WebP) se convierte a JPEG y retorna sus metadatos y bytes."""
    img_stream = _crear_imagen_en_memoria(formato="PNG", tamano=(400, 300), color=(0, 128, 255))
    resultado = procesar_imagen_comprobante(img_stream)

    assert resultado is not None
    assert resultado["tipo_mime"] == "image/jpeg"
    assert resultado["bytes"] > 0
    assert len(resultado["contenido"]) == resultado["bytes"]

    # Comprobar que los bytes generados son un JPEG legible
    reabierta = Image.open(io.BytesIO(resultado["contenido"]))
    assert reabierta.format == "JPEG"


def test_reduce_dimensiones_a_maximo_1200px():
    """Si una foto supera 1200 px de lado (ej. foto de celular de 4000x3000), se reescala proporcionalmente."""
    img_stream = _crear_imagen_en_memoria(formato="JPEG", tamano=(2400, 1600))
    resultado = procesar_imagen_comprobante(img_stream)

    reabierta = Image.open(io.BytesIO(resultado["contenido"]))
    ancho, alto = reabierta.size
    assert max(ancho, alto) <= 1200
    assert ancho == 1200
    assert alto == 800  # Mantuvo relación 3:2


def test_elimina_metadatos_exif_y_gps():
    """Los metadatos EXIF (marca de cámara, GPS) deben eliminarse del resultado final."""
    # Crear EXIF básico con Pillow
    exif = Image.Exif()
    exif[0x010F] = "CamaraFabricante"  # Make
    exif[0x0110] = "ModeloTelefono"   # Model

    img_stream = _crear_imagen_en_memoria(formato="JPEG", tamano=(300, 300), exif=exif)
    resultado = procesar_imagen_comprobante(img_stream)

    reabierta = Image.open(io.BytesIO(resultado["contenido"]))
    exif_reabierto = reabierta.getexif()
    assert 0x010F not in exif_reabierto
    assert 0x0110 not in exif_reabierto
