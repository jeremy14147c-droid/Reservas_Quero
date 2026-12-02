/* =====================================================================
   Cola de pedidos del staff (Fase 3)
   - Datos: GET /api/v1/pedidos/cola (recarga cada 10 s)
   - Acciones por la API JSON; errores con mensaje claro.
   - Insignia + sonido OPCIONAL cuando aparece un pendiente nuevo.
   ===================================================================== */

const CSRF_Q = document.querySelector('meta[name="csrf-token"]').content;
const ESTADOS_TXT = {
    pendiente: 'Pendiente',
    aceptado: 'Aceptado (por cobrar)',
    en_preparacion: 'En cocina',
    listo: 'Listo',
    entregado: 'Entregado',
    rechazado: 'Rechazado',
    cancelado: 'Cancelado'
};

let datosCola = null;
let idsPendPrev = null;
let sonidoQ = false;
let contextoAudioQ = null;
let manejadorImpresionCola = null;

document.addEventListener('DOMContentLoaded', () => {
    document.getElementById('btn-sonido').addEventListener('click', function () {
        sonidoQ = !sonidoQ;
        if (sonidoQ && !contextoAudioQ) {
            contextoAudioQ = new (window.AudioContext || window.webkitAudioContext)();
        }
        this.innerHTML = sonidoQ
            ? '<i class="bi bi-volume-up me-1"></i> Sonido activado'
            : '<i class="bi bi-volume-mute me-1"></i> Activar sonido';
        this.classList.toggle('btn-success', sonidoQ);
        this.classList.toggle('btn-outline-secondary', !sonidoQ);
    });

    /* Casilla "Imprimir al pasar a cocina" (Fase 3.6: usa helper compartido con sessionStorage) */
    manejadorImpresionCola = typeof configurarImpresionAutomatica === 'function'
        ? configurarImpresionAutomatica('imprimir-auto', 'imprimir_al_cocinar', 'pedidos_impresos_cola')
        : null;

    refrescarCola();
    setInterval(refrescarCola, 10000);

    // Fase 3.11: mantener presionada una tarjeta abre el detalle con los platos.
    // Se usa delegación porque las tarjetas se vuelven a pintar cada 10 s.
    const zonaCola = document.getElementById('columnas-cola');
    zonaCola.addEventListener('pointerdown', function (evento) {
        const tarjeta = evento.target.closest('.card-pedido');
        if (!tarjeta) return;
        if (evento.target.closest('button, a, input, select, textarea, .dropdown-menu')) return;
        limpiarPulsacionDetalle();
        temporizadorDetalle = setTimeout(function () {
            temporizadorDetalle = null;
            abrirDetallePedido(parseInt(tarjeta.dataset.pedidoId, 10));
        }, 500);
    });
    ['pointerup', 'pointercancel', 'pointerleave', 'scroll'].forEach(function (nombre) {
        zonaCola.addEventListener(nombre, limpiarPulsacionDetalle);
    });
});

let temporizadorDetalle = null;
let pedidoDetalleId = null;
let pedidoDetalleEstado = null;

function limpiarPulsacionDetalle() {
    if (temporizadorDetalle) {
        clearTimeout(temporizadorDetalle);
        temporizadorDetalle = null;
    }
}

function pesos(valor) {
    return 'S/ ' + (parseFloat(valor || 0)).toFixed(2);
}

async function apiQ(url, cuerpo) {
    const opciones = {
        method: cuerpo ? 'POST' : 'GET',
        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': CSRF_Q }
    };
    if (cuerpo) opciones.body = JSON.stringify(cuerpo);
    const respuesta = await fetch(url, opciones);
    const cuerpoJson = await respuesta.json();
    return { estado: respuesta.status, cuerpo: cuerpoJson };
}

function mostrarToast(texto, esError) {
    const toast = document.getElementById(esError ? 'toast-error' : 'toast-aviso');
    toast.textContent = texto;
    toast.classList.remove('d-none');
    setTimeout(() => toast.classList.add('d-none'), 4000);
}

