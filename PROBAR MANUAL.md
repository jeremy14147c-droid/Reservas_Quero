# PROBAR MANUAL — Quero Gastrobar

Guía para revisar a mano la web antes de grabar el video. El foco está en el **panel de administración** (Días de atención, Configuración, Personal).

**Cómo usarla:** marca `[x]` lo que salió bien. Si algo falla, anótalo en la tabla del final (sección 9) con la captura. No sigas grabando si falla algo de la sección 0 o de la 1.

---

## 0. Antes de empezar (obligatorio)

El cambio de "días abiertos" está **sin commit** en tu PC. En el código de ahora, **todos los días están cerrados por defecto**. Si no haces esto, la web pública no deja reservar ni pedir y puede dar error 500.

- [ ] Commit de todos los archivos de la función, incluida la **eliminación** de `app/dao/dia_cerrado_dao.py` y los archivos nuevos `app/dao/dia_abierto_dao.py` y `migraciones/013_dias_abiertos.sql`. No incluyas los dos archivos `Manual técnico - Quero Gastrobar.docx`.
- [ ] Push de la rama `fase-3-12-dias-abiertos` y merge a `main`.
- [ ] **Aplicar `migraciones/013_dias_abiertos.sql` en Neon ANTES de que Render despliegue.** Si Render despliega primero, `/reservar` y `/pedir` fallan porque no existe la tabla `dia_abierto`.
- [ ] Si además integras la Fase 3.16 (`fase-3-16`): `python manage.py respaldar-bd` y luego aplicar `migraciones/014_liberar_y_modificar.sql` en Neon **antes** del despliegue. El código nuevo llama a `fn_hay_cupo` con 5 argumentos y falla si la migración no está.
- [ ] En tu PC o contra Neon: `python manage.py verificar-bd` debe terminar con "Todo listo".
- [ ] Render terminó el despliegue (estado "Live").
- [ ] Abrir `https://reservas-quero-uejl.onrender.com/api/v1/salud`: debe responder con el estado de la base y la versión.
- [ ] Tener a mano una cuenta **admin** y una de **empleado** (si el empleado es nuevo, su clave temporal obliga a cambiarla).
- [ ] Usar una ventana normal para el admin y una ventana de incógnito para el cliente.

> Estado conocido: `ESTADO_ACTUAL.md` dice que falta la prueba funcional de cerrar y abrir un día con una cuenta admin. Esa es la sección 1.

---

## 1. Admin → Días de atención (función nueva)

Menú del admin → **Días de atención** (`/admin/dias-atencion`).

### 1.1 Estado inicial
- [ ] La página carga sin error y muestra la semana (lunes a domingo) con 7 filas.
- [ ] El texto de arriba dice que por defecto todos los días están cerrados.
- [ ] Todos los días sin abrir aparecen con el interruptor en **Cerrado** y la fila sin color.
- [ ] El campo de motivo de un día cerrado está **deshabilitado**, con el texto "Abre el día para agregar motivo".
- [ ] El resumen del mes dice "Días abiertos este mes: 0" (si no abriste ninguno).
- [ ] Botones de semana anterior y siguiente: la semana cambia y el resumen del mes sigue coherente.

### 1.2 Abrir un día
- [ ] Prender el interruptor de **hoy**: aparece el mensaje "Día abierto correctamente. La web ya acepta reservas para ese día."
- [ ] La fila queda verde, el interruptor dice **Abierto** y el campo de motivo se habilita.
- [ ] El resumen del mes sube a "Días abiertos este mes: 1" y aparece la insignia con ese día.
- [ ] Escribir un motivo (ej. "Atención especial") y guardar con el botón ✓: el motivo se mantiene al recargar.
- [ ] Escribir un motivo de 101 caracteres o más: el campo no deja pasar de 100. Si lo logras forzar, el sistema debe rechazarlo con un mensaje, no con error 500.
- [ ] Tras cada acción la pantalla vuelve a **la misma semana** (no salta a la semana actual).

