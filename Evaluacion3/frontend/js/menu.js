// ---------- Carrito (solo ids y cantidades; el servidor calcula precios y totales) ----------
// Va primero y en su propio bloque: si falla otra parte de este archivo, el carrito igual funciona.
(function () {
  var KEY = 'alSaharaCart';

  function leer() {
    try { return JSON.parse(localStorage.getItem(KEY) || '{}'); } catch (e) { return {}; }
  }

  function actualizarContador() {
    var n = 0, c = leer();
    Object.keys(c).forEach(function (k) { n += c[k]; });
    var el = document.getElementById('cartCount');
    if (el) el.textContent = n;
  }

  document.addEventListener('click', function (e) {
    var b = e.target.closest('.al-sahara-add');
    if (!b) return;
    var cart = leer();
    cart[b.dataset.id] = Math.min((cart[b.dataset.id] || 0) + 1, 20);
    try {
      localStorage.setItem(KEY, JSON.stringify(cart));
    } catch (err) {
      console.error('No se pudo guardar el carrito:', err);
      return;
    }
    actualizarContador();
    window.dispatchEvent(new Event('cart:changed'));
    b.textContent = 'Agregado ✓';
    setTimeout(function () { b.textContent = 'Agregar'; }, 1200);
  });

  actualizarContador();
})();

// ---------- Menú: se arma con el catálogo del servidor (GET /products) ----------
// Platos, precios y promociones vienen solo de la base de datos: el HTML no tiene ningún plato escrito a mano.
// Todo el texto se inserta con textContent (nunca innerHTML), así un nombre o descripción no puede inyectar código.
(function () {
  var grid = document.getElementById('menuGrid');
  var estado = document.getElementById('menuEstado');
  var tabs = document.querySelectorAll('.al-sahara-tab-btn');
  if (!grid) return;
  var clp = new Intl.NumberFormat('es-CL', { style: 'currency', currency: 'CLP', maximumFractionDigits: 0 });

  var revealObserver = new IntersectionObserver(function (entries) {
    entries.forEach(function (entry) {
      if (entry.isIntersecting) {
        entry.target.classList.add('is-visible');
        revealObserver.unobserve(entry.target);
      }
    });
  }, { threshold: 0.15 });
  document.querySelectorAll('#menu .al-sahara-reveal').forEach(function (el) { revealObserver.observe(el); });

  function categoriaActiva() {
    var t = document.querySelector('.al-sahara-tab-btn.active');
    return t ? t.getAttribute('data-category') : 'entradas';
  }

  function showCategory(category) {
    grid.querySelectorAll('.al-sahara-dish').forEach(function (dish) {
      dish.classList.toggle('d-none', dish.getAttribute('data-category') !== category);
    });
  }

  tabs.forEach(function (tab) {
    tab.addEventListener('click', function () {
      tabs.forEach(function (t) {
        t.classList.remove('active');
        t.setAttribute('aria-selected', 'false');
      });
      tab.classList.add('active');
      tab.setAttribute('aria-selected', 'true');
      showCategory(tab.getAttribute('data-category'));
    });
  });

  function el(tag, clase, texto) {
    var e = document.createElement(tag);
    if (clase) e.className = clase;
    if (texto !== undefined) e.textContent = texto;
    return e;
  }

  function tarjeta(p) {
    var col = el('div', 'col al-sahara-dish');
    col.setAttribute('data-category', p.categoria);
    var card = el('div', 'card h-100 border-0 al-sahara-dish-card');

    var foto = el('div', 'al-sahara-dish-img');
    if (p.imagen) {
      var img = el('img', 'al-sahara-dish-photo');
      img.src = p.imagen; img.alt = p.nombre; img.width = 900; img.height = 600; img.loading = 'lazy';
      foto.append(img);
    }
    if (p.promocion) foto.append(el('span', 'badge al-sahara-dish-tag al-sahara-dish-tag-promo', '−' + p.promocion.descuentoPct + '% ' + p.promocion.titulo));
    else if (p.popular) foto.append(el('span', 'badge al-sahara-dish-tag', 'Popular'));

    var body = el('div', 'card-body d-flex flex-column');
    body.append(el('h5', 'card-title al-sahara-dish-name', p.nombre), el('p', 'card-text small al-sahara-dish-desc', p.descripcion));

    var pie = el('div', 'd-flex justify-content-between align-items-center mt-auto gap-2');
    var precio = el('div', 'al-sahara-dish-precios');
    if (p.precioFinal < p.precio) {
      var antes = el('s', 'al-sahara-dish-price-old', clp.format(p.precio));
      antes.setAttribute('aria-label', 'Precio normal ' + clp.format(p.precio));
      precio.append(antes, el('span', 'al-sahara-dish-price', clp.format(p.precioFinal) + ' CLP'));
    } else {
      precio.append(el('span', 'al-sahara-dish-price', clp.format(p.precio) + ' CLP'));
    }

    var btn = el('button', 'btn btn-sm btn-al-sahara-primario al-sahara-add', p.disponible ? 'Agregar' : 'Agotado');
    btn.type = 'button';
    btn.dataset.id = p.slug; // el carrito guarda el slug y la cantidad; nunca el precio
    if (!p.disponible) { btn.disabled = true; btn.classList.remove('al-sahara-add'); }

    pie.append(precio, btn);
    body.append(pie);
    card.append(foto, body);
    col.append(card);
    return col;
  }

  api('/products')
    .then(function (lista) {
      grid.textContent = '';
      lista.forEach(function (p) { grid.append(tarjeta(p)); });
      showCategory(categoriaActiva());
      grid.querySelectorAll('.al-sahara-dish').forEach(function (d) { revealObserver.observe(d); });
      estado.classList.add('d-none');
    })
    .catch(function (err) {
      estado.textContent = 'No pudimos cargar el menú. ' + err.message;
      estado.classList.remove('text-muted');
      estado.classList.add('text-danger');
    });
})();
message.txt