async function refrescarCola() {
    try {
        const r = await fetch('/api/v1/pedidos/cola', { headers: { 'X-CSRFToken': CSRF_Q } });
        const json = await r.json();
        if (!json.ok) throw new Error(json.error ? json.error.mensaje : 'Error de servidor');
        datosCola = json.datos;
        pintarCola();
        detectarPendientesNuevos();
        detectarNuevosEnCocina();
    } catch (e) {
        // el banner "Sin conexión" lo maneja main.js; aquí solo avisamos p. ej. sesión vencida
        console.warn('No se pudo refrescar la cola:', e.message);
    }
}

function pintarCola() {
    pintarColumna('pendientes', 'col-pendientes', 'n-pendientes', true);
    pintarColumna('por_cobrar', 'col-cobrar', 'n-cobrar', false);
    pintarColumna('en_cocina', 'col-cocina', 'n-cocina', false);
    pintarColumna('listos', 'col-listos', 'n-listos', false);
    document.getElementById('n-entregados').textContent = (datosCola.entregados || []).length;

    const insignia = document.getElementById('insignia-pendientes');
    insignia.textContent = (datosCola.pendientes || []).length;
    insignia.classList.toggle('d-none', (datosCola.pendientes || []).length === 0);
}

function pintarColumna(nombreLista, idCol, idConteo, esPendiente) {
    document.getElementById(idConteo).textContent = (datosCola[nombreLista] || []).length;
    const col = document.getElementById(idCol);
    if (!(datosCola[nombreLista] || []).length) {
        col.innerHTML = '<p class="text-muted small text-center mb-0 py-3">Nada por aquí.</p>';
        return;
    }
    let html = '';
    if (esPendiente) {
        const n = datosCola[nombreLista].length;
        html += `<div class="d-grid mb-2"><button class="btn btn-outline-danger btn-sm" onclick="rechazarTodosPedidos(${n})">
            <i class="bi bi-x-octagon"></i> Rechazar todas (${n})</button></div>`;
    }
    (datosCola[nombreLista] || []).forEach(p => { html += tarjetaPedido(p, esPendiente); });
    col.innerHTML = html;
}

