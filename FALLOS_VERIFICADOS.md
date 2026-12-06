# Fallos reportados por el equipo – verificación contra el código (01/12/2026)

Los documentos `fallosEncontradosQuero.docx` y `fallosAPPQuero.docx` mezclan hallazgos de versiones distintas del sitio desplegado. Esta tabla separa lo que se **comprobó leyendo el código de `main`** (lo desplegado) de lo que **no se pudo comprobar**.
Nada de esto se ejecutó en el navegador: la Fase 3.8 debe reproducir cada punto antes de corregirlo. Si ya no ocurre, se anota "ya resuelto" y no se toca.

## Estado tras la Fase 3.8 (01/12/2026)
Los puntos **A1 a A7** están **corregidos** en `main` y cubiertos por `tests/test_fase3_8.py` / `tests/unidad/test_marca_horario.py`:
canal y `creado_por` se guardan (el tope web funciona), bootstrap solo crea cuentas si no hay admin activo, cookie sin `sesion_version` se rechaza, carrito se limpia al confirmar el servidor,
acordeón permite varias categorías, offcanvas usa CSS propio y la barra sticky mide la cabecera real, validación visible sin `novalidate` y favicon/pie corregidos.
De la sección **B** se corrigieron además: botón flotante de WhatsApp sobre la barra del carrito, "Disponible" sin partirse, "Abierto ahora" según horario, doble envío del pedido local y refresco de la pizarra sin solaparse.
Quedan como cosméticos/no reproducidos los puntos de las secciones D y E.

## A. Confirmados en el código (corregidos en la Fase 3.8)
| # | Fallo | Evidencia | Gravedad |
|---|---|---|---|
| 1 | El tope de reservas web por teléfono (`max_reservas_web_por_telefono`) no funciona | `ReservaDAO.insertar` no guarda `canal` ni `creado_por`; `schema.sql` pone `canal DEFAULT 'staff'`; la vista `v_cliente_actividad_24h` cuenta solo `canal='web'` y siempre da 0 | Alta |
| 2 | El carrito de `/pedir` se borra al enviar, no al confirmar el servidor | `pedir.html` (listener `submit` → `limpiarCarritoStorage()` si `checkValidity()`) | Media |
| 3 | El buscador de `/pedir` deja abierta una sola categoría | `data-bs-parent="#acordeonCarta"` (línea ~68) hace que cada `show()` cierre la anterior | Media |
| 4 | Clase `offcanvas-md-end` no existe en Bootstrap 5.3 | `pedir.html` (línea ~147): en escritorio se abre abajo | Baja |
| 5 | Cuentas por defecto se recrean al reiniciar (claves conocidas en `USUARIOS_Y_CLAVES.md`) | `app/__init__.py` (bloque de bootstrap: verifica cada correo por separado, no "si no hay ningún admin") | Media (seguridad) |
| 6 | Cookie sin `sesion_version` no se invalida | `app/auth/usuario.py` línea ~44: `if sesion_v is not None and ...` | Baja |
| 7 | `novalidate` en `/reservar` y `/pedir` sin aviso visible de campos inválidos | `<form ... novalidate>` en ambas plantillas | Media |

## B. Verosímiles, falta reproducir
- El botón flotante de WhatsApp (z-index 1050) puede tapar la barra "Ver pedido" (z-index 1040) en `/pedir`.
- La barra sticky de categorías (`top: 72px`) puede quedar bajo la cabecera si esta mide más.
- "Acceso personal" aparece repetido (cabecera, menú y pie).
- "Disponible" se parte en dos líneas en Carta Staff.
- "Abierto ahora" aparece antes de la hora de apertura publicada.
- El botón "Crear y mandar a cocina" (`pedidos/nuevo.html`, botón `btn-enviar`) no se deshabilita mientras envía (riesgo de pedido doble).
- `refrescar()` en `reservas/pizarra.html` (cada 10 s) no espera a que termine la consulta anterior.
- Pie de `/auth/login` muestra "© America/Lima".
- El checkbox `acepta_datos` y la hora elegida no se conservan tras un error de validación.
- `/pedir` es pesada en HTML.

## C. Ya resueltos en `main` (no tocar)
- Cambio de fecha en `/reservar` por GET (ya no hace POST).
- Horas mostradas sin segundos (`hora_12h`).
- `esc()` aplicado al nombre del plato en el carrito.

