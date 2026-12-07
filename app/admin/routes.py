"""Rutas del módulo de administración (exclusivo para rol admin)."""
from datetime import date

from flask import Blueprint, render_template, request, redirect, url_for, flash
from app.auth.decoradores import requiere_rol
from app.auth.usuario import obtener_usuario_actual
from app.servicios import configuracion as servicio_config
from app.servicios import dias_atencion as servicio_dias
from app.servicios import personal as servicio_personal
from app.utils import hoy

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


@admin_bp.route("")
@admin_bp.route("/config", methods=["GET", "POST"])
@requiere_rol("admin")
def config():
    """Formulario para consultar y actualizar la configuración operativa del local."""
    if request.method == "POST":
        datos = {
            "nombre_local": request.form.get("nombre_local"),
            "aforo_personas": request.form.get("aforo_personas"),
            "total_mesas": request.form.get("total_mesas"),
            "personas_por_mesa": request.form.get("personas_por_mesa"),
            "duracion_1_3_min": request.form.get("duracion_1_3_min"),
            "duracion_4_7_min": request.form.get("duracion_4_7_min"),
            "duracion_8_mas_min": request.form.get("duracion_8_mas_min"),
            "franja_min": request.form.get("franja_min"),
            "tolerancia_min": request.form.get("tolerancia_min"),
            "umbral_preparacion_min": request.form.get("umbral_preparacion_min"),
            "max_reservas_web_por_telefono": request.form.get("max_reservas_web_por_telefono"),
            "max_personas_reserva": request.form.get("max_personas_reserva"),
            "max_platos_pedido": request.form.get("max_platos_pedido"),
            "umbral_alerta_pct": request.form.get("umbral_alerta_pct"),
            "hora_apertura": request.form.get("hora_apertura"),
            "hora_cierre": request.form.get("hora_cierre"),
            "dias_max_anticipacion": request.form.get("dias_max_anticipacion"),
            "anticipacion_min_min": request.form.get("anticipacion_min_min"),
            "margen_vencimiento_min": request.form.get("margen_vencimiento_min"),
            "porcentaje_reservable": request.form.get("porcentaje_reservable"),
            "abierto": "abierto" in request.form,
            "whatsapp_numero": request.form.get("whatsapp_numero"),
            "direccion": request.form.get("direccion"),
            "maps_url": request.form.get("maps_url"),
            "instagram_url": request.form.get("instagram_url"),
            "facebook_url": request.form.get("facebook_url"),
            "eslogan": request.form.get("eslogan"),
            "yape_numero": request.form.get("yape_numero"),
            "yape_titular": request.form.get("yape_titular"),
            "mensaje_pago": request.form.get("mensaje_pago")
        }

        try:
            servicio_config.actualizar_config_local(datos)
            flash("Configuración del local actualizada correctamente.", "success")
            return redirect(url_for("admin.config"))
        except ValueError as e:
            flash(str(e), "danger")
        except Exception:
            flash("Ocurrió un error inesperado al guardar la configuración.", "danger")

    config_actual = servicio_config.obtener_config_local()
    return render_template("admin/config.html", config=config_actual)