function tarjetaPedido(p, esPendiente) {
    const tipoMarca = p.tipo === 'recojo'
        ? '<span class="badge bg-warning text-dark fw-bold">PARA LLEVAR</span>'
        : '<span class="badge bg-primary fw-bold">LOCAL</span>';
    const cliente = p.cliente_nombre
        ? `<strong>${esc(p.cliente_nombre)}</strong><div class="small"><i class="bi bi-telephone"></i> ${esc(p.cliente_telefono || '')}</div>`
        : (p.tipo === 'local' && p.mesa_referencia
            ? `<strong>${esc(p.mesa_referencia)}</strong>`
            : '<strong>Cliente del local</strong>');

    let acciones = '';
    if (p.estado === 'pendiente') {
        acciones = `
        <div class="d-flex gap-1 mt-2">
            <button class="btn btn-success btn-sm flex-fill" onclick="aceptarPedido(${p.pedido_id})"><i class="bi bi-check2"></i> Aceptar</button>
            <button class="btn btn-outline-danger btn-sm" onclick="rechazarPedido(${p.pedido_id})"><i class="bi bi-x-lg"></i> Rechazar</button>
        </div>`;
    } else if (p.estado === 'aceptado') {
        const textoBtn = p.tiene_comprobante ? 'Revisar pago' : 'Registrar pago';
        const iconoBtn = p.tiene_comprobante ? 'bi-receipt' : 'bi-cash-coin';
        const claseBtn = p.tiene_comprobante ? 'btn-warning text-dark fw-bold' : 'btn-primary';
        acciones = `
        <div class="mt-2 d-flex gap-1">
            <a class="btn ${claseBtn} btn-sm flex-fill" href="/staff/pedido/${p.pedido_id}">
                <i class="bi ${iconoBtn}"></i> ${textoBtn}</a>
        </div>`;
    } else if (p.estado === 'en_preparacion') {
        acciones = `
        <div class="d-flex gap-1 mt-2">
            <button class="btn btn-success btn-sm flex-fill" onclick="marcarListo(${p.pedido_id})"><i class="bi bi-check2"></i> Listo</button>
        </div>`;
    } else if (p.estado === 'listo') {
        acciones = `
        <div class="d-flex gap-1 mt-2">
            <button class="btn btn-dark btn-sm flex-fill" onclick="entregarPedido(${p.pedido_id})"><i class="bi bi-box-arrow-right"></i> Entregado</button>
        </div>`;
    } else if (p.estado === 'entregado') {
        acciones = '<div class="small text-success mt-2"><i class="bi bi-check2-all"></i> Entregado</div>';
    }

    const chipCobro = p.cobrado ? '<span class="badge bg-success">Cobrado</span>'
        : `<span class="badge bg-secondary">${pesos(p.total)}</span>`;

    return `
    <div class="card mb-2 card-pedido ${p.tipo === 'recojo' ? 'recojo' : 'local'}" data-pedido-id="${p.pedido_id}">
        <div class="card-body p-2">
            <div class="d-flex justify-content-between align-items-start">
                <div>
                    ${cliente}
                    ${p.tipo === 'recojo' && p.actividad_24h ? '<span class="badge bg-info">ya pidió hace menos de 24 h</span>' : ''}
                    ${p.tiene_comprobante ? '<span class="badge bg-success text-white"><i class="bi bi-receipt"></i> Comprobante recibido</span>' : ''}
                    <div class="small mt-1">${tipoMarca} ${chipCobro} <span class="text-muted">N° ${p.pedido_id}</span></div>
                </div>
                <div class="dropdown menu-acciones">
                    <button class="btn btn-sm btn-outline-secondary" data-bs-toggle="dropdown">${'&#8942;'}</button>
                    ${menuPedido(p)}
                </div>
            </div>
            <div class="d-flex justify-content-between align-items-center gap-2">
                <span class="bloque-fecha-hora" style="display:inline-block;padding:.15rem .5rem;border-radius:.5rem;font-weight:700;background:${p.estado === 'pendiente' ? '#fff3cd' : (p.estado === 'rechazado' || p.estado === 'cancelado' ? '#e2e3e5' : '#d1e7dd')};">
                    Pedido N° ${p.pedido_id} · ${horaCorta(p.creado_en)}
                </span>
                <button type="button" class="btn btn-link btn-sm p-0 text-decoration-none" onclick="abrirDetallePedido(${p.pedido_id})">
                    <i class="bi bi-eye me-1"></i>Ver platos
                </button>
            </div>
            ${acciones}
        </div>
    </div>`;
}

function menuPedido(p) {
    const id = p.pedido_id;
    let items = '';
    if (p.cliente_telefono) {
        const msj = `Hola ${p.cliente_nombre || ''}, le escribimos de Quero Gastrobar: su pedido N° ${id} está ${ESTADOS_TXT[p.estado]}.`;
        items += `<li><a class="dropdown-item" target="_blank" rel="noopener"
                      href="https://wa.me/51${esc(p.cliente_telefono)}?text=${encodeURIComponent(msj)}">
                      <i class="bi bi-whatsapp text-success me-2"></i>WhatsApp</a></li>
                  <li><a class="dropdown-item" href="tel:+51${esc(p.cliente_telefono)}"><i class="bi bi-telephone me-2"></i>Llamar</a></li>`;
        if (p.cliente_correo) {
            items += `<li><a class="dropdown-item" href="mailto:${esc(p.cliente_correo)}"><i class="bi bi-envelope me-2"></i>Correo</a></li>`;
        }
        items += `<li><hr class="dropdown-divider"></li>`;
    }
    items += `
        <li><a class="dropdown-item" href="/staff/pedido/${id}"><i class="bi bi-eye me-2"></i>Ver detalle</a></li>
        <li><a class="dropdown-item" href="/staff/pedido/${id}/ticket" target="_blank"><i class="bi bi-printer me-2"></i>Imprimir ticket</a></li>
        <li><a class="dropdown-item" href="/pedido/${p.token}" target="_blank"><i class="bi bi-link-45deg me-2"></i>Ver página del cliente</a></li>`;
    if (['pendiente', 'aceptado', 'en_preparacion', 'listo'].includes(p.estado)) {
        items += `<li><a class="dropdown-item text-danger" href="#" onclick="cancelarPedido(${id}); return false;"><i class="bi bi-slash-circle me-2"></i>Cancelar</a></li>`;
    }
    return `<ul class="dropdown-menu dropdown-menu-end">${items}</ul>`;
}

