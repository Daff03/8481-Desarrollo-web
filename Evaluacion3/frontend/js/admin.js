// Panel del restaurante (cajero y administrador). Usa solo rutas que ya existen en el gateway; el gateway y cada servicio
// vuelven a revisar el rol en cada llamada, así que ocultar un botón aquí es comodidad, no seguridad.
// Todo el texto se inserta con textContent (nunca innerHTML).
(function () {
  var clp = new Intl.NumberFormat('es-CL', { style: 'currency', currency: 'CLP', maximumFractionDigits: 0 });
  var rol = null;
  var esAdmin = function () { return rol === 'administrador'; };

  var ESTADOS = {
    CREADO: 'Creado (sin pagar)', PAGADO: 'Pagado', EN_PREPARACION: 'En preparación', LISTO: 'Listo',
    EN_CAMINO: 'En camino', ENTREGADO: 'Entregado', CANCELADO: 'Anulado',
    PENDIENTE: 'Pendiente', CONFIRMADA: 'Confirmada', RECHAZADA: 'Rechazada', CANCELADA: 'Cancelada'
  };
  var COLOR = {
    CREADO: 'secondary', PAGADO: 'primary', EN_PREPARACION: 'warning', LISTO: 'info', EN_CAMINO: 'info', ENTREGADO: 'success',
    CANCELADO: 'dark', PENDIENTE: 'warning', CONFIRMADA: 'success', RECHAZADA: 'danger', CANCELADA: 'dark'
  };

  // ---------------------------------------------------------------- utilidades
  function el(tag, clase, texto) {
    var e = document.createElement(tag);
    if (clase) e.className = clase;
    if (texto !== undefined && texto !== null) e.textContent = texto;
    return e;
  }
  function boton(texto, clase, accion) {
    var b = el('button', 'btn btn-sm ' + clase, texto);
    b.type = 'button';
    b.addEventListener('click', async function () {
      b.disabled = true;
      try { await accion(); } finally { b.disabled = false; }
    });
    return b;
  }
  function badge(estado) { return el('span', 'badge text-bg-' + (COLOR[estado] || 'secondary'), ESTADOS[estado] || estado); }
  function fecha(iso) {
    if (!iso) return '';
    try { return new Date(iso).toLocaleString('es-CL', { dateStyle: 'medium', timeStyle: 'short' }); } catch (e) { return iso; }
  }
  function codigo(id) { return String(id).slice(-6).toUpperCase(); }
  function vacio(cont, texto) { cont.textContent = ''; cont.append(el('p', 'text-muted mb-0', texto)); }
  function cargando(cont) { vacio(cont, 'Cargando…'); }
  function ok(msg) { showAlert('alerta', msg, true); window.scrollTo({ top: 0, behavior: 'smooth' }); }
  function error(err) {
    if (err && err.status === 401) { location.href = 'login.php?next=admin.php'; return; }
    showAlert('alerta', (err && err.message) || 'Hubo un problema. Intenta nuevamente.', false);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }
  function tabla(columnas) {
    var wrap = el('div', 'table-responsive');
    var t = el('table', 'table table-sm align-middle al-sahara-admin-table');
    var tr = el('tr');
    columnas.forEach(function (c) { tr.append(el('th', null, c)); });
    var thead = el('thead'); thead.append(tr);
    var tbody = el('tbody');
    t.append(thead, tbody); wrap.append(t);
    return { wrap: wrap, body: tbody };
  }
  function fila(celdas) {
    var tr = el('tr');
    celdas.forEach(function (c) {
      var td = el('td');
      if (c instanceof Node) td.append(c); else td.textContent = c === null || c === undefined ? '' : c;
      tr.append(td);
    });
    return tr;
  }
  function grupo() { var d = el('div', 'd-flex flex-wrap gap-1'); for (var i = 0; i < arguments.length; i++) if (arguments[i]) d.append(arguments[i]); return d; }

  // ---------------------------------------------------------------- pestañas
  var cargadores = {};
  var cargadas = {};
  function mostrarTab(nombre) {
    document.querySelectorAll('.al-sahara-admin-tabs .nav-link').forEach(function (b) {
      var activa = b.dataset.tab === nombre;
      b.classList.toggle('active', activa);
      b.setAttribute('aria-selected', activa ? 'true' : 'false');
    });
    document.querySelectorAll('.al-sahara-tab').forEach(function (s) { s.classList.toggle('d-none', s.id !== 'tab-' + nombre); });
    if (!cargadas[nombre] && cargadores[nombre]) { cargadas[nombre] = true; cargadores[nombre](); }
  }
  document.querySelectorAll('.al-sahara-admin-tabs .nav-link').forEach(function (b) {
    b.addEventListener('click', function () { mostrarTab(b.dataset.tab); });
  });
  document.querySelectorAll('[data-recargar]').forEach(function (b) {
    b.addEventListener('click', function () { cargadores[b.dataset.recargar](); });
  });

  // ---------------------------------------------------------------- pedidos y despacho
  async function cambiarEstado(p, estado, texto) {
    try { await api('/orders/' + p.id + '/status', { method: 'PATCH', body: JSON.stringify({ estado: estado }) }); ok('Pedido ' + codigo(p.id) + ': ' + texto + '.'); recargarPedidos(); }
    catch (err) { error(err); }
  }
  async function despachar(p) {
    var conductor = (prompt('¿Quién lleva el pedido ' + codigo(p.id) + '? (nombre del conductor)') || '').trim();
    if (!conductor) return;
    try { await api('/dispatch/' + p.id, { method: 'PATCH', body: JSON.stringify({ estado: 'EN_CAMINO', conductor: conductor }) }); ok('Pedido ' + codigo(p.id) + ' en camino con ' + conductor + '.'); recargarPedidos(); }
    catch (err) { error(err); }
  }
  async function entregarDespacho(p) {
    try { await api('/dispatch/' + p.id, { method: 'PATCH', body: JSON.stringify({ estado: 'ENTREGADO' }) }); ok('Pedido ' + codigo(p.id) + ' entregado.'); recargarPedidos(); }
    catch (err) { error(err); }
  }
  async function anular(p) {
    var motivo = (prompt('Motivo de la anulación del pedido ' + codigo(p.id) + ' (mínimo 5 caracteres):') || '').trim();
    if (!motivo) return;
    if (motivo.length < 5) { error({ message: 'El motivo debe tener al menos 5 caracteres.' }); return; }
    try {
      var r = await api('/orders/' + p.id + '/cancel', { method: 'POST', body: JSON.stringify({ motivo: motivo }) });
      ok('Pedido ' + codigo(p.id) + ' anulado.' + (r && r.requiereReembolso ? ' Estaba pagado: hay que gestionar el reembolso.' : ''));
      recargarPedidos();
    } catch (err) { error(err); }
  }

  function acciones(p) {
    var a = [];
    if (p.estado === 'PAGADO') a.push(boton('Pasar a preparación', 'btn-al-sahara-primario', function () { return cambiarEstado(p, 'EN_PREPARACION', 'en preparación'); }));
    if (p.estado === 'EN_PREPARACION') a.push(boton('Marcar listo', 'btn-al-sahara-primario', function () { return cambiarEstado(p, 'LISTO', 'listo'); }));
    if (p.estado === 'LISTO' && p.tipo === 'DELIVERY') a.push(boton('Despachar', 'btn-al-sahara-primario', function () { return despachar(p); }));
    if (p.estado === 'LISTO' && p.tipo === 'LOCAL') a.push(boton('Entregar en el local', 'btn-al-sahara-primario', function () { return cambiarEstado(p, 'ENTREGADO', 'entregado'); }));
    if (p.estado === 'EN_CAMINO') a.push(boton('Marcar entregado', 'btn-al-sahara-primario', function () { return entregarDespacho(p); }));
    if (['CREADO', 'PAGADO', 'EN_PREPARACION'].indexOf(p.estado) !== -1) a.push(boton('Anular', 'btn-outline-danger', function () { return anular(p); }));
    return grupo.apply(null, a);
  }

  function tarjetaPedido(p) {
    var card = el('article', 'al-sahara-admin-order');
    var cab = el('div', 'd-flex flex-wrap justify-content-between align-items-start gap-2 mb-1');
    var titulo = el('div');
    titulo.append(el('strong', null, 'Pedido ' + codigo(p.id) + ' '), badge(p.estado));
    if (p.requiereReembolso) titulo.append(' ', el('span', 'badge text-bg-danger', 'Requiere reembolso'));
    cab.append(titulo, el('strong', 'al-sahara-total fs-6', clp.format(p.total)));
    card.append(cab);

    var datos = [fecha(p.creadoEn), p.tipo === 'DELIVERY' ? 'Despacho' : 'En el local'];
    if (p.cliente) datos.push(p.cliente.nombre + (p.cliente.telefono ? ' · ' + p.cliente.telefono : ''));
    card.append(el('div', 'small text-muted', datos.join(' · ')));
    if (p.direccionEntrega) card.append(el('div', 'small', 'Entrega: ' + p.direccionEntrega + ', ' + (p.comuna || '')));
    if (p.despacho && p.despacho.conductor) card.append(el('div', 'small', 'Conductor: ' + p.despacho.conductor));
    card.append(el('div', 'small mt-1', p.items.map(function (i) { return i.cantidad + '× ' + i.nombre; }).join(', ')));
    if (p.comentario) card.append(el('div', 'small fst-italic', 'Comentario: ' + p.comentario));
    if (p.motivoAnulacion) card.append(el('div', 'small text-danger', 'Motivo de anulación: ' + p.motivoAnulacion));
    if (p.boleta) card.append(el('div', 'small text-muted', 'Boleta N° ' + p.boleta.numero));
    var a = acciones(p);
    if (a.childNodes.length) { a.classList.add('mt-2'); card.append(a); }
    return card;
  }

  function pintarPedidos(cont, lista, textoVacio) {
    cont.textContent = '';
    if (!lista.length) { vacio(cont, textoVacio); return; }
    lista.forEach(function (p) { cont.append(tarjetaPedido(p)); });
  }

  cargadores.pedidos = async function () {
    var cont = document.getElementById('lista-pedidos');
    var estado = document.getElementById('f-pedidos').value;
    cargando(cont);
    try {
      var lista = await api('/orders?limit=50' + (estado ? '&estado=' + encodeURIComponent(estado) : ''));
      pintarPedidos(cont, lista, 'No hay pedidos en este estado.');
    } catch (err) { vacio(cont, ''); error(err); }
  };
  cargadores.despacho = async function () {
    var cont = document.getElementById('lista-despacho');
    cargando(cont);
    try {
      var lista = await api('/dispatch?estado=' + encodeURIComponent(document.getElementById('f-despacho').value));
      pintarPedidos(cont, lista, 'No hay despachos en este estado.');
    } catch (err) { vacio(cont, ''); error(err); }
  };
  // Después de una acción se refresca la pestaña de pedidos y, si ya se abrió, la de despacho
  function recargarPedidos() { cargadores.pedidos(); if (cargadas.despacho) cargadores.despacho(); }
  document.getElementById('f-pedidos').addEventListener('change', function () { cargadores.pedidos(); });
  document.getElementById('f-despacho').addEventListener('change', function () { cargadores.despacho(); });

  // ---------------------------------------------------------------- reservas
  async function cambiarReserva(r, estado, texto) {
    try { await api('/reservations/' + r.id, { method: 'PATCH', body: JSON.stringify({ estado: estado }) }); ok('Reserva de ' + r.nombre + ' ' + texto + '. Se le avisó por correo.'); cargadores.reservas(); }
    catch (err) { error(err); }
  }
  cargadores.reservas = async function () {
    var cont = document.getElementById('lista-reservas');
    var estado = document.getElementById('f-reservas').value;
    cargando(cont);
    try {
      var lista = await api('/reservations?limit=100' + (estado ? '&estado=' + encodeURIComponent(estado) : ''));
      if (!lista.length) { vacio(cont, 'No hay reservas en este estado.'); return; }
      var t = tabla(['Fecha y hora', 'Nombre', 'Personas', 'Correo', 'Mensaje', 'Estado', 'Acciones']);
      lista.forEach(function (r) {
        t.body.append(fila([fecha(r.fechaHora), r.nombre, r.personas, r.email, r.mensaje || '—', badge(r.estado), grupo(
          r.estado === 'PENDIENTE' ? boton('Confirmar', 'btn-al-sahara-primario', function () { return cambiarReserva(r, 'CONFIRMADA', 'confirmada'); }) : null,
          r.estado === 'PENDIENTE' ? boton('Rechazar', 'btn-outline-danger', function () { return cambiarReserva(r, 'RECHAZADA', 'rechazada'); }) : null,
          r.estado === 'PENDIENTE' || r.estado === 'CONFIRMADA' ? boton('Cancelar', 'btn-outline-secondary', function () {
            return confirm('¿Cancelar la reserva de ' + r.nombre + '?') ? cambiarReserva(r, 'CANCELADA', 'cancelada') : null;
          }) : null)]));
      });
      cont.textContent = ''; cont.append(t.wrap);
    } catch (err) { vacio(cont, ''); error(err); }
  };
  document.getElementById('f-reservas').addEventListener('change', function () { cargadores.reservas(); });

  // ---------------------------------------------------------------- productos
  var formProd = document.getElementById('form-producto');
  var editandoProducto = null;

  function abrirFormProducto(p) {
    editandoProducto = p || null;
    formProd.reset();
    formProd.querySelectorAll('.is-invalid').forEach(function (x) { x.classList.remove('is-invalid'); });
    document.getElementById('form-producto-titulo').textContent = p ? 'Editar ' + p.nombre : 'Nuevo producto';
    var f = formProd.elements;
    f.slug.readOnly = !!p;
    if (p) {
      f.nombre.value = p.nombre; f.slug.value = p.slug; f.categoria.value = p.categoria; f.precio.value = p.precio;
      f.stock.value = p.stock; f.imagen.value = p.imagen || ''; f.descripcion.value = p.descripcion || '';
      f.disponible.checked = !!p.habilitado; f.popular.checked = !!p.popular;
    } else { f.stock.value = 0; f.disponible.checked = true; }
    formProd.classList.remove('d-none');
    f.nombre.focus();
  }
  document.getElementById('btn-nuevo-producto').addEventListener('click', function () { abrirFormProducto(null); });
  document.getElementById('btn-cancelar-producto').addEventListener('click', function () { formProd.classList.add('d-none'); });

  formProd.addEventListener('submit', async function (e) {
    e.preventDefault();
    var f = formProd.elements;
    formProd.querySelectorAll('.is-invalid').forEach(function (x) { x.classList.remove('is-invalid'); });
    var invalidos = ['nombre', 'slug', 'precio', 'stock'].filter(function (k) { return !f[k].checkValidity(); });
    invalidos.forEach(function (k) { f[k].classList.add('is-invalid'); });
    if (invalidos.length) { error({ message: 'Revisa los campos marcados.' }); return; }
    var body = {
      slug: f.slug.value.trim(), nombre: f.nombre.value.trim(), categoria: f.categoria.value, precio: Number(f.precio.value),
      stock: Number(f.stock.value), descripcion: f.descripcion.value.trim(), imagen: f.imagen.value.trim() || null,
      disponible: f.disponible.checked, popular: f.popular.checked
    };
    try {
      if (editandoProducto) await api('/products/' + editandoProducto.id, { method: 'PUT', body: JSON.stringify(body) });
      else await api('/products', { method: 'POST', body: JSON.stringify(body) });
      formProd.classList.add('d-none');
      ok(editandoProducto ? 'Producto actualizado.' : 'Producto creado. Ya aparece en el menú.');
      cargadores.productos();
    } catch (err) { marcarCampos(formProd, err.fields); error(err); }
  });

  async function cambiarDisponibilidad(p, disponible, stock) {
    var body = { disponible: disponible };
    if (stock !== undefined) body.stock = stock;
    try {
      await api('/products/' + p.id + '/availability', { method: 'PATCH', body: JSON.stringify(body) });
      ok(p.nombre + (stock !== undefined ? ': stock actualizado a ' + stock + '.' : disponible ? ' vuelve a estar disponible en el menú.' : ' pausado: aparece como agotado en el menú.'));
      cargadores.productos();
    } catch (err) { error(err); }
  }

  cargadores.productos = async function () {
    var cont = document.getElementById('lista-productos');
    var cat = document.getElementById('f-productos').value;
    cargando(cont);
    try {
      var lista = await api('/admin/products?limit=100' + (cat ? '&categoria=' + encodeURIComponent(cat) : ''));
      if (!lista.length) { vacio(cont, 'No hay productos en esta categoría.'); return; }
      var t = tabla(['Producto', 'Categoría', 'Precio', 'Hoy', 'Stock', 'Estado', 'Acciones']);
      lista.forEach(function (p) {
        // 'habilitado' es el interruptor del personal; 'disponible' además exige stock > 0
        var hoy = p.promocion ? el('span', null, clp.format(p.precioFinal) + ' (' + p.promocion.titulo + ')') : '—';
        var estado = !p.activo ? el('span', 'badge text-bg-dark', 'De baja')
          : !p.habilitado ? el('span', 'badge text-bg-secondary', 'Pausado')
          : p.stock === 0 ? el('span', 'badge text-bg-warning', 'Sin stock')
          : el('span', 'badge text-bg-success', 'Disponible');
        var acc = !p.activo ? el('span', 'small text-muted', 'Dado de baja') : grupo(
          boton(p.habilitado ? 'Pausar' : 'Activar', 'btn-outline-secondary', function () { return cambiarDisponibilidad(p, !p.habilitado); }),
          boton('Stock', 'btn-outline-secondary', function () {
            var v = prompt('Nuevo stock para ' + p.nombre + ':', p.stock);
            if (v === null) return;
            var n = Number(v);
            if (!Number.isInteger(n) || n < 0 || n > 100000) { error({ message: 'El stock debe ser un número entero entre 0 y 100.000.' }); return; }
            return cambiarDisponibilidad(p, p.habilitado, n);   // cambiar el stock no toca la pausa manual
          }),
          esAdmin() ? boton('Editar', 'btn-al-sahara-secundario', function () { abrirFormProducto(p); }) : null,
          esAdmin() ? boton('Dar de baja', 'btn-outline-danger', function () {
            if (!confirm('¿Dar de baja "' + p.nombre + '"? Deja de aparecer en el menú. Los pedidos anteriores no cambian.')) return;
            return api('/products/' + p.id, { method: 'DELETE' }).then(function () { ok(p.nombre + ' dado de baja.'); cargadores.productos(); }, error);
          }) : null);
        t.body.append(fila([p.nombre, p.categoria, clp.format(p.precio), hoy, p.stock, estado, acc]));
      });
      cont.textContent = ''; cont.append(t.wrap);
    } catch (err) { vacio(cont, ''); error(err); }
  };
  document.getElementById('f-productos').addEventListener('change', function () { cargadores.productos(); });

  // ---------------------------------------------------------------- clientes
  var formCli = document.getElementById('form-cliente');
  var ficha = document.getElementById('ficha-cliente');
  var editandoCliente = null;
  var SEXO = { F: 'Femenino', M: 'Masculino', O: 'Otro' };

  function abrirFormCliente(c) {
    editandoCliente = c || null;
    formCli.reset();
    formCli.querySelectorAll('.is-invalid').forEach(function (x) { x.classList.remove('is-invalid'); });
    formCli.querySelectorAll('.solo-alta').forEach(function (x) { x.classList.toggle('d-none', !!c); });
    document.getElementById('form-cliente-titulo').textContent = c ? 'Editar ' + c.nombre : 'Nuevo cliente';
    document.getElementById('form-cliente-ayuda').textContent = c ? 'El RUN y el correo no se cambian desde aquí.'
      : 'Registro en el local: el cliente no necesita cuenta. Correo y dirección son opcionales.';
    if (c) {
      var f = formCli.elements;
      f.nombre.value = c.nombre || ''; f.fechaNacimiento.value = c.fechaNacimiento || ''; f.sexo.value = c.sexo || 'O'; f.telefono.value = c.telefono || '';
    }
    ficha.classList.add('d-none');
    formCli.classList.remove('d-none');
    formCli.elements[c ? 'nombre' : 'run'].focus();
  }
  document.getElementById('btn-nuevo-cliente').addEventListener('click', function () { abrirFormCliente(null); });
  document.getElementById('btn-cancelar-cliente').addEventListener('click', function () { formCli.classList.add('d-none'); });

  formCli.addEventListener('submit', async function (e) {
    e.preventDefault();
    var f = formCli.elements;
    formCli.querySelectorAll('.is-invalid').forEach(function (x) { x.classList.remove('is-invalid'); });
    var reglas = {
      nombre: f.nombre.value.trim().split(/\s+/).length >= 2,
      fechaNacimiento: !!f.fechaNacimiento.value || !!editandoCliente,
      telefono: /^\+?\d{9,12}$/.test(f.telefono.value.replace(/\s/g, ''))
    };
    if (!editandoCliente) reglas.run = validarRun(f.run.value);
    var malos = Object.keys(reglas).filter(function (k) { return !reglas[k]; });
    malos.forEach(function (k) { f[k].classList.add('is-invalid'); });
    if (malos.length) { error({ message: 'Revisa estos campos: ' + malos.map(function (k) { return CAMPOS[k]; }).join(', ') + '.' }); return; }

    var body = { nombre: f.nombre.value.trim(), sexo: f.sexo.value, telefono: f.telefono.value.trim() };
    if (f.fechaNacimiento.value) body.fechaNacimiento = f.fechaNacimiento.value;
    try {
      if (editandoCliente) {
        await api('/clients/' + editandoCliente.id, { method: 'PUT', body: JSON.stringify(body) });
        ok('Datos de ' + body.nombre + ' actualizados.');
      } else {
        body.run = f.run.value.trim();
        // Los opcionales solo se envían si se llenaron (el backend los valida cuando vienen)
        ['email', 'direccion', 'comuna', 'provincia', 'region'].forEach(function (k) { if (f[k].value.trim()) body[k] = f[k].value.trim(); });
        await api('/clients', { method: 'POST', body: JSON.stringify(body) });
        ok('Cliente ' + body.nombre + ' registrado.');
      }
      formCli.classList.add('d-none');
      cargadores.clientes();
    } catch (err) { marcarCampos(formCli, err.fields); error(err); }
  });

  async function verCliente(id) {
    try {
      var c = await api('/clients/' + id);
      ficha.textContent = '';
      ficha.append(el('h2', 'h5', c.nombre));
      [['RUN', c.run], ['Correo', c.email || '—'], ['Teléfono', c.telefono || '—'], ['Sexo', SEXO[c.sexo] || '—'], ['Fecha de nacimiento', c.fechaNacimiento || '—']]
        .forEach(function (par) { var p = el('div', 'small'); p.append(el('strong', null, par[0] + ': '), par[1]); ficha.append(p); });
      ficha.append(el('div', 'small fw-semibold mt-2', 'Direcciones'));
      if (!c.direcciones.length) ficha.append(el('div', 'small text-muted', 'Sin direcciones registradas.'));
      c.direcciones.forEach(function (d) {
        ficha.append(el('div', 'small', (d.principal ? '★ ' : '') + d.alias + ': ' + d.direccion + ', ' + d.comuna + ', ' + d.region));
      });
      var acc = grupo(
        esAdmin() ? boton('Editar', 'btn-al-sahara-secundario', function () { abrirFormCliente(c); }) : null,
        esAdmin() ? boton('Dar de baja', 'btn-outline-danger', function () {
          if (!confirm('¿Dar de baja a ' + c.nombre + '? Se borran sus datos personales y su cuenta. Los pedidos se conservan.')) return;
          return api('/clients/' + c.id, { method: 'DELETE' }).then(function () { ok('Cliente dado de baja y anonimizado.'); ficha.classList.add('d-none'); cargadores.clientes(); }, error);
        }) : null,
        boton('Cerrar', 'btn-outline-secondary', function () { ficha.classList.add('d-none'); }));
      acc.classList.add('mt-3');
      ficha.append(acc);
      formCli.classList.add('d-none');
      ficha.classList.remove('d-none');
      ficha.scrollIntoView({ behavior: 'smooth', block: 'start' });
    } catch (err) { error(err); }
  }

  cargadores.clientes = async function () {
    var cont = document.getElementById('lista-clientes');
    var q = document.getElementById('f-clientes').value.trim();
    cargando(cont);
    try {
      var lista = await api('/clients?limit=50' + (q ? '&q=' + encodeURIComponent(q) : ''));
      if (!lista.length) { vacio(cont, q ? 'No encontramos clientes con "' + q + '".' : 'Todavía no hay clientes.'); return; }
      var t = tabla(['Nombre', 'RUN', 'Correo', 'Cuenta web', '']);
      lista.forEach(function (c) {
        t.body.append(fila([c.nombre, c.run, c.email || '—', c.conCuenta ? 'Sí' : 'No (registro en local)',
          boton('Ver ficha', 'btn-al-sahara-secundario', function () { return verCliente(c.id); })]));
      });
      cont.textContent = ''; cont.append(t.wrap);
    } catch (err) { vacio(cont, ''); error(err); }
  };
  document.getElementById('buscar-clientes').addEventListener('submit', function (e) { e.preventDefault(); cargadores.clientes(); });

  // ---------------------------------------------------------------- usuarios (solo administrador)
  var ROLES = { cliente: 'Cliente', cajero: 'Cajero', administrador: 'Administrador' };
  cargadores.usuarios = async function () {
    var cont = document.getElementById('lista-usuarios');
    cargando(cont);
    try {
      var lista = await api('/users?limit=100');
      var t = tabla(['Correo', 'Rol', 'Correo verificado']);
      lista.forEach(function (u) { t.body.append(fila([u.email, ROLES[u.role] || u.role, u.email_verified ? 'Sí' : 'Pendiente'])); });
      cont.textContent = ''; cont.append(t.wrap);
    } catch (err) { vacio(cont, ''); error(err); }
  };

  // ---------------------------------------------------------------- reporte de ventas (solo administrador)
  function isoLocal(d) { return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0'); }
  var hoy = new Date(), hace30 = new Date(); hace30.setDate(hoy.getDate() - 30);
  document.getElementById('v-desde').value = isoLocal(hace30);
  document.getElementById('v-hasta').value = isoLocal(hoy);

  function cifra(titulo, valor) {
    var c = el('div', 'al-sahara-admin-kpi');
    c.append(el('div', 'small text-muted', titulo), el('div', 'fs-4 fw-semibold', valor));
    return c;
  }
  cargadores.ventas = async function () {
    var cont = document.getElementById('reporte-ventas');
    var desde = document.getElementById('v-desde').value, hasta = document.getElementById('v-hasta').value;
    if (!desde || !hasta || desde > hasta) { error({ message: 'Elige un rango válido: "Desde" debe ser anterior o igual a "Hasta".' }); return; }
    cargando(cont);
    try {
      var r = await api('/reports/sales?desde=' + desde + '&hasta=' + hasta);
      cont.textContent = '';
      var kpis = el('div', 'd-flex flex-wrap gap-3 mb-4');
      kpis.append(cifra('Ventas', clp.format(r.total)), cifra('Pedidos pagados', String(r.pedidos)), cifra('Ticket promedio', clp.format(r.ticketPromedio)));
      cont.append(kpis);
      if (!r.pedidos) { cont.append(el('p', 'text-muted mb-0', 'No hubo ventas pagadas en este rango.')); return; }

      cont.append(el('h2', 'h6', 'Platos más vendidos'));
      var tp = tabla(['Plato', 'Unidades', 'Total']);
      r.topPlatos.forEach(function (p) { tp.body.append(fila([p.nombre, p.unidades, clp.format(p.total)])); });
      cont.append(tp.wrap);

      cont.append(el('h2', 'h6 mt-3', 'Por tipo de entrega'));
      var tt = tabla(['Tipo', 'Pedidos', 'Total']);
      r.porTipo.forEach(function (x) { tt.body.append(fila([x.tipo === 'DELIVERY' ? 'Despacho' : 'En el local', x.pedidos, clp.format(x.total)])); });
      cont.append(tt.wrap);

      cont.append(el('h2', 'h6 mt-3', 'Por día'));
      var td = tabla(['Fecha', 'Pedidos', 'Total']);
      r.porDia.slice().reverse().forEach(function (x) { td.body.append(fila([x.fecha, x.pedidos, clp.format(x.total)])); });
      cont.append(td.wrap);
    } catch (err) { vacio(cont, ''); error(err); }
  };
  document.getElementById('form-ventas').addEventListener('submit', function (e) { e.preventDefault(); cargadores.ventas(); });

  // ---------------------------------------------------------------- inicio: ¿quién está conectado?
  (async function () {
    try {
      var s = await api('/auth/session');
      if (!s || !s.authenticated) { location.href = 'login.php?next=admin.php'; return; }
      rol = s.role;
      if (rol !== 'cajero' && rol !== 'administrador') { document.getElementById('sin-permiso').classList.remove('d-none'); return; }
      var r = document.getElementById('rol');
      r.textContent = esAdmin() ? 'Administrador' : 'Cajero';
      r.classList.remove('d-none');
      document.querySelectorAll('.solo-admin').forEach(function (x) { x.classList.toggle('d-none', !esAdmin()); });
      document.getElementById('panel').classList.remove('d-none');
      mostrarTab('pedidos');
    } catch (err) { error(err); }
  })();
})();