### 1.3 Efecto en la web pública (ventana de incógnito)
Con **hoy abierto** y el local abierto en Configuración:
- [ ] `/reservar`: hoy aparece como disponible y las horas futuras se pueden elegir.
- [ ] `/reservar`: elegir **otra fecha que no abriste** muestra "Ese día el local no atiende (Cerrado)", las horas aparecen bloqueadas y el botón de enviar queda deshabilitado.
- [ ] `/pedir`: se puede armar y enviar un pedido (siempre que estés dentro del horario).
- [ ] Hacer una reserva web real para hoy: queda **pendiente** y aparece en la pizarra del staff.

Con **hoy cerrado**:
- [ ] `/pedir`: muestra "Hoy no atendemos" y no deja enviar.
- [ ] Intentar enviar un pedido igual (por ejemplo con la página ya abierta de antes): debe rechazarlo con un mensaje claro, sin error 500.
- [ ] `/reservar` para hoy: muestra el aviso de cerrado.

### 1.4 Cerrar un día (con y sin reservas)
- [ ] Cerrar un día **sin reservas**: mensaje "Día cerrado correctamente. La web ya no acepta ese día." y la insignia dice "Cerrado sin reservas".
- [ ] Abrir un día, hacer una reserva (como cliente o como staff) y volver a cerrarlo: el mensaje avisa cuántas reservas quedan afectadas y la fila muestra "N reserva(s) activa(s)" y "No se cancelan solas."
- [ ] Esas reservas **siguen** en la pizarra del staff y no se cancelaron solas.
- [ ] Volver a abrir el mismo día: el mensaje menciona que ya tiene reservas activas y la web vuelve a aceptar reservas.

### 1.5 Casos raros (pueden revelar inconsistencias)
- [ ] Abrir un día **pasado** de la semana: ¿el sistema lo permite? Anota qué pasa. No hay una regla que lo impida en el código, y no tendría efecto útil.
- [ ] Abrir un día y cerrar el interruptor "Local abierto" en Configuración: la web debe seguir bloqueada (el día abierto no pasa por encima del interruptor).
- [ ] Abrir un día y poner un horario de cierre que ya pasó: `/pedir` debe bloquear por horario, aunque el día esté abierto.
- [ ] Abrir y cerrar el mismo día 5 veces seguidas sin recargar: no debe dar error ni duplicar nada.
- [ ] Abrir un día en una ventana y mirar `/reservar` en otra: tras recargar debe reflejar el cambio al instante.
- [ ] Probar en el celular: la tabla de la semana se ve completa o con scroll, sin cortar el interruptor.
- [ ] Entrar con la cuenta de **empleado** a `/admin/dias-atencion`: debe mostrar acceso denegado (403), no la pantalla.
- [ ] Sin sesión, abrir `/admin/dias-atencion`: debe mandar al login.

### 1.6 El staff no queda bloqueado (comprobar)
- [ ] Con un día **cerrado**, crear una reserva desde la pizarra del staff para ese día: el código dice que el staff nunca queda bloqueado. Verifica que funciona y anota si hay algún aviso.
- [ ] Con hoy **cerrado**, crear un pedido en local desde `/staff/pedidos/nuevo`: debe poder hacerse.

---

## 2. Admin → Configuración (`/admin/config`)

Cambia el valor, guarda, **recarga** y confirma que se mantuvo. Luego prueba un valor inválido y confirma que sale un mensaje de error (nunca error 500) y que **no se guardó nada** de ese envío.

| Campo | Prueba válida | Prueba inválida (debe rechazar) |
|---|---|---|
| Nombre del local | Cambiarlo y ver que aparece en la página de inicio | Vacío |
| Local abierto (interruptor) | Cerrar: `/reservar` y `/pedir` se bloquean. Abrir: se desbloquean | — |
| Aforo total | 40 | 0 o negativo |
| Total de mesas | 10 | 0 |
| Personas por mesa | 4 | 0 |
| % máx. reservable | 80 | 0 o 101 |
| Hora de apertura / cierre | 12:00 y 22:00 | Cierre igual o anterior a la apertura |
| Duraciones 1–3, 4–7, 8+ | Múltiplos de 5 (30, 60, 90) | 0 o 32 (no múltiplo de 5) |
| Franja horaria | 15, 30 o 60 | 20 |
| Tolerancia (min) | 15 | −1 |
| Alerta de ocupación (%) | 80 | 0 o 101 |
| Tiempo máx. cocina (min) | 20 | 0 |
| Tope reservas web por teléfono | 2 | 0 |
| Máx. personas por reserva web | 15 | 0 |
| Máx. platos por pedido web | 20 | 0 |
| Días máx. de anticipación | 14 | −1 |
| Anticipación mín. web (min) | 30 | −1 |
| Margen de vencimiento (min) | 15 | 61 o −1 |
| WhatsApp, eslogan, dirección, Maps, Instagram, Facebook | Valores reales | Eslogan o dirección de más de 150 caracteres; enlaces que no sean URL |
| Número Yape/Plin, titular, mensaje de pago | Valores reales | — |