/* ------------------------- acciones ------------------------- */
async function aceptarPedido(id) {
    const r = await apiQ('/api/v1/pedidos/' + id + '/aceptar', {});
    r.cuerpo.ok ? mostrarToast('Pedido aceptado: ya puede pagarle al cliente.')
                : mostrarToast(r.cuerpo.error.mensaje, true);
    refrescarCola();
}
async function rechazarPedido(id) {
    if (!confirm('¿Rechazar este pedido?')) return;
    const motivo = prompt('Motivo del rechazo (opcional):') || '';
    const r = await apiQ('/api/v1/pedidos/' + id + '/rechazar', { motivo: motivo.trim() });
    r.cuerpo.ok ? mostrarToast('Pedido rechazado.')
                : mostrarToast(r.cuerpo.error.mensaje, true);
    refrescarCola();
}
async function rechazarTodosPedidos(cantidad) {
    if (!confirm(`¿Rechazar TODOS los ${cantidad} pedidos pendientes?`)) return;
    const motivo = prompt('Motivo común (opcional):') || '';
    const r = await apiQ('/api/v1/pedidos/rechazar-pendientes', { motivo: motivo.trim() });
    r.cuerpo.ok ? mostrarToast(`Se rechazaron ${r.cuerpo.datos.rechazados} pedidos.`)
                : mostrarToast(r.cuerpo.error.mensaje, true);
    refrescarCola();
}
async function marcarListo(id) {
    const r = await apiQ('/api/v1/pedidos/' + id + '/listo', {});
    r.cuerpo.ok ? mostrarToast('Pedido LISTO para recoger.')
                : mostrarToast(r.cuerpo.error.mensaje, true);
    refrescarCola();
}
async function entregarPedido(id) {
    const r = await apiQ('/api/v1/pedidos/' + id + '/entregar', {});
    r.cuerpo.ok ? mostrarToast('Pedido entregado. ¡Buen provecho!')
                : mostrarToast(r.cuerpo.error.mensaje, true);
    refrescarCola();
}
async function cancelarPedido(id) {
    if (!confirm('¿Cancelar este pedido?')) return;
    const r = await apiQ('/api/v1/pedidos/' + id + '/cancelar', {});
    r.cuerpo.ok ? mostrarToast('Pedido cancelado.')
                : mostrarToast(r.cuerpo.error.mensaje, true);
    refrescarCola();
}

/* ------------------------- detalle rápido (Fase 3.11) ------------------------- */
async function abrirDetallePedido(id) {
    if (!id) return;
    const modal = bootstrap.Modal.getOrCreateInstance(document.getElementById('modal-detalle-pedido'));
    document.getElementById('detalle-titulo').textContent = 'N° ' + id;
    document.getElementById('detalle-contenido').innerHTML = '<p class="text-muted mb-0">Cargando pedido...</p>';
    document.getElementById('detalle-acciones').innerHTML = '';
    modal.show();
    try {
        const r = await fetch('/api/v1/pedidos/' + id, { headers: { 'X-CSRFToken': CSRF_Q } });
        const json = await r.json();
        if (!json.ok) throw new Error(json.error ? json.error.mensaje : 'No se pudo cargar el pedido.');
        pintarDetallePedido(json.datos);
    } catch (e) {
        document.getElementById('detalle-contenido').innerHTML =
            '<div class="alert alert-danger mb-0">' + esc(e.message) + '</div>';
    }
}

