# Quero Gastrobar – Sistema Web de Reservas y Pedidos

Sistema web responsive y PWA para la gestión operativa de **reservas** y **pedidos** del restaurante y gastrobar **Quero** en Lima, Perú.  
Desarrollado como proyecto universitario (UTP, Curso Integrador) para un cliente real.

**Producción:** https://reservas-quero-uejl.onrender.com<br>
**Salud:** https://reservas-quero-uejl.onrender.com/api/v1/salud

**Documentos de cierre:** `INFORME_FINAL.md` (alcance, riesgos y evidencias), `CHECKLIST_ENTREGA.md` (puntos que faltan verificar en producción) y `ESTADO_ACTUAL.md` (estado real por fase).

---

## 1. Tecnologías
- **Backend:** Python 3.12+ con **Flask** (patrón Application Factory + Blueprints).
- **Base de Datos:** **PostgreSQL 16** con **psycopg 3** y SQL explícito parametrizado (sin ORM).
- **Frontend:** **Jinja2** + **Bootstrap 5** (CDN) + JavaScript vanilla (sin frameworks ni build steps).
- **Seguridad y Sesión:** Flask-Login, Flask-WTF (CSRF), `werkzeug.security` (hash de contraseñas), `python-dotenv`.
- **Pruebas:** `pytest`.

---

## 2. Requisitos Previos
- **Git** instalado (`git --version`).
- **Python 3.11 o superior** instalado con la opción *"Add Python to PATH"* marcada.
- **PostgreSQL 16** instalado en Windows (por defecto el servicio puede estar en el puerto `5432` o `5433`).

---

## 3. Instalación y Puesta en Marcha (Windows)

### Paso 1: Clonar el repositorio y entrar a la carpeta
```bash
git clone <URL-del-repositorio>
cd Reservas_Quero
```

### Paso 2: Crear y activar el entorno virtual
En PowerShell o CMD:
```bash
python -m venv .venv
.venv\Scripts\activate
```

### Paso 3: Instalar dependencias
```bash
pip install -r requirements.txt
```

### Paso 4: Base de Datos en PostgreSQL
Abre pgAdmin o tu terminal conectada al usuario principal `postgres` y crea el usuario y la base de datos:
```sql
CREATE ROLE quero_app LOGIN PASSWORD 'TU_CLAVE_AQUI';
CREATE DATABASE quero OWNER quero_app;
```

### Paso 5: Configurar variables de entorno (`.env`)
Copia el archivo `.env.example` y renómbralo a `.env`:
```bash
copy .env.example .env
```
Edita `.env` con tus credenciales reales:
```ini
DATABASE_URL=postgresql://quero_app:TU_CLAVE_AQUI@localhost:5433/quero
SECRET_KEY=clave-secreta-larga-y-segura
BASE_URL=http://localhost:5000
```
*(Nota: Ajusta el puerto a `5433` o `5432` según donde esté instalado tu PostgreSQL 16).*

### Paso 6: Inicializar la base de datos y cargar datos
Con el entorno virtual activo, ejecuta:
```bash
# 1. Crear las tablas, vistas y funciones del esquema
python manage.py init-db

# 2. Cargar los datos de ejemplo iniciales (configuración y platos base)
python manage.py cargar-ejemplo

# 3. Crear el primer usuario Administrador interactivo
python manage.py crear-admin
```

### Paso 7: Ejecutar las pruebas automatizadas
Para comprobar que la base de datos, las funciones de ocupación y los endpoints responden correctamente:
```bash
.venv\Scripts\python.exe -m pytest -q
```
La suite completa debe quedar en verde (260 pruebas al cierre de la Fase 3.16).