Efectos que debes comprobar en la web (no solo que se guarde):
- [ ] Cambiar el **máx. de personas por reserva web** a 4 y reservar para 6 en `/reservar`: se rechaza con mensaje.
- [ ] Cambiar el **tope de platos** a 3 y pedir 4 platos en `/pedir`: se rechaza e invita a escribir por WhatsApp. El pedido hecho por el staff **no** tiene tope.
- [ ] Cambiar el **tope de reservas por teléfono** a 1: la segunda reserva web con el mismo teléfono en 24 h se rechaza.
- [ ] Cambiar el **margen de vencimiento**: una reserva pendiente vence solo después de la hora más el margen. Con 0, vence justo a la hora.
- [ ] Cambiar **aforo y mesas**: las barras de la pizarra recalculan con los nuevos valores.
- [ ] Cambiar la **franja** a 60: la pizarra y `/reservar` muestran horas cada 60 min.
- [ ] Cambiar el **WhatsApp**: el botón flotante del cliente abre el número nuevo.
- [ ] Dejar el **% reservable vacío**: debe aceptarse según el mensaje del sistema ("o vacío").
- [ ] Probar con el CSRF vencido (dejar la página abierta mucho tiempo y guardar): no debe romperse, debe pedir recargar.

---

## 3. Admin → Personal (`/admin/personal`)

- [ ] **Crear** una cuenta de empleado con nombre, correo y rol. Aparece en la lista y muestra la clave temporal una sola vez (anótala).
- [ ] Crear otra con el **mismo correo**, en mayúsculas distintas: debe rechazarlo.
- [ ] Iniciar sesión con la cuenta nueva: te obliga a **cambiar la contraseña** antes de entrar a nada.
- [ ] Cambiar la contraseña a una de menos de 10 caracteres: debe rechazarla. Con 10 o más: entra.
- [ ] **Desactivar** la cuenta: su sesión abierta deja de funcionar y no puede volver a iniciar.
- [ ] **Activar** otra vez: puede iniciar sesión.
- [ ] **Restablecer clave**: genera una clave temporal nueva y vuelve a forzar el cambio.
- [ ] Intentar **desactivar tu propia cuenta de admin**: debe impedirlo (hay una prueba automática para esto; verifica el mensaje).
- [ ] Confirmar que **no existe** una opción para editar el nombre, correo o rol de una cuenta ya creada (el documento ya dice que no se hace).
- [ ] Un empleado entra a `/admin/personal`: acceso denegado.

---

## 4. Seguridad y sesión

- [ ] Iniciar sesión con clave incorrecta 5 veces seguidas: la sexta muestra "Demasiados intentos. Espera unos minutos." Después, con la clave correcta y pasados los minutos, vuelve a entrar.
- [ ] El mensaje de error del login es el mismo para un correo que no existe y para uno con clave mala.
- [ ] Cerrar sesión y usar el botón "atrás" del navegador: no debe mostrar datos del panel.
- [ ] Abrir una página del staff (`/staff/reservas`) sin sesión: manda al login.
- [ ] Abrir `/staff/reserva/1/ticket` sin sesión: pide iniciar sesión.
- [ ] Enlaces públicos `/reserva/<token>` y `/pedido/<token>`: un token cambiado a mano da 404, no error.

---

## 5. Web pública (cliente)

**Inicio y carta**
- [ ] `/` muestra nombre, eslogan, dirección y enlaces (WhatsApp, Maps, redes) que abren bien.
- [ ] Con el local cerrado, el inicio muestra el mensaje de cerrado.
- [ ] `/carta` muestra categorías y platos; un plato marcado como agotado se ve marcado.