function pintarDetallePedido(d) {
    pedidoDetalleId = d.pedido_id;
    pedidoDetalleEstado = d.estado;

    const tipo = d.tipo === 'recojo' ? 'Para llevar (recojo)' : 'Local';
    const cliente = d.cliente_nombre
        ? `${esc(d.cliente_nombre)} · ${esc(d.cliente_telefono || '')}`
        : (d.mesa_referencia ? esc(d.mesa_referencia) : 'Cliente del local');

    const filas = (d.lineas || []).map(function (l) {
        const subtotal = (parseFloat(l.precio_venta || 0) * parseInt(l.cantidad || 0, 10)).toFixed(2);
        const agotado = (l.disponible === false && d.estado === 'pendiente')
            ? '<span class="badge bg-danger ms-1">Agotado: quítalo o cámbialo</span>' : '';
        const codigo = l.plato_codigo ? `<span class="badge bg-secondary ms-1">N° ${esc(l.plato_codigo)}</span>` : '';
        const nota = l.nota ? `<div class="small text-muted"><i class="bi bi-chat-left-text"></i> ${esc(l.nota)}</div>` : '';
        return `<tr class="linea-detalle">
            <td>${esc(l.plato_nombre)}${codigo}${agotado}${nota}</td>
            <td class="text-center">${parseInt(l.cantidad || 0, 10)}</td>
            <td class="text-end">S/ ${subtotal}</td>
        </tr>`;
    }).join('');

    const estadoTxt = ESTADOS_TXT[d.estado] || d.estado;
    const pago = d.cobrado
        ? '<span class="badge bg-success">Cobrado</span>'
        : `<span class="badge bg-secondary">Por cobrar ${pesos(d.total)}</span>`;

    document.getElementById('detalle-contenido').innerHTML = `
        <div class="d-flex flex-wrap gap-2 align-items-center mb-2">
            <span class="badge bg-dark">${esc(estadoTxt)}</span>
            <span class="badge ${d.tipo === 'recojo' ? 'bg-warning text-dark' : 'bg-primary'}">${esc(tipo)}</span>
            ${pago}
            <span class="text-muted small">Pedido N° ${d.pedido_id} · ${horaCorta(d.creado_en)}</span>
        </div>
        <p class="mb-2"><i class="bi bi-person me-1"></i><strong>${cliente}</strong></p>
        ${d.nota ? `<p class="small mb-2"><span class="text-muted">Nota:</span> ${esc(d.nota)}</p>` : ''}
        <div class="table-responsive">
            <table class="table table-sm align-middle mb-2">
                <thead><tr><th>Plato</th><th class="text-center">Cant.</th><th class="text-end">Importe</th></tr></thead>
                <tbody>${filas || '<tr><td colspan="3" class="text-muted">Sin platos.</td></tr>'}</tbody>
                <tfoot>
                    <tr><td colspan="2" class="text-end text-muted">Total</td><td class="text-end fw-bold">${pesos(d.total)}</td></tr>
                </tfoot>
            </table>
        </div>`;

    let acciones = '';
    if (d.estado === 'pendiente') {
        acciones = `
            <button type="button" class="btn btn-success fw-bold" onclick="aceptarDesdeDetalle()">
                <i class="bi bi-check2 me-1"></i>Aceptar</button>
            <button type="button" class="btn btn-outline-danger" onclick="mostrarMotivoRechazo()">
                <i class="bi bi-x-lg me-1"></i>Rechazar</button>
            <a class="btn btn-outline-secondary" href="/staff/pedido/${d.pedido_id}">Ajustar líneas</a>
            <div class="w-100 d-none" id="bloque-motivo-rechazo">
                <label class="form-label small fw-semibold mt-2 mb-1" for="motivo-rechazo-rapido">Motivo del rechazo (opcional)</label>
                <div class="input-group">
                    <input type="text" id="motivo-rechazo-rapido" class="form-control" maxlength="200"
                           placeholder="Ej. no hay insumos suficientes">
                    <button type="button" class="btn btn-danger" onclick="rechazarDesdeDetalle()">Confirmar rechazo</button>
                </div>
            </div>`;
    } else if (d.estado === 'aceptado') {
        acciones = `
            <a class="btn ${d.cobrado ? 'btn-success' : 'btn-primary'} fw-bold" href="/staff/pedido/${d.pedido_id}">
                <i class="bi bi-cash-coin me-1"></i>${d.cobrado ? 'Ver pedido' : 'Registrar pago'}</a>
            <a class="btn btn-outline-secondary" href="/staff/pedido/${d.pedido_id}">Abrir detalle</a>`;
    } else {
        acciones = `<a class="btn btn-outline-secondary" href="/staff/pedido/${d.pedido_id}">Abrir detalle completo</a>`;
    }
    acciones += `<button type="button" class="btn btn-outline-secondary ms-auto" data-bs-dismiss="modal">Cerrar</button>`;
    document.getElementById('detalle-acciones').innerHTML = acciones;
}