## D. No son bugs de código
- Primer 503 / demora en Render: es el plan gratuito que "duerme". Mitigación: abrir la web unos minutos antes de la demostración o usar un ping externo gratuito a `/api/v1/salud`.
- 404 de `/favicon.ico`, `/robots.txt`, `/sitemap.xml`: cosméticos; el favicon SVG sí carga.

## E. No reproducido todavía
- "Al aceptar algunas reservas no se ven en el panel de reservas" (reportado por Eliú). No se encontró la causa leyendo el código. Para reproducirlo hay que anotar fecha, hora, estado y canal de una reserva que falle y revisar la consulta de `/api/v1/reservas/dia`, el vencimiento automático (`liberar_reservas_vencidas`) y el filtro "Ver horas anteriores" de la pizarra (hoy solo muestra franjas futuras por defecto).

## F. Reportes del 02 al 04/12/2026 con causa localizada en el código (`main`, commit d1ef94b)
| # | Reporte | Causa localizada | Corrección (fase) |
|---|---|---|---|
| F1 | Se pueden hacer pedidos web fuera del horario de atención | `crear_pedido_recojo_web` (`app/servicios/pedidos.py`) solo evalúa `config.get("abierto")`. `esta_abierto_ahora()` (`app/servicios/marca.py`) ya existe, pero solo la usa la portada para mostrar "Abierto ahora" | 3.13: usar `esta_abierto_ahora(config)` en pedidos web. Reservas web: solo interruptor |
| F2a | Reservas cercanas a la hora actual "no llegan" al panel | `liberar_pendientes_vencidas` (`app/dao/reserva_dao.py`) rechaza toda pendiente con `hora <= ahora`. Con `anticipacion_min_min` baja (en las pruebas 3 min) la reserva queda como "Vencida" antes de que el staff la vea | 3.13: vence a `hora + margen_vencimiento_min` (15 por defecto, editable) |
| F2b | Solicitudes de otros días no se ven | `obtener_pizarra` y `dao.listar_del_dia(fecha)` solo traen las pendientes de la fecha visible; no hay aviso global | 3.13: aviso "hay N pendientes en otros días" con enlace a la fecha |
| F3 | No hay límite de platos por pedido | `MAX_CANTIDAD = 99` es por plato; no existe tope total | 3.14: `config_local.max_platos_pedido` |
| F4 | Muchas reservas casi a la vez | Las web nacen pendientes y no consumen cupo, así que el riesgo es menor; pero `listar_del_dia` ordena por `hora, reserva_id`, no por llegada | 3.13: ordenar pendientes por `creado_en`; botón de envío ya se deshabilita al enviar |

**Estado 06/12/2026:** F1, F2a, F2b, F3 y F4 están corregidos e integrados en `main` (196 pruebas en verde). Las migraciones 010 y 011 ya están aplicadas en la base local y en Neon; falta confirmar el despliegue de Render y repetir la prueba real de pedido y reserva en Render + Neon.

**Hotfix de F2a (04/12/2026):** la primera versión de la 3.13 comparaba `fecha + hora` (TIMESTAMP sin zona) con `ahora` (TIMESTAMPTZ). PostgreSQL usa la zona de la sesión; en Neon suele ser UTC, por lo que una reserva de las 9:00 pm podía vencer a las 8:30 pm de Lima. Se corrigió con `AT TIME ZONE 'America/Lima'` en pendientes y confirmadas. La prueba `test_vencimiento_respeta_hora_lima_aunque_postgres_use_utc` fija la sesión en UTC y reproduce el caso.

**Cierre de F3 (05/12/2026):** el pedido web suma todas sus líneas y se rechaza si supera `config_local.max_platos_pedido` (20 por defecto, editable). El mensaje invita a escribir por WhatsApp y el botón de `/pedir` se deshabilita en el navegador; el servidor valida igual. El pedido local que crea el staff no tiene tope. Migración 011.

Para confirmar F2a en Neon: `SELECT reserva_id, fecha, hora, estado, motivo FROM reserva WHERE estado='rechazada' AND motivo LIKE 'Vencida%' ORDER BY reserva_id DESC LIMIT 10;`
Si el punto E ("al aceptar algunas reservas no se ven en el panel") reaparece, primero descartar F2a y F2b.
