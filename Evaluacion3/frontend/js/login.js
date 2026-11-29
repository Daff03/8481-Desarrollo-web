(function () {
  var form = document.getElementById('form-login');
  var btn = document.getElementById('btn-login');
  var destino = new URLSearchParams(location.search).get('next');
  var permitidos = ['pedido.php', 'index.php', 'cuenta.php', 'admin.php'];

  form.addEventListener('submit', async function (e) {
    e.preventDefault();
    var email = form.elements.email, pass = form.elements.password;
    var okEmail = /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.value);
    email.classList.toggle('is-invalid', !okEmail);
    pass.classList.toggle('is-invalid', !pass.value);
    if (!okEmail || !pass.value) return;

    btn.disabled = true;
    try {
      await api('/auth/login', { method: 'POST', body: JSON.stringify({ email: email.value.trim(), password: pass.value }) });
      if (permitidos.indexOf(destino) !== -1) { location.href = destino; return; }
      // Sin destino pedido: el personal (cajero o administrador) va a su panel; el cliente, a la portada
      var s = null;
      try { s = await api('/auth/session'); } catch (e) {}
      location.href = s && s.role && s.role !== 'cliente' ? 'admin.php' : 'index.php';
    } catch (err) {
      // 401 no dice si falló el correo o la contraseña: así nadie puede averiguar qué correos tienen cuenta
      var texto = err.status === 401 ? 'El correo o la contraseña no son correctos. Revisa ambos e inténtalo de nuevo.'
        : err.status === 403 ? 'Debes confirmar tu correo antes de iniciar sesión. Revisa el enlace que te enviamos.'
        : err.status === 429 ? 'Por seguridad pausamos los intentos de ingreso tras varios errores seguidos. Espera unos minutos e inténtalo de nuevo.'
        : err.message;
      showAlert('alerta', texto, false);
    } finally { btn.disabled = false; }
  });
})();