**Reservar (`/reservar`)**
- [ ] Datos obligatorios: nombre, teléfono de 9 dígitos y aceptar el consentimiento; el correo es opcional.
- [ ] Teléfono con letras o de 8 dígitos: lo rechaza.
- [ ] Horas ya pasadas de hoy aparecen bloqueadas.
- [ ] Semáforo de horas: disponible, pocas mesas y lleno, **sin mostrar números internos**.
- [ ] Cambiar la fecha en el selector **conserva** los datos ya escritos (nombre, teléfono, etc.). Esto lo arregló tu compañero y quedó revertido junto con lo demás: verifica el estado actual y anota si se pierden.
- [ ] Al enviar: queda pendiente y muestra código y enlace de seguimiento.
- [ ] El enlace `/reserva/<token>` muestra el estado y se actualiza cuando el staff confirma o rechaza.
- [ ] Segunda reserva igual (misma fecha, hora y teléfono) mientras la primera sigue activa: la rechaza.

**Pedir (`/pedir`)**
- [ ] Categorías en acordeón, carrito, suma de total.
- [ ] Plato agotado: no se puede agregar.
- [ ] Enviar sin nombre o sin teléfono: lo rechaza.
- [ ] El botón de WhatsApp dentro del carrito y la flecha de los selectores se ven correctos (sin doble flecha, sin tapar el botón de enviar). Revisa en celular.
- [ ] Al enviar: queda pendiente con enlace `/pedido/<token>`.
- [ ] En `/pedido/<token>`: ver instrucciones de pago (Yape/Plin) y subir el comprobante (foto). Un archivo que no sea imagen (por ejemplo un `.txt` renombrado a `.jpg`) debe rechazarse. Uno de más de 5 MB debe rechazarse.

**General**
- [ ] Sin conexión (modo avión): aparece el aviso "Sin conexión" y los botones de enviar se bloquean. Al volver la red, el aviso desaparece.
- [ ] Probar en celular real (Android o iPhone): todo cabe sin scroll lateral.

---

## 6. Staff (con cuenta de empleado)

**Pizarra (`/staff/reservas`)**
- [ ] Carga por franjas con selector de fecha y refresco automático cada 10 segundos.
- [ ] Una reserva web nueva aparece en **Pendientes** con la insignia roja; con el sonido activado suena el aviso.
- [ ] Las pendientes están ordenadas por llegada (la más antigua primero). **No** hay contador de minutos de espera: no es un error, así quedó documentado.
- [ ] Si hay pendientes de otros días, aparece el aviso con la cantidad.
- [ ] **Confirmar** y **Rechazar** (el motivo es opcional): la reserva cambia de estado y el cliente lo ve en su enlace.
- [ ] **Llegó** y **No llegó**: el cupo se recalcula.
- [ ] **Cambiar hora**: conserva la hora anterior y recalcula franjas.
- [ ] Crear una reserva desde el staff pasando el cupo: sale advertencia y deja **forzar**.
- [ ] Panel **Sin reserva ahora**: + suma 1, − resta 1, mantener presionado acelera. Las barras de la franja actual cambian.
- [ ] **Rechazar todas (N)**: rechaza todas las pendientes de una vez.
- [ ] Menú ⋮ de una reserva: WhatsApp, llamada y correo abren con el dato correcto.
- [ ] Reserva confirmada pasada la tolerancia: se marca como atrasada.
- [ ] Imprimir **ticket** de una reserva: sale con QR. Al escanearlo con el celular abre el detalle y pide iniciar sesión.

**Pedidos (`/staff/pedidos`) y cocina**
- [ ] El pedido web aparece en la cola como pendiente. **Aceptar** / **Rechazar** (motivo opcional).
- [ ] **Confirmar pago** con comprobante (un solo botón) lo manda a cocina. **Cobrar en efectivo** también.
- [ ] Un pedido sin pago **no** pasa a cocina.
- [ ] Rechazar comprobante (con o sin motivo): el pedido sigue aceptado y el cliente puede subir otro.
- [ ] `/staff/pedidos/cocina`: recojo primero, cronómetro por pedido, alerta roja al pasar el tiempo máximo de cocina.
- [ ] Pedido en local desde `/staff/pedidos/nuevo`: buscador por código de plato, el número de mesa no es obligatorio.
- [ ] Ticket del pedido con QR.
- [ ] **Rechazar todas** en la cola de pedidos.

