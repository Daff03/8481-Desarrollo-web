<section id="menu" class="al-sahara-menu">
  <div class="container px-4 px-lg-5">

    <div class="text-center mb-5 al-sahara-reveal">
      <span class="al-sahara-eyebrow d-block">— Nuestra Carta —</span>
      <h2 class="al-sahara-menu-title">Menú del Restaurante</h2>
    </div>

    <ul class="nav justify-content-center gap-2 mb-5 al-sahara-menu-tabs al-sahara-reveal" id="menuTabs" role="tablist">
      <li class="nav-item">
        <button class="nav-link active al-sahara-tab-btn" data-category="entradas" role="tab" aria-selected="true">Entradas</button>
      </li>
      <li class="nav-item">
        <button class="nav-link al-sahara-tab-btn" data-category="carnes" role="tab" aria-selected="false">Carnes</button>
      </li>
      <li class="nav-item">
        <button class="nav-link al-sahara-tab-btn" data-category="vegetarianos" role="tab" aria-selected="false">Vegetarianos</button>
      </li>
      <li class="nav-item">
        <button class="nav-link al-sahara-tab-btn" data-category="postres" role="tab" aria-selected="false">Postres</button>
      </li>
    </ul>

    <p class="text-center text-muted small mb-4">Agrega platos al carrito y confirma tu pedido con entrega a domicilio gratis (radio de 3 km).</p>

    <!-- Los platos, precios y promociones vienen del servicio de inventario (GET /products) y los pinta js/menu.js.
         Aquí no se escribe ningún plato ni precio: la base de datos es la única fuente. -->
    <p id="menuEstado" class="text-center text-muted" role="status">Cargando el menú…</p>
    <div class="row row-cols-1 row-cols-md-3 g-4" id="menuGrid" aria-live="polite"></div>

  </div>
</section>