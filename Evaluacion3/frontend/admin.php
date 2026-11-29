<?php $titulo = 'Panel del restaurante'; $base = 'index.php'; include 'components/head.php'; ?>
<main class="al-sahara-page">
  <div class="container" style="max-width: 1200px;">

    <h1 class="mb-1">Panel del restaurante</h1>
    <p class="text-muted mb-3">Pedidos, despacho, reservas, productos y clientes. <span id="rol" class="badge text-bg-dark d-none"></span></p>
    <div id="alerta" role="alert" aria-live="polite"></div>

    <!-- Se muestra si quien entra no es personal del restaurante (el gateway igual rechaza cada llamada con 403) -->
    <section id="sin-permiso" class="al-sahara-card d-none">
      <h2 class="h4">Esta sección es solo para el personal</h2>
      <p class="mb-0">Tu cuenta no tiene acceso al panel. Si eres cliente, revisa tus pedidos en <a href="cuenta.php">Mi cuenta</a>.</p>
    </section>

    <div id="panel" class="d-none">
      <ul class="nav nav-tabs al-sahara-admin-tabs mb-4" role="tablist">
        <li class="nav-item"><button class="nav-link active" data-tab="pedidos" type="button" role="tab">Pedidos</button></li>
        <li class="nav-item"><button class="nav-link" data-tab="despacho" type="button" role="tab">Despacho</button></li>
        <li class="nav-item"><button class="nav-link" data-tab="reservas" type="button" role="tab">Reservas</button></li>
        <li class="nav-item"><button class="nav-link" data-tab="productos" type="button" role="tab">Productos</button></li>
        <li class="nav-item"><button class="nav-link" data-tab="clientes" type="button" role="tab">Clientes</button></li>
        <li class="nav-item solo-admin d-none"><button class="nav-link" data-tab="usuarios" type="button" role="tab">Usuarios</button></li>
        <li class="nav-item solo-admin d-none"><button class="nav-link" data-tab="ventas" type="button" role="tab">Reporte de ventas</button></li>
      </ul>

      <!-- Pedidos: cocina (S19, S29) y anulación con motivo (S21) -->
      <section class="al-sahara-card al-sahara-tab" id="tab-pedidos">
        <div class="d-flex flex-wrap gap-2 align-items-end mb-3">
          <div>
            <label class="form-label" for="f-pedidos">Estado</label>
            <select id="f-pedidos" class="form-select">
              <option value="">Todos</option>
              <option value="CREADO">Creado (sin pagar)</option>
              <option value="PAGADO" selected>Pagado</option>
              <option value="EN_PREPARACION">En preparación</option>
              <option value="LISTO">Listo</option>
              <option value="EN_CAMINO">En camino</option>
              <option value="ENTREGADO">Entregado</option>
              <option value="CANCELADO">Anulado</option>
            </select>
          </div>
          <button type="button" class="btn btn-al-sahara-secundario" data-recargar="pedidos">Actualizar</button>
        </div>
        <div id="lista-pedidos"></div>
      </section>

      <!-- Despacho: pedidos con entrega a domicilio (S27, S28) -->
      <section class="al-sahara-card al-sahara-tab d-none" id="tab-despacho">
        <div class="d-flex flex-wrap gap-2 align-items-end mb-3">
          <div>
            <label class="form-label" for="f-despacho">Estado</label>
            <select id="f-despacho" class="form-select">
              <option value="LISTO" selected>Listos para salir</option>
              <option value="EN_CAMINO">En camino</option>
              <option value="ENTREGADO">Entregados</option>
            </select>
          </div>
          <button type="button" class="btn btn-al-sahara-secundario" data-recargar="despacho">Actualizar</button>
        </div>
        <div id="lista-despacho"></div>
      </section>

      <!-- Reservas de mesa (S31, S32) -->
      <section class="al-sahara-card al-sahara-tab d-none" id="tab-reservas">
        <div class="d-flex flex-wrap gap-2 align-items-end mb-3">
          <div>
            <label class="form-label" for="f-reservas">Estado</label>
            <select id="f-reservas" class="form-select">
              <option value="PENDIENTE" selected>Pendientes</option>
              <option value="CONFIRMADA">Confirmadas</option>
              <option value="RECHAZADA">Rechazadas</option>
              <option value="CANCELADA">Canceladas</option>
              <option value="">Todas</option>
            </select>
          </div>
          <button type="button" class="btn btn-al-sahara-secundario" data-recargar="reservas">Actualizar</button>
        </div>
        <div id="lista-reservas"></div>
      </section>

      <!-- Productos: disponibilidad y stock (S16, S40); alta, edición y baja solo administrador (S14, S15, S17) -->
      <section class="al-sahara-card al-sahara-tab d-none" id="tab-productos">
        <div class="d-flex flex-wrap gap-2 align-items-end mb-3">
          <div>
            <label class="form-label" for="f-productos">Categoría</label>
            <select id="f-productos" class="form-select">
              <option value="">Todas</option>
              <option value="entradas">Entradas</option>
              <option value="carnes">Carnes</option>
              <option value="vegetarianos">Vegetarianos</option>
              <option value="postres">Postres</option>
            </select>
          </div>
          <button type="button" class="btn btn-al-sahara-secundario" data-recargar="productos">Actualizar</button>
          <button type="button" class="btn btn-al-sahara-primario solo-admin d-none" id="btn-nuevo-producto">Nuevo producto</button>
        </div>

        <form id="form-producto" class="row g-3 border rounded p-3 mb-4 d-none" novalidate>
          <h2 class="h5 col-12 mb-0" id="form-producto-titulo">Nuevo producto</h2>
          <div class="col-md-4">
            <label class="form-label" for="p-nombre">Nombre</label>
            <input class="form-control" id="p-nombre" name="nombre" required minlength="2" maxlength="80">
          </div>
          <div class="col-md-4">
            <label class="form-label" for="p-slug">Identificador (slug)</label>
            <input class="form-control" id="p-slug" name="slug" required pattern="[a-z0-9]+(-[a-z0-9]+)*" maxlength="60">
            <div class="form-text">Minúsculas y guiones, por ejemplo <code>te-de-menta</code>. No se cambia después: lo usan los carritos.</div>
          </div>
          <div class="col-md-4">
            <label class="form-label" for="p-categoria">Categoría</label>
            <select class="form-select" id="p-categoria" name="categoria" required>
              <option value="entradas">Entradas</option>
              <option value="carnes">Carnes</option>
              <option value="vegetarianos">Vegetarianos</option>
              <option value="postres">Postres</option>
            </select>
          </div>
          <div class="col-md-3">
            <label class="form-label" for="p-precio">Precio (CLP)</label>
            <input class="form-control" id="p-precio" name="precio" type="number" min="1" max="1000000" required>
          </div>
          <div class="col-md-3">
            <label class="form-label" for="p-stock">Stock</label>
            <input class="form-control" id="p-stock" name="stock" type="number" min="0" max="100000" required>
          </div>
          <div class="col-md-6">
            <label class="form-label" for="p-imagen">Imagen</label>
            <input class="form-control" id="p-imagen" name="imagen" maxlength="120" placeholder="assets/img/platos/nombre.jpg">
          </div>
          <div class="col-12">
            <label class="form-label" for="p-descripcion">Descripción</label>
            <textarea class="form-control" id="p-descripcion" name="descripcion" rows="2" maxlength="500"></textarea>
          </div>
          <div class="col-12 d-flex gap-4">
            <div class="form-check"><input class="form-check-input" type="checkbox" id="p-disponible" name="disponible" checked>
              <label class="form-check-label" for="p-disponible">Disponible</label></div>
            <div class="form-check"><input class="form-check-input" type="checkbox" id="p-popular" name="popular">
              <label class="form-check-label" for="p-popular">Marcar como popular</label></div>
          </div>
          <div class="col-12 d-flex gap-2">
            <button type="submit" class="btn btn-al-sahara-primario px-4">Guardar</button>
            <button type="button" class="btn btn-al-sahara-oscuro px-4" id="btn-cancelar-producto">Cancelar</button>
          </div>
        </form>

        <div id="lista-productos"></div>
      </section>

      <!-- Clientes: búsqueda y ficha (S09, S41); alta en local, edición y baja solo administrador (S10–S12) -->
      <section class="al-sahara-card al-sahara-tab d-none" id="tab-clientes">
        <form id="buscar-clientes" class="d-flex flex-wrap gap-2 align-items-end mb-3">
          <div class="flex-grow-1" style="max-width: 420px;">
            <label class="form-label" for="f-clientes">Buscar por nombre o RUN</label>
            <input id="f-clientes" class="form-control" maxlength="60" placeholder="Ej.: Pérez o 12345678-5">
          </div>
          <button type="submit" class="btn btn-al-sahara-secundario">Buscar</button>
          <button type="button" class="btn btn-al-sahara-primario solo-admin d-none" id="btn-nuevo-cliente">Nuevo cliente</button>
        </form>

        <form id="form-cliente" class="row g-3 border rounded p-3 mb-4 d-none" novalidate>
          <h2 class="h5 col-12 mb-0" id="form-cliente-titulo">Nuevo cliente</h2>
          <p class="col-12 small text-muted mb-0" id="form-cliente-ayuda">Registro en el local: el cliente no necesita cuenta. Correo y dirección son opcionales.</p>
          <div class="col-md-4 solo-alta">
            <label class="form-label" for="c-run">RUN</label>
            <input class="form-control" id="c-run" name="run" maxlength="14" placeholder="12345678-5">
          </div>
          <div class="col-md-8">
            <label class="form-label" for="c-nombre">Nombre y apellido</label>
            <input class="form-control" id="c-nombre" name="nombre" required minlength="3" maxlength="100">
          </div>
          <div class="col-md-4">
            <label class="form-label" for="c-fecha">Fecha de nacimiento</label>
            <input class="form-control" id="c-fecha" name="fechaNacimiento" type="date">
          </div>
          <div class="col-md-4">
            <label class="form-label" for="c-sexo">Sexo</label>
            <select class="form-select" id="c-sexo" name="sexo">
              <option value="F">Femenino</option><option value="M">Masculino</option><option value="O">Otro</option>
            </select>
          </div>
          <div class="col-md-4">
            <label class="form-label" for="c-telefono">Teléfono</label>
            <input class="form-control" id="c-telefono" name="telefono" maxlength="20" placeholder="+56912345678">
          </div>
          <div class="col-md-6 solo-alta">
            <label class="form-label" for="c-email">Correo (opcional)</label>
            <input class="form-control" id="c-email" name="email" type="email" maxlength="254">
          </div>
          <div class="col-md-6 solo-alta">
            <label class="form-label" for="c-direccion">Dirección (opcional)</label>
            <input class="form-control" id="c-direccion" name="direccion" maxlength="120">
          </div>
          <div class="col-md-4 solo-alta">
            <label class="form-label" for="c-comuna">Comuna</label>
            <input class="form-control" id="c-comuna" name="comuna" maxlength="60">
          </div>
          <div class="col-md-4 solo-alta">
            <label class="form-label" for="c-provincia">Provincia</label>
            <input class="form-control" id="c-provincia" name="provincia" maxlength="60">
          </div>
          <div class="col-md-4 solo-alta">
            <label class="form-label" for="c-region">Región</label>
            <input class="form-control" id="c-region" name="region" maxlength="60">
          </div>
          <div class="col-12 d-flex gap-2">
            <button type="submit" class="btn btn-al-sahara-primario px-4">Guardar</button>
            <button type="button" class="btn btn-al-sahara-oscuro px-4" id="btn-cancelar-cliente">Cancelar</button>
          </div>
        </form>

        <div id="ficha-cliente" class="border rounded p-3 mb-4 d-none"></div>
        <div id="lista-clientes"><p class="text-muted mb-0">Escribe un nombre o RUN, o aprieta Buscar para ver todos.</p></div>
      </section>

      <!-- Usuarios (S13, solo administrador) -->
      <section class="al-sahara-card al-sahara-tab d-none" id="tab-usuarios">
        <p class="small text-muted">Cuentas que pueden iniciar sesión. Las de personal se crean con el seed; las de clientes, al registrarse.</p>
        <div id="lista-usuarios"></div>
      </section>

      <!-- Reporte de ventas (S26, solo administrador) -->
      <section class="al-sahara-card al-sahara-tab d-none" id="tab-ventas">
        <form id="form-ventas" class="d-flex flex-wrap gap-2 align-items-end mb-4">
          <div><label class="form-label" for="v-desde">Desde</label><input id="v-desde" name="desde" type="date" class="form-control" required></div>
          <div><label class="form-label" for="v-hasta">Hasta</label><input id="v-hasta" name="hasta" type="date" class="form-control" required></div>
          <button type="submit" class="btn btn-al-sahara-primario">Ver reporte</button>
        </form>
        <div id="reporte-ventas"></div>
      </section>
    </div>

  </div>
</main>
<?php include 'components/foot.php'; ?>
<script src="js/admin.js"></script>
</body></html>