function mostrarMotivoRechazo() {
    const bloque = document.getElementById('bloque-motivo-rechazo');
    if (!bloque) return;
    bloque.classList.remove('d-none');
    const input = document.getElementById('motivo-rechazo-rapido');
    if (input) input.focus();
}

async function aceptarDesdeDetalle() {
    if (!pedidoDetalleId) return;
    const r = await apiQ('/api/v1/pedidos/' + pedidoDetalleId + '/aceptar', {});
    if (!r.cuerpo.ok) { mostrarToast(r.cuerpo.error.mensaje, true); return; }
    mostrarToast('Pedido aceptado: ya puede pagarle al cliente.');
    cerrarDetallePedido();
    refrescarCola();
}

async function rechazarDesdeDetalle() {
    if (!pedidoDetalleId) return;
    const input = document.getElementById('motivo-rechazo-rapido');
    const motivo = input ? input.value.trim() : '';
    const r = await apiQ('/api/v1/pedidos/' + pedidoDetalleId + '/rechazar', { motivo: motivo });
    if (!r.cuerpo.ok) { mostrarToast(r.cuerpo.error.mensaje, true); return; }
    mostrarToast('Pedido rechazado.');
    cerrarDetallePedido();
    refrescarCola();
}

function cerrarDetallePedido() {
    bootstrap.Modal.getOrCreateInstance(document.getElementById('modal-detalle-pedido')).hide();
}

/* ------------------------- insignia y sonido ------------------------- */
function detectarPendientesNuevos() {
    const ids = (datosCola.pendientes || []).map(p => p.pedido_id);
    if (idsPendPrev === null) { idsPendPrev = ids; return; }
    const nuevos = ids.filter(id => !idsPendPrev.includes(id));
    if (nuevos.length) {
        sonarQ();
        mostrarToast('Hay ' + nuevos.length + ' pedido(s) nuevo(s) por revisar.');
    }
    idsPendPrev = ids;
}

/* ------------------------- impresión al pasar a cocina (nivel 2) ------------------------- */
let idsCocinaPrev = null;
function detectarNuevosEnCocina() {
    const ids = (datosCola.en_cocina || []).map(p => p.pedido_id);
    if (idsCocinaPrev === null) { idsCocinaPrev = ids; return; }
    const nuevos = ids.filter(id => !idsCocinaPrev.includes(id));
    if (nuevos.length) {
        if (manejadorImpresionCola) {
            manejadorImpresionCola.imprimirNuevos(nuevos);
        } else {
            const casilla = document.getElementById('imprimir-auto');
            if (casilla && casilla.checked) {
                nuevos.forEach(id => window.open('/staff/pedido/' + id + '/ticket?auto=1', '_blank'));
            }
        }
    }
    idsCocinaPrev = ids;
}

function sonarQ() {
    if (!sonidoQ || !contextoAudioQ) return;
    const osc = contextoAudioQ.createOscillator();
    const vol = contextoAudioQ.createGain();
    osc.connect(vol); vol.connect(contextoAudioQ.destination);
    osc.frequency.value = 880; vol.gain.value = 0.25;
    osc.start();
    setTimeout(() => osc.stop(), 350);
}

function horaCorta(iso) {
    return iso ? iso.substring(11, 16) : '';
}
