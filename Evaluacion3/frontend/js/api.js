// Cliente del API Gateway. La sesión viaja en cookie HttpOnly (la fija el gateway); aquí no se guarda ningún token.
var API_BASE = 'http://localhost:8000/api/v1';

// Mensajes por código. Dicen qué puede hacer la persona, sin exponer detalles internos.
var ERRORES = {
  400: 'Algunos datos no tienen el formato esperado. Revísalos e inténtalo de nuevo.',
  401: 'Tu sesión expiró o no has iniciado sesión. Ingresa nuevamente para continuar.',
  403: 'Tu cuenta no tiene permiso para realizar esta acción.',
  404: 'No encontramos lo que buscas. Puede que ya no exista o que el enlace esté incompleto.',
  405: 'Esta acción no está disponible.',
  409: 'No se pudo completar porque los datos cambiaron o ya existen. Actualiza la página e inténtalo de nuevo.',
  413: 'La información enviada es demasiado grande.',
  422: 'No se pudo completar por una regla del restaurante.',
  429: 'Hiciste muchos intentos seguidos. Espera un momento e inténtalo de nuevo.'
};

// Nombre legible de cada campo que valida el backend (para "Revisa estos campos: …").
var CAMPOS = {
  run: 'RUN', nombre: 'Nombre', email: 'Correo', password: 'Contraseña', telefono: 'Teléfono',
  fechaNacimiento: 'Fecha de nacimiento', sexo: 'Sexo', direccion: 'Dirección', comuna: 'Comuna', provincia: 'Provincia',
  region: 'Región', alias: 'Nombre de la dirección', motivo: 'Motivo', conductor: 'Conductor', precio: 'Precio',
  stock: 'Stock', slug: 'Identificador', categoria: 'Categoría', descripcion: 'Descripción', imagen: 'Imagen',
  personas: 'Personas', fechaHora: 'Fecha y hora', mensaje: 'Mensaje', items: 'Productos', cantidad: 'Cantidad',
  estado: 'Estado', comentario: 'Comentario', desde: 'Desde', hasta: 'Hasta'
};

// Textos del backend que se reemplazan por uno más claro, sin decir si el duplicado es el correo o el RUN
// (decirlo permitiría averiguar qué correos o RUN están registrados).
var DUPLICADO = 'No pudimos usar estos datos porque ya están asociados a otra cuenta. Si ya te registraste, inicia sesión.';
var REEMPLAZOS = { 'Dato ya registrado': DUPLICADO, 'Correo ya registrado': DUPLICADO };

// Error 422 de validación: el backend manda una lista [{loc, msg, type}]. Se arma "Revisa estos campos: Teléfono (Teléfono no válido)".
// Solo se muestran los textos propios del proyecto (validadores en español); los genéricos en inglés se reemplazan por "no es válido".
function errorDeValidacion(lista) {
  var campos = [], partes = [];
  lista.forEach(function (e) {
    var loc = Array.isArray(e.loc) ? e.loc.filter(function (x) { return typeof x === 'string' && x !== 'body'; }) : [];
    var campo = loc[loc.length - 1];
    if (!campo || campos.indexOf(campo) !== -1) return;
    campos.push(campo);
    var propio = e.type === 'value_error' && typeof e.msg === 'string' ? e.msg.replace(/^Value error,\s*/, '') : '';
    var nombre = CAMPOS[campo] || 'Un campo';
    if (!propio) partes.push(nombre + ': revisa el formato');
    else if (propio.toLowerCase().indexOf(nombre.toLowerCase()) === 0) partes.push(propio);   // "Teléfono no válido"
    else partes.push(nombre + ': ' + propio.charAt(0).toLowerCase() + propio.slice(1));        // "Fecha de nacimiento: debes ser mayor de edad"
  });
  if (!partes.length) return { message: ERRORES[400], fields: [] };
  return { message: 'Revisa estos datos. ' + partes.slice(0, 4).join('. ') + '.', fields: campos };
}

async function api(path, opts) {
  opts = opts || {};
  var res;
  try {
    res = await fetch(API_BASE + path, Object.assign({ credentials: 'include', headers: { 'Content-Type': 'application/json' } }, opts));
  } catch (e) {
    throw { status: 0, message: 'No hay conexión con el servidor. Revisa tu Internet e inténtalo de nuevo.', fields: [] };
  }
  var data = null;
  try { data = await res.json(); } catch (e) {}
  if (!res.ok) {
    var msg = ERRORES[res.status] || 'Hubo un problema. Intenta nuevamente.';
    var fields = [];
    var detalle = data && data.detail;
    if (res.status === 422 && Array.isArray(detalle)) {
      var v = errorDeValidacion(detalle); msg = v.message; fields = v.fields;
    } else if ((res.status === 409 || res.status === 422) && typeof detalle === 'string') {
      // Reglas del negocio (fuera de zona, sin stock, estado del pedido…): el texto del backend es seguro y más útil que el genérico
      msg = REEMPLAZOS[detalle] || detalle;
    } else if (res.status >= 500) {
      // Falla del servidor: no se muestra el detalle interno, solo un código para que soporte encuentre el caso en los registros
      msg = 'El servicio no está disponible en este momento. Inténtalo en unos minutos.';
      if (data && data.correlation_id) msg += ' Código de referencia: ' + String(data.correlation_id).slice(0, 16) + '.';
    }
    throw { status: res.status, message: msg, fields: fields };
  }
  return data;
}

function showAlert(id, msg, ok) {
  var el = document.getElementById(id);
  el.textContent = msg;
  el.className = 'alert ' + (ok ? 'alert-success' : 'alert-danger');
}

// Marca en rojo los campos que el backend rechazó (err.fields) dentro de un formulario.
function marcarCampos(form, fields) {
  (fields || []).forEach(function (f) {
    var campo = form && form.elements[f];
    if (campo && campo.classList) campo.classList.add('is-invalid');
  });
}

function validarRun(run) {
  run = String(run).replace(/[.\s]/g, '').toUpperCase();
  var m = /^(\d{7,8})-([\dK])$/.exec(run);
  if (!m) return false;
  var suma = 0, mult = 2;
  for (var i = m[1].length - 1; i >= 0; i--) { suma += parseInt(m[1][i], 10) * mult; mult = mult === 7 ? 2 : mult + 1; }
  var dv = 11 - (suma % 11);
  dv = dv === 11 ? '0' : dv === 10 ? 'K' : String(dv);
  return dv === m[2];
}
