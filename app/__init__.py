"""Fábrica de la aplicación Flask (Application Factory)."""
import logging
import os

from flask import Flask, render_template, request, flash, redirect, url_for, send_from_directory
from flask_login import LoginManager
from flask_wtf.csrf import CSRFProtect

from app.config import Config, validar_secret_key
from app.db import cerrar_db
from app.logging_config import configurar_logging
from app.auth.usuario import cargar_usuario, obtener_usuario_actual
from app.api.helpers import respuesta_error
from app.servicios import configuracion as servicio_configuracion
from app.servicios.marca import construir_marca
from app.utils import formato_hora_12h, formato_fecha_ddmm

# Extensiones globales
login_manager = LoginManager()
csrf = CSRFProtect()

# Logger de la aplicación (la configuración centralizada vive en logging_config.py)
logger = logging.getLogger(__name__)


def create_app(config_class=Config):
    """Crea y configura una instancia de la aplicación Flask."""
    app = Flask(__name__)
    app.config.from_object(config_class)

    # Logging estructurado a stdout (Render lo captura automáticamente)
    configurar_logging(app.config.get("LOG_LEVEL", "INFO"))

    # El logger interno de Flask escribe la ruta completa, que en enlaces públicos
    # puede contener el token del pedido. El manejador global de 500 registra el
    # endpoint y el traceback sin exponer tokens ni datos de clientes.
    app.log_exception = lambda exc: None

    # H-10: Validar que en producción la clave secreta sea robusta y no la por defecto
    validar_secret_key(app.config.get("SECRET_KEY"), app.config.get("PRODUCCION", False))

    # Configurar ProxyFix solo en producción para leer IP real del cliente tras proxy/Render (H-2)
    if app.config.get("PRODUCCION"):
        from werkzeug.middleware.proxy_fix import ProxyFix
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)

    # Inicializar base de datos
    app.teardown_appcontext(cerrar_db)

    # Inicializar LoginManager
    login_manager.init_app(app)
    login_manager.login_view = "auth.login"
    login_manager.login_message = "Por favor, inicia sesión para acceder al panel."
    login_manager.login_message_category = "warning"
    login_manager.user_loader(cargar_usuario)

    # Inicializar protección CSRF
    csrf.init_app(app)

    # Inyectar variables globales a todas las plantillas Jinja2
    @app.context_processor
    def inyectar_contexto():
        # Datos de contacto y marca para las páginas públicas (Fase 3.4).
        # Si la base falla, la web pública se muestra con los textos por defecto.
        try:
            config_local = servicio_configuracion.obtener_config_local()
        except Exception:
            config_local = None
        return {
            "usuario_actual": obtener_usuario_actual(),
            "marca": construir_marca(config_local),
            "logo_existe": os.path.exists(os.path.join(app.static_folder, "img", "logo.png")),
            "utils_hora12": formato_hora_12h,
            "utils_fecha": formato_fecha_ddmm
        }

    # H-6: Cabeceras HTTP de seguridad en cada respuesta
    @app.after_request
    def agregar_cabeceras_seguridad(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        if app.config.get("PRODUCCION"):
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"

        csp = (
            "default-src 'self'; "
            "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
            "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://fonts.googleapis.com; "
            "font-src 'self' https://cdn.jsdelivr.net https://fonts.gstatic.com; "
            "img-src 'self' data:; "
            "connect-src 'self';"
        )
        response.headers["Content-Security-Policy"] = csp
        return response

    # Registrar blueprints
    @app.route("/favicon.ico")
    def favicon():
        """Evita el 404 cosmético: el navegador pide .ico y servimos el SVG del repo."""
        return redirect(url_for("static", filename="img/favicon.svg"))

    @app.route("/sw.js")
    def service_worker():
        """Sirve el service worker desde la raíz para que su alcance sea toda la app.
        Registrado en /static/sw.js su alcance sería solo /static/ y la PWA no sería instalable.
        No guarda datos: solo cumple el requisito de instalación (ver sw.js).
        """
        respuesta = send_from_directory(app.static_folder, "sw.js", mimetype="application/javascript")
        respuesta.headers["Cache-Control"] = "no-cache"
        respuesta.headers["Service-Worker-Allowed"] = "/"
        return respuesta

    from app.publico import publico_bp
    from app.auth import auth_bp
    from app.api import api_bp
    from app.reservas import reservas_bp
    from app.carta import carta_bp
    from app.admin import admin_bp
    from app.pedidos import pedidos_bp

    app.register_blueprint(publico_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(api_bp)
    app.register_blueprint(reservas_bp)
    app.register_blueprint(carta_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(pedidos_bp)

    # Manejo uniforme de errores (JSON en /api/, HTML en el resto)
    registrar_manejadores_error(app)

    # Bootstrap idempotente: si la base no tiene ningun admin, crear las
    # cuentas por defecto publicadas en USUARIOS_Y_CLAVES.md. No sobrescribe
    # las cuentas que el admin haya creado. Nunca rompe el arranque.
    try:
        with app.app_context():
            from app.db import consultar_uno, ejecutar
            existe_admin = consultar_uno(
                "SELECT 1 FROM personal WHERE rol = 'admin' AND activo = TRUE LIMIT 1"
            )
            if not existe_admin:
                cuentas = [
                    ("Admin Quero", "admin@quero.pe",
                     "scrypt:32768:8:1$BuwIiGTnKNh7IPxg$080762ad110ba1b9d2b76d50d4359d11c58b7642c5a6fea24ec02f341d72b9963b646921feab9be2769d9333d093f361296d98fd8b88ab7f53635081e00b0cd3",
                     "admin"),
                    ("Mozo 1", "mozo1@quero.pe",
                     "scrypt:32768:8:1$T1yHFWXgiqT8ye3V$3b94ff0f2cb67e0b7b3fc144be0560685b04dbaf66cc3398f23357c92e9b66e39661b169b11087d99f38a4e97976d7502f4adfc50b810a1d9bdfbfad06f7eba1",
                     "empleado"),
                ]
                for nombre, correo, hsh, rol in cuentas:
                    ejecutar(
                        "INSERT INTO personal (nombre, correo, password_hash, rol, activo, debe_cambiar_clave) "
                        "SELECT %s, %s, %s, %s, TRUE, FALSE "
                        "WHERE NOT EXISTS (SELECT 1 FROM personal WHERE lower(correo) = %s)",
                        (nombre, correo, hsh, rol, correo.lower()),
                        commit=True,
                    )
    except Exception:
        pass

    return app


def registrar_manejadores_error(app):
    """Manejo centralizado de errores HTTP."""

    @app.errorhandler(400)
    def error_bad_request(e):
        if request.path.startswith("/api/"):
            return respuesta_error("PETICION_INVALIDA", "Los datos enviados no son válidos.", 400)
        return render_template("errores/400.html"), 400

    @app.errorhandler(401)
    def error_no_autorizado(e):
        if request.path.startswith("/api/"):
            return respuesta_error("NO_AUTORIZADO", "Se requiere inicio de sesión.", 401)
        return render_template("errores/401.html"), 401

    @app.errorhandler(403)
    def error_prohibido(e):
        if request.path.startswith("/api/"):
            return respuesta_error("ACCESO_DENEGADO", "No tienes permisos para este recurso.", 403)
        return render_template("errores/403.html"), 403

    @app.errorhandler(404)
    def error_no_encontrado(e):
        if request.path.startswith("/api/"):
            return respuesta_error("NO_ENCONTRADO", "El recurso solicitado no existe.", 404)
        return render_template("errores/404.html"), 404

    @app.errorhandler(413)
    def error_archivo_muy_grande(e):
        if request.path.startswith("/api/"):
            return respuesta_error("ARCHIVO_DEMASIADO_GRANDE", "El archivo supera el tamaño máximo permitido de 5 MB.", 413)
        flash("El archivo adjunto supera el tamaño máximo permitido de 5 MB.", "danger")
        refer = request.referrer
        if refer:
            return redirect(refer)
        return render_template("errores/400.html"), 413

    @app.errorhandler(500)
    def error_servidor(e):
        # ERROR con traceback y endpoint. No se registra la ruta completa para
        # no filtrar tokens públicos (por ejemplo /pedido/<uuid>).
        excepcion_original = getattr(e, "original_exception", None)
        logger.error(
            "HTTP 500 endpoint=%s metodo=%s",
            request.endpoint or "desconocido",
            request.method,
            exc_info=excepcion_original or True,
        )
        if request.path.startswith("/api/"):
            return respuesta_error("ERROR_INTERNO", "Ocurrió un error inesperado en el servidor.", 500)
        return render_template("errores/500.html"), 500