### Paso 8: Iniciar el servidor web de desarrollo
```bash
flask --app manage run --debug
```
Abre en tu navegador: [http://localhost:5000](http://localhost:5000)

### Paso 9 (opcional): Datos de demostración
```bash
python manage.py cargar-demo
```
Agrega reservas en varias franjas (una excedida) y pedidos en todos los estados. Todo lleva el prefijo `DEMO`; **no borra ni modifica datos reales** y no se vuelve a ejecutar si ya existen.

---

## 4. Migraciones (también en Neon antes de desplegar)
Las bases creadas con `schema.sql` ya incluyen todo. Para una base existente aplica en orden los scripts de `migraciones/`:
```bash
psql "$DATABASE_URL" -f migraciones/001_duracion_por_grupo.sql
# ... 002 a 007 ...
psql "$DATABASE_URL" -f migraciones/008_max_personas_reserva.sql
psql "$DATABASE_URL" -f migraciones/009_ocupacion_sin_reserva.sql
psql "$DATABASE_URL" -f migraciones/010_margen_vencimiento.sql
psql "$DATABASE_URL" -f migraciones/011_max_platos_pedido.sql
psql "$DATABASE_URL" -f migraciones/012_dias_cerrados.sql
psql "$DATABASE_URL" -f migraciones/013_dias_abiertos.sql
psql "$DATABASE_URL" -f migraciones/014_liberar_y_modificar.sql
```
En Neon: abre **SQL Editor**, pega el contenido de cada archivo y ejecútalo. **Aplica todas las migraciones pendientes antes de desplegar**; si falta la 008, la web falla al leer `max_personas_reserva`; si falta la 010, falla el margen de vencimiento; si falta la 011, falla el tope de platos por pedido web; si falta la 012, falla la pantalla de días de atención; y si falta la 014, falla liberar o modificar una reserva porque el código llama a `fn_hay_cupo` con 5 argumentos. **Estado 07/12/2026:** las migraciones 010, 011, 012 y 013 ya fueron aplicadas en Neon; **la 014 está pendiente de aplicar** junto con la fusión de `fase-3-16` a `main`.
Los scripts son repetibles (`IF NOT EXISTS`), así que no hay problema si se ejecutan dos veces.

Para comprobar que una base (por ejemplo la de Neon) tiene todo lo que el código necesita:
```powershell
$env:DATABASE_URL="postgresql://...tu-cadena-de-neon...?sslmode=require"
.venv\Scripts\python.exe manage.py verificar-bd
```
Si algo falta, el comando lo lista y termina con error.

---

## 5. Instalable como app (PWA)
`manifest.webmanifest`, íconos en `static/img/` y un service worker mínimo (`app/static/sw.js`, servido en `/sw.js`) permiten **instalar** la web desde Chrome/Edge. El service worker **no guarda datos en caché**: todas las pantallas operativas piden datos frescos al servidor y sin conexión no se opera.

---

## 6. Configurar la tiquetera (niveles 1 y 2)
Resumen de `GUIA_IMPRESION.md`:
1. **Nivel 1 (manual):** los botones "Imprimir" y "Reimprimir" abren el ticket y el diálogo del navegador.
2. **Nivel 2 (sin diálogo):** en el equipo de la tiquetera abre Chrome o Edge con `--kiosk-printing` y deja la tiquetera como impresora predeterminada. La casilla "Imprimir al pasar a cocina" viene apagada; actívala en **un solo equipo** (cocina o caja) para no duplicar tickets.
3. Calibra el ancho en `/staff/imprimir/prueba` (80 mm por defecto; botón para alternar a 58 mm).

La **impresión automática desde el servidor** (agente local) es trabajo futuro y no está implementada.

---

## 7. Roles y cuentas del sistema
| Rol | Acceso | Modo de acceso |
|---|---|---|
| **Público (Cliente)** | Inicio, reservar mesa, realizar pedido de recojo y seguimiento con token. | Sin cuenta ni contraseña (invitado). |
| **Empleado** (Staff) | Pizarra de reservas del día, cola de pedidos, cocina (Kanban) y disponibilidad de platos. | Login con correo y contraseña. |
| **Admin** (Dueña) | Todo lo del empleado + Configuración del local y gestión del personal. | Login con correo y contraseña. |

---

## 8. Comportamiento sin conexión
El sistema **no opera offline**. Si se corta la conexión a internet o falla la comunicación con el servidor, la aplicación:
1. Muestra un banner superior permanente: *"Sin conexión: no se puede operar"*.
2. Bloquea de inmediato todos los botones y acciones operativas (`data-requiere-conexion`) para proteger la integridad de los datos.
3. Al volver la red, quita el banner y reanuda las consultas en tiempo real.

---

## 9. Respaldos y limpieza programada
Genera un respaldo SQL fechado de la base:

```bash
python manage.py respaldar-bd --salida respaldos
```

El archivo queda en `respaldos/quero_AAAAMMDD_HHMMSS.sql` y esa carpeta está ignorada por Git. En Windows, si `pg_dump` no está en el `PATH`, define `PG_DUMP` con la ruta completa.

El repositorio incluye `.github/workflows/respaldo.yml` para ejecutar todos los días el respaldo, `liberar-vencidas` y `limpiar-comprobantes --dias 30`. Para activarlo, configura el secreto `DATABASE_URL` en GitHub Actions y ejecútalo una vez con **Run workflow**. El respaldo se guarda como artefacto durante 30 días.

La restauración, la retención y la alternativa con Render se explican en `MANUAL_TECNICO.md` (Anexo A.5).

---

## 10. Monitoreo y salud
El endpoint público `/api/v1/salud` devuelve el estado de la base y la versión:

```json
{"ok": true, "datos": {"estado": "vivo", "base_datos": "ok", "version": "3.15.0"}}
```

Si PostgreSQL no responde, devuelve HTTP 503 con `base_datos: "error"`. Se puede conectar un monitor externo gratuito (UptimeRobot o Better Stack) a esa URL cada 5 minutos. Las métricas clave y el procedimiento ante caídas están en `MANUAL_TECNICO.md` (Anexo A.6).
