"""Servicio para procesamiento seguro y optimización de imágenes (comprobantes de pago).
Independiente de Flask y sin base de datos: funciones puras que reciben archivos o streams.
- Valida tamaño máximo (5 MB por defecto).
- Verifica que el archivo sea una imagen real con Pillow (JPEG, PNG, WebP).
- Reconvierte a JPEG con lado máximo de 1200 px y calidad ~70.
- Elimina cualquier metadato EXIF/GPS por privacidad y seguridad.
"""
import io
from PIL import Image, ImageOps

TAMANO_MAXIMO_DEFECTO = 5 * 1024 * 1024  # 5 MB
LADO_MAXIMO_PX = 1200
CALIDAD_JPEG = 70
FORMATOS_PERMITIDOS = {"JPEG", "PNG", "WEBP"}


def procesar_imagen_comprobante(archivo_o_stream, tamano_maximo_bytes=TAMANO_MAXIMO_DEFECTO):
    """Procesa, optimiza y desinfecta una imagen de comprobante.
    Recibe un objeto archivo (FileStorage de Flask o io.BytesIO) o bytes.
    Retorna un diccionario con:
        - contenido: bytes del JPEG resultante.
        - tipo_mime: 'image/jpeg'
        - bytes: longitud en bytes del contenido.
    Lanza ValueError si el archivo excede el tamaño o no es una imagen válida.
    """
    if hasattr(archivo_o_stream, "read"):
        datos = archivo_o_stream.read()
        if hasattr(archivo_o_stream, "seek"):
            archivo_o_stream.seek(0)
    elif isinstance(archivo_o_stream, (bytes, bytearray)):
        datos = bytes(archivo_o_stream)
    else:
        raise ValueError("El archivo proporcionado no es válido.")

    if not datos:
        raise ValueError("El archivo está vacío.")

    if len(datos) > tamano_maximo_bytes:
        raise ValueError("El archivo supera el tamaño máximo permitido de 5 MB.")

    try:
        buffer_entrada = io.BytesIO(datos)
        img = Image.open(buffer_entrada)
        img.verify()  # Verifica integridad básica de la imagen
        formato = img.format
    except Exception:
        raise ValueError("El archivo no es una imagen válida (debe ser JPG, PNG o WebP).")

    if formato not in FORMATOS_PERMITIDOS:
        raise ValueError("El archivo no es una imagen válida (debe ser JPG, PNG o WebP).")

    # Reabrir para manipulación (verify() invalida el buffer para operaciones posteriores)
    buffer_entrada.seek(0)
    img = Image.open(buffer_entrada)

    # Corregir orientación según EXIF si existiera (antes de descartar metadatos)
    try:
        img = ImageOps.exif_transpose(img)
    except Exception:
        pass

    # Convertir a RGB (manejar transparencia en PNG/WebP rellenando con fondo blanco)
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        fondo = Image.new("RGB", img.size, (255, 255, 255))
        if img.mode != "RGBA":
            img = img.convert("RGBA")
        fondo.paste(img, mask=img.split()[3])
        img = fondo
    elif img.mode != "RGB":
        img = img.convert("RGB")

    # Redimensionar si supera el lado máximo de 1200 px
    ancho, alto = img.size
    if max(ancho, alto) > LADO_MAXIMO_PX:
        if ancho >= alto:
            nuevo_ancho = LADO_MAXIMO_PX
            nuevo_alto = int(alto * (LADO_MAXIMO_PX / ancho))
        else:
            nuevo_alto = LADO_MAXIMO_PX
            nuevo_ancho = int(ancho * (LADO_MAXIMO_PX / alto))
        img = img.resize((nuevo_ancho, nuevo_alto), Image.Resampling.LANCZOS)

    # Guardar en memoria como JPEG optimizado, SIN copiar metadatos EXIF
    buffer_salida = io.BytesIO()
    img.save(
        buffer_salida,
        format="JPEG",
        quality=CALIDAD_JPEG,
        optimize=True
    )
    bytes_resultado = buffer_salida.getvalue()

    return {
        "contenido": bytes_resultado,
        "tipo_mime": "image/jpeg",
        "bytes": len(bytes_resultado)
    }