**Carta del staff (`/staff/carta`)**
- [ ] Cambiar disponibilidad y precio de un plato: se refleja en `/carta` y en `/pedir`.
- [ ] Solo el admin puede crear o editar platos y categorías; el empleado no.

**Liberar mesa y modificar una reserva (Fase 3.16)**
- [ ] Una reserva **confirmada** muestra en el menú ⋮ **Modificar**, **Cambiar hora** y **Liberar**. Ya **no** existe "Cancelar reserva".
- [ ] Una solicitud **pendiente** solo muestra WhatsApp, Llamar, Ver detalle e Imprimir ticket: no se puede liberar ni modificar.
- [ ] **Liberar** una confirmada pide confirmación, pide un motivo opcional (vacío = "Liberada por el staff") y la deja **CANCELADA** con el motivo guardado.
- [ ] **Liberar** una reserva en **Llegó** pide confirmación ("el grupo ya se fue"), la deja en el estado final **finalizada** y la saca de la pizarra.
- [ ] Al liberar, las franjas vuelven a mostrar el cupo libre y `/reservar` ofrece otra vez esas horas (si estaban llenas).
- [ ] **Modificar** una confirmada permite cambiar hora, personas, duración y nota. Nombre y teléfono no se editan.
- [ ] **Modificar** una reserva en **Llegó** permite cambiar personas, duración y nota, pero la hora aparece oculta (el grupo ya está sentado).
- [ ] Dejar todo igual y guardar: avisa que no hay cambios, no guarda nada.
- [ ] Poner una **duración manual** (múltiplo de 5, entre 15 y 480) muestra el ⏱ en la tarjeta y el "hasta" cambia; vaciarla vuelve a la duración automática.
- [ ] Duración inválida (por ejemplo 17 o 600): mensaje claro, sin error 500.
- [ ] Modificar de forma que se pase del cupo: aparece la advertencia y se puede **forzar**; al forzar la tarjeta muestra **Forzada**.
- [ ] **Pulsación larga** (600 ms) sobre una reserva confirmada o en Llegó abre el modal de Modificar.
- [ ] Página pública de una reserva **finalizada**: muestra "¡Gracias por tu visita!".
- [ ] El ticket de una reserva modificada muestra "ANTES … → AHORA …".

**Impresión**
- [ ] `/staff/imprimir/prueba`: alternar ancho 80/58 mm y reimprimir.

---

## 7. Prueba de punta a punta (para el video)

Ensayo completo, de corrido, tal como se grabaría:

1. [ ] Admin inicia sesión y abre en **Días de atención** el día de hoy.
2. [ ] En incógnito, el cliente hace una **reserva** y un **pedido** con comprobante.
3. [ ] Staff confirma la reserva y el cliente ve el cambio en su enlace.
4. [ ] Staff acepta el pedido, confirma el pago y aparece en cocina.
5. [ ] Admin cierra hoy: el cliente ya no puede pedir ni reservar para hoy, y la reserva existente **sigue** en la pizarra.
6. [ ] Admin vuelve a abrir hoy y todo funciona de nuevo.

---

## 8. Chequeos técnicos opcionales

Si tienes acceso a la base (Neon o local):

```sql
-- Días abiertos registrados
SELECT fecha, motivo, creado_por, creado_en FROM dia_abierto ORDER BY fecha;

-- Filas de prueba que no deberían estar en producción
SELECT * FROM dia_abierto WHERE motivo = '__prueba__';
```

- [ ] No hay filas con motivo `__prueba__` en producción.
- [ ] La tabla vieja `dia_cerrado` (migración 012) puede seguir existiendo; el código ya no la usa. No la borres antes de la entrega sin avisar.
- [ ] En tu PC: `python -m pytest -q` termina en **261 passed** (con la base sembrada con `python manage.py cargar-ejemplo`).

---

## 9. Registro de errores encontrados

| # | Sección | Qué hiciste | Qué esperabas | Qué pasó | ¿Captura? | ¿Se arregla antes del video? |
|---|---|---|---|---|---|---|
| 1 | | | | | | |
| 2 | | | | | | |
| 3 | | | | | | |

**Regla simple:** si algo de la sección 0 o 1 falla, no se graba. Si falla algo menor (un texto, un color), se anota y se sigue.