@admin_bp.route("/dias-atencion", methods=["GET", "POST"])
@requiere_rol("admin")
def dias_atencion():
    """Vista semanal para abrir o cerrar días sin tocar el horario general.

    Por defecto todos los días están cerrados: la administradora abre con el
    interruptor los días en que el local atenderá.
    """
    if request.method == "POST":
        fecha_texto = request.form.get("fecha") or ""
        semana_texto = request.form.get("semana") or fecha_texto
        try:
            fecha = date.fromisoformat(fecha_texto)
            abierto = request.form.get("abierto") == "1"
            usuario = obtener_usuario_actual()
            if abierto:
                resultado = servicio_dias.abrir_dia(
                    fecha,
                    motivo=request.form.get("motivo"),
                    personal_id=usuario.id if usuario else None,
                )
                afectadas = resultado["reservas_activas"]
                if afectadas:
                    flash(
                        f"Día {fecha.strftime('%d/%m/%Y')} abierto. Ya tiene {afectadas} "
                        "reserva(s) activa(s). La web acepta reservas para ese día.",
                        "success",
                    )
                else:
                    flash(
                        "Día abierto correctamente. La web ya acepta reservas para ese día.",
                        "success",
                    )
            else:
                resultado = servicio_dias.cerrar_dia(fecha)
                afectadas = resultado["reservas_activas"]
                if afectadas:
                    flash(
                        f"Día {fecha.strftime('%d/%m/%Y')} cerrado. Hay {afectadas} "
                        "reserva(s) activa(s) que NO se cancelan solas; el staff decide.",
                        "warning",
                    )
                else:
                    flash("Día cerrado correctamente. La web ya no acepta ese día.", "success")
        except ValueError as error:
            flash(str(error), "danger")
        return redirect(url_for("admin.dias_atencion", semana=semana_texto))

    semana_texto = request.args.get("semana")
    try:
        fecha_referencia = date.fromisoformat(semana_texto) if semana_texto else hoy()
    except (TypeError, ValueError):
        fecha_referencia = hoy()

    datos = servicio_dias.obtener_semana(fecha_referencia)
    return render_template("admin/dias_atencion.html", **datos)


@admin_bp.route("/personal")
@requiere_rol("admin")
def personal():
    """Listado y gestión del personal del restaurante."""
    lista = servicio_personal.listar_personal()
    usuario_actual = obtener_usuario_actual()
    return render_template("admin/personal.html", personal=lista, usuario_actual=usuario_actual)


@admin_bp.route("/personal/crear", methods=["POST"])
@requiere_rol("admin")
def crear_personal():
    """Crea un nuevo usuario de staff con contraseña inicial obligatoria a cambiar."""
    nombre = request.form.get("nombre")
    correo = request.form.get("correo")
    rol = request.form.get("rol")
    password = request.form.get("password")

    try:
        nuevo = servicio_personal.crear_personal(nombre, correo, rol, password)
        flash(f"Colaborador {nuevo['nombre']} registrado exitosamente (deberá cambiar su clave al ingresar).", "success")
    except ValueError as e:
        flash(str(e), "danger")
    except Exception:
        flash("Ocurrió un error al registrar al colaborador.", "danger")

    return redirect(url_for("admin.personal"))


@admin_bp.route("/personal/<int:personal_id>/estado", methods=["POST"])
@requiere_rol("admin")
def cambiar_estado_personal(personal_id):
    """Activa o desactiva la cuenta de un trabajador."""
    usuario_actual = obtener_usuario_actual()
    activo = request.form.get("activo") == "true"

    try:
        servicio_personal.cambiar_estado_personal(personal_id, activo, usuario_actual.id)
        estado_texto = "activada" if activo else "desactivada"
        flash(f"Cuenta de usuario {estado_texto} correctamente.", "info")
    except ValueError as e:
        flash(str(e), "danger")
    except Exception:
        flash("Ocurrió un error al cambiar el estado del usuario.", "danger")

    return redirect(url_for("admin.personal"))


@admin_bp.route("/personal/<int:personal_id>/restablecer-clave", methods=["POST"])
@requiere_rol("admin")
def restablecer_clave_personal(personal_id):
    """Asigna una nueva clave temporal al colaborador."""
    nueva_clave = request.form.get("nueva_clave")

    try:
        servicio_personal.restablecer_password(personal_id, nueva_clave)
        flash("Contraseña restablecida. El colaborador deberá cambiarla al iniciar sesión.", "success")
    except ValueError as e:
        flash(str(e), "danger")
    except Exception:
        flash("Ocurrió un error al restablecer la contraseña.", "danger")

    return redirect(url_for("admin.personal"))
