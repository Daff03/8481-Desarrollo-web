"""Validación de extremo a extremo de Al Sahara desde el navegador (Evaluación 3).

Ejecuta los casos P01-P27 y P30 del protocolo del informe contra el sistema levantado (Docker + XAMPP) usando Chrome
mediante Playwright. Por cada caso guarda capturas, el resultado de cada verificación, las respuestas del gateway con su
X-Correlation-Id y, al final, las líneas de log de los servicios que llevan esos mismos IDs.

Uso (desde Evaluacion3, con el sistema levantado y el estado restaurado):
    python -m venv .venv
    .venv\\Scripts\\pip install -r tests_e2e\\requirements.txt
    .venv\\Scripts\\python tests_e2e\\e2e_validacion.py --corrida RUN04
    .venv\\Scripts\\python tests_e2e\\e2e_validacion.py --corrida RUN05 --solo P01,P05,P12   # segunda ejecución (P28)

Opciones: --frontend URL, --salida carpeta (por defecto docs/evidencias/<corrida>), --sin-docker (omite P04, P07, P26),
--ejecutor "nombre".

Seguridad de la evidencia:
- Las contraseñas de personal se leen de secrets/seed.env y nunca se imprimen ni se guardan.
- Las cuentas de cliente son ficticias (@alsahara.test) con contraseña aleatoria que solo vive en memoria.
- No se guardan cookies, tokens, cuerpos de correo ni URLs de la pasarela o de verificación (llevan token).
- Los correos se enmascaran en los archivos de texto.
"""
import argparse, json, os, random, re, secrets, string, subprocess, sys, time, traceback
from datetime import datetime, timedelta
from pathlib import Path

from playwright.sync_api import sync_playwright, expect

RAIZ = Path(__file__).resolve().parent.parent           # carpeta Evaluacion3
API = "http://localhost:8000/api/v1"
FRONT_DEF = "http://localhost:8080/8481-Desarrollo-web/8481-Desarrollo-web/Evaluacion3/frontend"
OUTBOX = RAIZ / "mail-outbox" / "outbox.jsonl"
PLATOS_P05 = ["baklava", "kebab-mixto", "baba-ganoush"]

ap = argparse.ArgumentParser()
ap.add_argument("--corrida", default="RUN04")
ap.add_argument("--frontend", default=FRONT_DEF)
ap.add_argument("--salida", default="")
ap.add_argument("--solo", default="")
ap.add_argument("--sin-docker", action="store_true")
ap.add_argument("--ejecutor", default="sin indicar (usar --ejecutor)")
ARGS = ap.parse_args()
FRONT = ARGS.frontend.rstrip("/")
SALIDA = Path(ARGS.salida) if ARGS.salida else RAIZ / "docs" / "evidencias" / ARGS.corrida
SALIDA.mkdir(parents=True, exist_ok=True)
SOLO = {s.strip().upper() for s in ARGS.solo.split(",") if s.strip()}


# ------------------------------------------------------------------ utilidades sin navegador
def enmascarar(texto):
    return re.sub(r"([A-Za-z0-9._%+-]{1,3})[A-Za-z0-9._%+-]*@([A-Za-z0-9.-]+)", r"\1…@\2", str(texto))


def run_valido():
    cuerpo = str(random.randint(10_000_000, 25_999_999))
    suma, mult = 0, 2
    for d in reversed(cuerpo):
        suma += int(d) * mult
        mult = 2 if mult == 7 else mult + 1
    dv = 11 - suma % 11
    return f"{cuerpo}-{'0' if dv == 11 else 'K' if dv == 10 else dv}"


def clave_aleatoria():
    return "E2e" + "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(14)) + "9"


def leer_seed():
    datos = {}
    for linea in (RAIZ / "secrets" / "seed.env").read_text(encoding="utf-8").splitlines():
        if "=" in linea and not linea.lstrip().startswith("#"):
            k, v = linea.split("=", 1)
            datos[k.strip()] = v.strip().strip('"')
    return datos


def correos():
    if not OUTBOX.exists():
        return []
    salida = []
    for linea in OUTBOX.read_text(encoding="utf-8").splitlines():
        try:
            salida.append(json.loads(linea))
        except ValueError:
            pass
    return salida


def esperar_correo(destino, asunto_contiene, desde=0, segundos=30):
    fin = time.time() + segundos
    while time.time() < fin:
        lista = [c for c in correos()[desde:] if c.get("to") == destino and asunto_contiene.lower() in c.get("subject", "").lower()]
        if lista:
            return lista[-1]
        time.sleep(0.5)
    return None


def dc(*args, timeout=180):
    r = subprocess.run(["docker", "compose", *args], cwd=RAIZ, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=timeout)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def esperar_sano(servicio, segundos=120):
    fin = time.time() + segundos
    while time.time() < fin:
        _, out = dc("ps", servicio, "--format", "{{.Health}}")
        if out.strip() == "healthy":
            return True
        time.sleep(2)
    return False


def hoy():
    return datetime.now().strftime("%Y-%m-%d")


# ------------------------------------------------------------------ registro de resultados
class Corrida:
    def __init__(self):
        self.casos, self.red, self.consola = [], [], []
        self.actual = None
        self.inicio = datetime.now().astimezone()

    def caso(self, pid, nombre, viewport="1920x1080"):
        c = {"id": pid, "nombre": nombre, "viewport": viewport, "inicio": datetime.now().astimezone().isoformat(timespec="seconds"),
             "verificaciones": [], "evidencias": [], "cids": [], "error": None}
        self.casos.append(c)
        self.actual = c
        print(f"\n== {pid} {nombre} ({viewport})")
        return c

    def ok(self, condicion, texto):
        self.actual["verificaciones"].append({"ok": bool(condicion), "texto": enmascarar(texto)})
        print(("   [OK]    " if condicion else "   [FALLA] ") + enmascarar(texto))
        return bool(condicion)

    def captura(self, page, nombre, completa=True):
        archivo = f"{self.actual['id']}_{len(self.actual['evidencias']) + 1:02d}_{nombre}.png"
        page.screenshot(path=str(SALIDA / archivo), full_page=completa)
        self.actual["evidencias"].append(archivo)
        return archivo

    def cid(self, cid, que):
        if cid:
            self.actual["cids"].append({"cid": cid, "que": que})

    def cerrar(self, error=None):
        c = self.actual
        if error:
            c["error"] = enmascarar(error)
        c["fin"] = datetime.now().astimezone().isoformat(timespec="seconds")
        c["resultado"] = "Aprobada" if c["verificaciones"] and all(v["ok"] for v in c["verificaciones"]) and not error else "Fallida"
        print(f"   => {c['resultado']}")


R = Corrida()


def caso(pid, nombre, viewport="1920x1080"):
    """Decorador: ejecuta el caso solo si corresponde y registra cualquier excepción como falla."""
    def envoltura(fn):
        def correr(*a, **k):
            if SOLO and pid not in SOLO:
                return None
            R.caso(pid, nombre, viewport)
            try:
                valor = fn(*a, **k)
                R.cerrar()
                return valor
            except Exception as e:
                traceback.print_exc()
                R.cerrar(f"{type(e).__name__}: {str(e).splitlines()[0] if str(e) else ''}")
                return None
        return correr
    return envoltura


# ------------------------------------------------------------------ navegador
def preparar_contexto(browser, nombre, **opciones):
    ctx = browser.new_context(locale="es-CL", timezone_id="America/Santiago", **opciones)
    ctx.set_default_timeout(20_000)

    def al_responder(resp):
        if resp.url.startswith(API):
            ruta = resp.url[len(API):]
            R.red.append({"t": datetime.now().astimezone().isoformat(timespec="milliseconds"), "caso": R.actual["id"] if R.actual else "-",
                          "contexto": nombre, "metodo": resp.request.method, "ruta": ruta, "estado": resp.status,
                          "cid": resp.headers.get("x-correlation-id")})

    def al_abrir(page):
        page.on("console", lambda m: m.type == "error" and R.consola.append(
            {"caso": R.actual["id"] if R.actual else "-", "contexto": nombre, "tipo": "console.error",
             "texto": m.text[:300], "url": page.url.split("?")[0]}))
        page.on("pageerror", lambda e: R.consola.append(
            {"caso": R.actual["id"] if R.actual else "-", "contexto": nombre, "tipo": "pageerror",
             "texto": str(e)[:300], "url": page.url.split("?")[0]}))

    ctx.on("response", al_responder)
    ctx.on("page", al_abrir)
    return ctx


def llamar(page, metodo, ruta, cuerpo=None):
    """Llama al gateway desde la página (mismo origen, misma cookie que usa el frontend). Devuelve estado, datos y cid."""
    base = ruta.split("?")[0]
    with page.expect_response(lambda r: r.url.split("?")[0] == API + base and r.request.method == metodo) as info:
        res = page.evaluate("""async ([m, u, b]) => {
            const r = await fetch(u, {method: m, credentials: 'include', headers: {'Content-Type': 'application/json'},
                                      body: b === null ? undefined : JSON.stringify(b)});
            let d = null; try { d = await r.json(); } catch (e) {}
            return {status: r.status, data: d};
        }""", [metodo, API + ruta, cuerpo])
    res["cid"] = info.value.headers.get("x-correlation-id")
    R.cid(res["cid"], f"{metodo} {ruta} -> {res['status']}")
    return res


def ir(page, archivo):
    page.goto(f"{FRONT}/{archivo}", wait_until="domcontentloaded")


def login(page, email, clave, destino="index.php"):
    ir(page, "login.php" + (f"?next={destino}" if destino in ("cuenta.php", "admin.php", "pedido.php") else ""))
    page.fill("#email", email)
    page.fill("#password", clave)
    with page.expect_navigation():
        page.click("#btn-login")
    page.wait_for_load_state("networkidle")


def cargar_menu(page):
    ir(page, "index.php")
    page.wait_for_selector("#menuGrid .al-sahara-dish", state="attached")


def boton_plato(page, slug):
    """Activa la pestaña de la categoría del plato y devuelve su botón."""
    plato = page.locator(f"#menuGrid .al-sahara-dish:has(button[data-id='{slug}'])")
    if plato.count() == 0:   # agotado: el botón pierde la clase pero conserva data-id
        plato = page.locator("#menuGrid .al-sahara-dish", has=page.locator(f"[data-id='{slug}']"))
    categoria = plato.first.get_attribute("data-category")
    tab = page.locator(f".al-sahara-tab-btn[data-category='{categoria}']")
    if not tab.is_visible():
        page.locator("#menuTabs").scroll_into_view_if_needed()
    tab.click()
    return page.locator(f"#menuGrid button[data-id='{slug}']")


def stock(admin_page):
    lista = llamar(admin_page, "GET", "/admin/products?limit=100")["data"] or []
    return {p["slug"]: p for p in lista}


def registrar_cliente(browser, etiqueta):
    """Crea y verifica una cuenta de cliente ficticia. Devuelve (email, clave, run)."""
    email = f"e2e-{etiqueta}-{secrets.token_hex(3)}@alsahara.test"
    clave, run = clave_aleatoria(), run_valido()
    ctx = preparar_contexto(browser, f"registro-{etiqueta}", viewport={"width": 1920, "height": 1080})
    page = ctx.new_page()
    n = len(correos())
    ir(page, "registro.php")
    page.fill("#run", run); page.fill("#nombre", f"Cliente Prueba {etiqueta.capitalize()}")
    page.fill("#direccion", "Av. Libertad 1000"); page.fill("#comuna", "Viña del Mar")
    page.fill("#provincia", "Valparaíso"); page.fill("#region", "Valparaíso")
    page.fill("#fechaNacimiento", "1995-05-10"); page.select_option("#sexo", "O")
    page.fill("#telefono", "+56912345678"); page.fill("#email", email); page.fill("#password", clave)
    page.click("#btn-registro")
    expect(page.locator("#alerta")).to_contain_text("Cuenta creada")
    correo = esperar_correo(email, "confirma", desde=n) or esperar_correo(email, "", desde=n)
    enlace = re.search(r"https?://\S+?verificar\.php\?token=[A-Za-z0-9_\-]+", correo["body"]).group(0) if correo else None
    ctx.close()
    return {"email": email, "clave": clave, "run": run, "enlace": enlace, "alerta_ok": True}


# ------------------------------------------------------------------ casos
ESTADO = {}   # datos compartidos entre casos (ids de pedido, cuentas)


@caso("P16", "Registro con datos nuevos y verificación por el enlace del outbox")
def p16(browser, admin):
    cuenta = registrar_cliente(browser, "a")
    R.ok(cuenta["alerta_ok"], "registro.php muestra 'Cuenta creada. Revisa tu correo…'")
    R.ok(cuenta["enlace"] is not None, "llega el correo de verificación al outbox con enlace a verificar.php")
    ctx = preparar_contexto(browser, "cliente-a", viewport={"width": 1920, "height": 1080})
    page = ctx.new_page()
    page.goto(cuenta["enlace"], wait_until="domcontentloaded")   # no se registra la URL: lleva el token
    expect(page.locator("#alerta")).to_contain_text("Correo confirmado")
    R.ok("token=" not in page.url, "verificar.php saca el token de la barra de direcciones")
    R.captura(page, "correo_confirmado")
    login(page, cuenta["email"], cuenta["clave"])
    sesion = llamar(page, "GET", "/auth/session")
    R.ok(sesion["status"] == 200 and sesion["data"].get("authenticated") and sesion["data"].get("role") == "cliente",
         "con la cuenta verificada se inicia sesión como cliente")
    usuarios = llamar(admin, "GET", "/users?limit=100")["data"] or []
    fila = [u for u in usuarios if u["email"] == cuenta["email"]]
    R.ok(fila and fila[0]["email_verified"], "la pestaña Usuarios (API S-users) muestra la cuenta como verificada")
    ESTADO["a"] = cuenta | {"ctx": ctx, "page": page}


@caso("P17", "Registro con RUN y correo ya usados")
def p17(browser):
    a = ESTADO["a"]
    ctx = preparar_contexto(browser, "visitante-p17", viewport={"width": 1920, "height": 1080})
    page = ctx.new_page()
    ir(page, "registro.php")
    page.fill("#run", a["run"]); page.fill("#nombre", "Otra Persona"); page.fill("#direccion", "Av. Libertad 1000")
    page.fill("#comuna", "Viña del Mar"); page.fill("#provincia", "Valparaíso"); page.fill("#region", "Valparaíso")
    page.fill("#fechaNacimiento", "1990-01-01"); page.select_option("#sexo", "F"); page.fill("#telefono", "+56911111111")
    page.fill("#email", a["email"]); page.fill("#password", clave_aleatoria())
    with page.expect_response(lambda r: r.url == API + "/auth/register") as info:
        page.click("#btn-registro")
    R.cid(info.value.headers.get("x-correlation-id"), "POST /auth/register duplicado")
    R.ok(info.value.status == 409, f"POST /auth/register responde 409 (fue {info.value.status})")
    expect(page.locator("#alerta")).to_contain_text("ya están asociados a otra cuenta")
    texto = page.locator("#alerta").inner_text()
    R.ok("RUN" not in texto and "correo" not in texto.lower().split("asociados")[0], "el mensaje no dice qué dato estaba repetido")
    R.captura(page, "duplicado")
    ctx.close()


@caso("P18", "Registro con teléfono 24153")
def p18(browser):
    ctx = preparar_contexto(browser, "visitante-p18", viewport={"width": 1920, "height": 1080})
    page = ctx.new_page()
    ir(page, "registro.php")
    page.fill("#run", run_valido()); page.fill("#nombre", "Persona Telefono"); page.fill("#direccion", "Av. Libertad 1000")
    page.fill("#comuna", "Viña del Mar"); page.fill("#provincia", "Valparaíso"); page.fill("#region", "Valparaíso")
    page.fill("#fechaNacimiento", "1990-01-01"); page.select_option("#sexo", "F"); page.fill("#telefono", "24153")
    page.fill("#email", f"e2e-tel-{secrets.token_hex(3)}@alsahara.test"); page.fill("#password", clave_aleatoria())
    page.click("#btn-registro")
    R.ok("is-invalid" in (page.get_attribute("#telefono", "class") or ""), "el campo Teléfono queda marcado como inválido")
    R.ok("Revisa los campos" in page.locator("#alerta").inner_text(), "aviso 'Revisa los campos marcados.'")
    R.captura(page, "telefono_invalido")
    # el backend también lo rechaza aunque se salte la validación del navegador
    r = llamar(page, "POST", "/auth/register", {"run": run_valido(), "nombre": "Persona Telefono", "direccion": "Av. Libertad 1000",
               "comuna": "Viña del Mar", "provincia": "Valparaíso", "region": "Valparaíso", "fechaNacimiento": "1990-01-01",
               "sexo": "F", "telefono": "24153", "email": f"e2e-tel2-{secrets.token_hex(3)}@alsahara.test", "password": clave_aleatoria()})
    campos = [e.get("loc", [])[-1] for e in (r["data"] or {}).get("detail", []) if isinstance(e, dict)]
    R.ok(r["status"] == 422 and "telefono" in campos, f"la API responde 422 nombrando 'telefono' (fue {r['status']}, campos {campos})")
    ctx.close()


@caso("P19", "Inicio de sesión con contraseña incorrecta")
def p19(browser):
    ctx = preparar_contexto(browser, "visitante-p19", viewport={"width": 1920, "height": 1080})
    page = ctx.new_page()
    ir(page, "login.php")
    page.fill("#email", ESTADO["a"]["email"]); page.fill("#password", "Incorrecta123")
    with page.expect_response(lambda r: r.url == API + "/auth/login") as info:
        page.click("#btn-login")
    R.cid(info.value.headers.get("x-correlation-id"), "POST /auth/login incorrecto")
    R.ok(info.value.status == 401, f"POST /auth/login responde 401 (fue {info.value.status})")
    expect(page.locator("#alerta")).to_contain_text("El correo o la contraseña no son correctos")
    R.ok(llamar(page, "GET", "/auth/session")["data"].get("authenticated") is not True, "no queda sesión abierta")
    R.captura(page, "login_rechazado")
    ctx.close()


@caso("P01", "Menú por categorías igual al catálogo del panel")
def p01(page, admin, etiqueta="escritorio"):
    cargar_menu(page)
    catalogo = stock(admin)
    platos = page.locator("#menuGrid .al-sahara-dish")
    R.ok(platos.count() == 12, f"el menú muestra 12 platos (muestra {platos.count()})")
    for cat in ["entradas", "carnes", "vegetarianos", "postres"]:
        page.locator(f".al-sahara-tab-btn[data-category='{cat}']").click()
        visibles = page.locator(f"#menuGrid .al-sahara-dish[data-category='{cat}']:not(.d-none)")
        R.ok(visibles.count() > 0, f"categoría {cat}: {visibles.count()} platos visibles")
        page.locator("#menu").screenshot(path=str(SALIDA / f"{R.actual['id']}_{etiqueta}_{cat}.png"))
        R.actual["evidencias"].append(f"{R.actual['id']}_{etiqueta}_{cat}.png")
    distintos = []
    for i in range(platos.count()):
        d = platos.nth(i)
        slug = d.locator("button").get_attribute("data-id")
        precio_txt = d.locator(".al-sahara-dish-price").inner_text()
        precio = int(re.sub(r"\D", "", precio_txt))
        p = catalogo.get(slug)
        esperado = p and (p.get("precioFinal") or p["precio"])
        if not p or precio != esperado or d.locator(".al-sahara-dish-name").inner_text() != p["nombre"]:
            distintos.append(slug)
    R.ok(not distintos, f"nombre y precio de cada plato coinciden con /admin/products del panel{'; distintos: ' + str(distintos) if distintos else ''}")


@caso("P03", "Pausar un plato: el menú lo muestra agotado y sin botón")
def p03(cajero, visitante):
    ir(cajero, "admin.php"); cajero.click("[data-tab='productos']")
    fila = cajero.locator("#lista-productos tr", has_text="Hummus Tradicional")
    fila.get_by_role("button", name="Pausar").click()
    expect(cajero.locator("#alerta")).to_contain_text("pausado: aparece como agotado")
    expect(cajero.locator("#lista-productos tr", has_text="Hummus Tradicional")).to_contain_text("Pausado")
    R.ok(True, "el panel confirma 'Hummus Tradicional pausado' y la fila queda 'Pausado'")
    R.captura(cajero, "panel_pausado")
    cargar_menu(visitante)
    b = boton_plato(visitante, "hummus-tradicional")
    R.ok(b.inner_text().strip() == "Agotado" and b.is_disabled(), f"en el menú el botón dice '{b.inner_text().strip()}' y está deshabilitado")
    R.ok(b.get_attribute("class").find("al-sahara-add") == -1, "el botón deja de ser 'Agregar' (no suma al carrito)")
    visitante.locator("#menu").screenshot(path=str(SALIDA / "P03_menu_agotado.png")); R.actual["evidencias"].append("P03_menu_agotado.png")
    cajero.locator("#lista-productos tr", has_text="Hummus Tradicional").get_by_role("button", name="Activar").click()
    expect(cajero.locator("#alerta")).to_contain_text("vuelve a estar disponible")
    cargar_menu(visitante)
    b = boton_plato(visitante, "hummus-tradicional")
    R.ok(b.inner_text().strip() == "Agregar" and b.is_enabled(), "tras reactivarlo, el menú vuelve a mostrar 'Agregar'")
    visitante.locator("#menu").screenshot(path=str(SALIDA / "P03_menu_reactivado.png")); R.actual["evidencias"].append("P03_menu_reactivado.png")


def armar_pedido(page, comuna="Viña del Mar"):
    cargar_menu(page)
    page.evaluate("localStorage.removeItem('alSaharaCart')")
    cargar_menu(page)
    for slug in PLATOS_P05:
        boton_plato(page, slug).click()
    ir(page, "pedido.php")
    page.wait_for_selector("#form-pedido:not(.d-none)")
    page.fill("#direccion", "Av. Libertad 1000"); page.fill("#comuna", comuna)
    page.fill("#comentario", "Prueba E2E " + ARGS.corrida)


def pagar(page, resultado, etiqueta):
    """Confirma el pedido armado, paga en la pasarela y devuelve el id del pedido."""
    total_carrito = int(re.sub(r"\D", "", page.locator("#total").inner_text()))
    R.captura(page, f"carrito_{etiqueta}")
    with page.expect_navigation(url=re.compile(r"pago\.php\?order=")):
        page.click("#btn-pedido")
    order = re.search(r"order=([0-9a-f]{24})", page.url).group(1)
    expect(page.locator("#alerta")).to_contain_text("Tu pedido está creado")
    R.captura(page, f"pago_pendiente_{etiqueta}")
    with page.expect_navigation(url=re.compile(r"localhost:9000/pay")):
        page.click("#btn-pagar")
    monto = int(re.sub(r"\D", "", page.locator("b").nth(1).inner_text()))
    R.ok(monto == total_carrito, f"la pasarela cobra el mismo monto del carrito ({monto} = {total_carrito})")
    R.captura(page, f"pasarela_{etiqueta}")
    with page.expect_navigation(url=re.compile(r"pago\.php\?order=.*estado=")):
        page.click("button.ok" if resultado == "ok" else "button.no")
    return order, total_carrito


def confirmar_boleta(page, etiqueta):
    """Espera la confirmación en pago.php. Verifica que la página muestre el N° de boleta sin recargar; si no, recarga para seguir."""
    expect(page.locator("#alerta")).to_contain_text("¡Pago confirmado!", timeout=30_000)
    t_pago = time.time()
    try:
        expect(page.locator("#boleta")).to_contain_text("Boleta N°", timeout=20_000)
        R.ok(True, "pago.php muestra '¡Pago confirmado!' y el N° de boleta sin recargar")
    except AssertionError:
        R.ok(False, "pago.php muestra '¡Pago confirmado!' pero NO el N° de boleta (sigue oculto 20 s después)")
        R.captura(page, f"confirmado_sin_boleta_{etiqueta}")
        page.reload()
        expect(page.locator("#boleta")).to_contain_text("Boleta N°", timeout=20_000)
    numero = re.search(r"Boleta N° (\d+)", page.locator("#boleta").inner_text()).group(1)
    R.captura(page, f"pago_confirmado_{etiqueta}")
    return numero, t_pago


@caso("P05", "Pedido y pago aprobado de Baklava, Kebab Mixto y Baba Ganoush en Viña del Mar")
def p05(page, admin, email, clave_ctx="a", etiqueta="escritorio"):
    antes = stock(admin)
    n = len(correos())
    armar_pedido(page)
    order, total = pagar(page, "ok", etiqueta)
    numero, t_pago = confirmar_boleta(page, etiqueta)
    boleta = esperar_correo(email, "Boleta N° " + numero, desde=n, segundos=120)
    latencia = round(time.time() - t_pago)
    total_boleta = int(re.sub(r"\D", "", re.search(r"Total: (\$[\d.]+)", boleta["body"]).group(1))) if boleta else None
    R.ok(total_boleta == total, f"el correo de la Boleta N° {numero} llega al outbox por el mismo total ({total_boleta} = {total}), "
                                f"{latencia} s después de la confirmación en pantalla")
    R.actual["latencia_correo_boleta_s"] = latencia
    despues = stock(admin)
    R.ok(all(despues[s]["stock"] == antes[s]["stock"] - 1 for s in PLATOS_P05),
         "stock -1 por plato: " + ", ".join(f"{s} {antes[s]['stock']}→{despues[s]['stock']}" for s in PLATOS_P05))
    res = llamar(page, "POST", "/graphql", {"query": "query($id:ID!){ resumenPedido(id:$id){ estado total boleta{ numero } pago{ estado } } }",
                                            "variables": {"id": order}})
    o = (res["data"] or {}).get("data", {}).get("resumenPedido") or {}
    R.ok(o.get("estado") == "PAGADO" and o.get("pago", {}).get("estado") == "APROBADO", f"resumenPedido: estado {o.get('estado')}, pago {o.get('pago')}")
    R.actual["pedido"] = order[-6:].upper()
    return {"id": order, "total": total, "boleta": numero}


@caso("P06", "Pago rechazado en la pasarela")
def p06(page, email):
    n = len(correos())
    armar_pedido(page)
    order, _ = pagar(page, "fail", "rechazo")
    expect(page.locator("#alerta")).to_contain_text("El proveedor rechazó el pago", timeout=30_000)
    R.ok(page.locator("#btn-pagar").is_visible(), "pago.php ofrece reintentar el pago")
    R.captura(page, "pago_rechazado")
    res = llamar(page, "POST", "/graphql", {"query": "query($id:ID!){ resumenPedido(id:$id){ estado boleta{ numero } pago{ estado } } }",
                                            "variables": {"id": order}})
    o = (res["data"] or {}).get("data", {}).get("resumenPedido") or {}
    R.ok(o.get("estado") == "CREADO" and o.get("boleta") is None and (o.get("pago") or {}).get("estado") == "RECHAZADO",
         f"el pedido sigue CREADO, sin boleta, pago RECHAZADO ({o})")
    time.sleep(3)
    R.ok(not [c for c in correos()[n:] if c.get("to") == email and "Boleta" in c.get("subject", "")], "no llega ningún correo de boleta")
    R.actual["pedido"] = order[-6:].upper()
    return order


@caso("P20", "Anular desde Mi cuenta un pedido sin pagar, con motivo")
def p20(page, admin, order):
    antes = stock(admin)
    ir(page, "cuenta.php")
    tarjeta = page.locator("#pedidos > div", has_text="Pedido " + order[-6:].upper())
    expect(tarjeta).to_be_visible()
    page.once("dialog", lambda d: d.accept("Ya no lo necesito"))
    tarjeta.get_by_role("button", name="Anular").click()
    expect(page.locator("#alerta")).to_contain_text("Pedido anulado")
    expect(page.locator("#pedidos > div", has_text="Pedido " + order[-6:].upper())).to_contain_text("CANCELADO")
    R.ok(True, "Mi cuenta confirma 'Pedido anulado.' y el pedido figura CANCELADO")
    R.captura(page, "anulado")
    despues = stock(admin)
    R.ok(all(despues[s]["stock"] == antes[s]["stock"] + 1 for s in PLATOS_P05),
         "stock devuelto: " + ", ".join(f"{s} {antes[s]['stock']}→{despues[s]['stock']}" for s in PLATOS_P05))
    r = llamar(admin, "GET", f"/orders/{order}")
    R.ok(r["data"].get("estado") == "CANCELADO" and r["data"].get("motivoAnulacion") == "Ya no lo necesito",
         f"el panel ve CANCELADO con el motivo ({r['data'].get('motivoAnulacion')})")


@caso("P08", "Pedido con comuna Santiago (fuera de cobertura)")
def p08(page, admin):
    antes = stock(admin)
    armar_pedido(page, comuna="Santiago")
    with page.expect_response(lambda r: "/delivery/coverage" in r.url) as info:
        page.click("#btn-pedido")
    R.cid(info.value.headers.get("x-correlation-id"), "GET /delivery/coverage Santiago")
    expect(page.locator("#alerta")).to_contain_text("fuera de la zona de entrega")
    R.ok("pedido.php" in page.url, "la pantalla se queda en el pedido con el aviso de cobertura")
    R.captura(page, "fuera_de_zona")
    items = [{"slug": s, "cantidad": 1} for s in PLATOS_P05]
    r = llamar(page, "POST", "/orders", {"items": items, "tipo": "DELIVERY", "direccion": "Av. Libertad 1000", "comuna": "Santiago", "comentario": ""})
    R.ok(r["status"] == 422 and "Fuera de la zona" in str(r["data"].get("detail")), f"POST /orders directo: {r['status']} '{r['data'].get('detail')}'")
    despues = stock(admin)
    R.ok(all(despues[s]["stock"] == antes[s]["stock"] for s in PLATOS_P05), "el stock no cambia")
    page.evaluate("localStorage.removeItem('alSaharaCart')")


def accion_panel(cajero, codigo, boton, aviso):
    tarjeta = cajero.locator("article.al-sahara-admin-order", has_text="Pedido " + codigo)
    tarjeta.get_by_role("button", name=boton).click()
    expect(cajero.locator("#alerta")).to_contain_text(aviso)


@caso("P15", "Despachar un pedido listo sin indicar conductor")
def p15(cajero, order):
    codigo = order[-6:].upper()
    ir(cajero, "admin.php")
    cajero.wait_for_selector("#panel:not(.d-none)")
    cajero.select_option("#f-pedidos", "")
    expect(cajero.locator("article.al-sahara-admin-order", has_text="Pedido " + codigo)).to_be_visible()
    accion_panel(cajero, codigo, "Pasar a preparación", "en preparación")
    accion_panel(cajero, codigo, "Marcar listo", "listo")
    cajero.once("dialog", lambda d: d.accept(""))
    cajero.locator("article.al-sahara-admin-order", has_text="Pedido " + codigo).get_by_role("button", name="Despachar").click()
    time.sleep(1)
    r = llamar(cajero, "PATCH", f"/dispatch/{order}", {"estado": "EN_CAMINO"})
    R.ok(r["status"] == 422, f"PATCH /dispatch sin conductor responde {r['status']} ({enmascarar(r['data'])})")
    estado = llamar(cajero, "GET", f"/orders/{order}")["data"]["estado"]
    R.ok(estado == "LISTO", f"el pedido sigue {estado}")
    R.captura(cajero, "sigue_listo")


@caso("P09", "Llevar el pedido por todos los estados con conductor; el cliente ve ENTREGADO")
def p09(cajero, cliente, order, desde_listo=True, etiqueta="escritorio"):
    codigo = order[-6:].upper()
    ir(cajero, "admin.php")
    cajero.wait_for_selector("#panel:not(.d-none)")
    cajero.select_option("#f-pedidos", "")
    expect(cajero.locator("article.al-sahara-admin-order", has_text="Pedido " + codigo)).to_be_visible()
    if not desde_listo:
        accion_panel(cajero, codigo, "Pasar a preparación", "en preparación")
        accion_panel(cajero, codigo, "Marcar listo", "listo")
    cajero.once("dialog", lambda d: d.accept("Juan Soto"))
    accion_panel(cajero, codigo, "Despachar", "en camino con Juan Soto")
    R.captura(cajero, f"en_camino_{etiqueta}")
    accion_panel(cajero, codigo, "Marcar entregado", "entregado")
    R.captura(cajero, f"entregado_panel_{etiqueta}")
    hist = llamar(cajero, "POST", "/graphql", {"query": "query($id:ID!){ resumenPedido(id:$id){ estado historial{ estado } despacho{ conductor } } }",
                                               "variables": {"id": order}})
    o = hist["data"]["data"]["resumenPedido"]
    estados = [h["estado"] for h in o["historial"]]
    R.ok(estados == ["CREADO", "PAGADO", "EN_PREPARACION", "LISTO", "EN_CAMINO", "ENTREGADO"], f"historial: {' → '.join(estados)}")
    R.ok(o["despacho"]["conductor"] == "Juan Soto", "conductor registrado: Juan Soto")
    ir(cliente, "cuenta.php")
    tarjeta = cliente.locator("#pedidos > div", has_text="Pedido " + codigo)
    expect(tarjeta).to_contain_text("ENTREGADO")
    R.ok(True, f"Mi cuenta del cliente muestra el pedido {codigo} ENTREGADO")
    R.captura(cliente, f"mi_cuenta_entregado_{etiqueta}")


@caso("P10", "Sin sesión: cuenta.php lleva a login y GET /orders da 401")
def p10(browser, etiqueta="escritorio", **opciones):
    ctx = preparar_contexto(browser, f"sin-sesion-{etiqueta}", **opciones)
    page = ctx.new_page()
    ir(page, "cuenta.php")
    page.wait_for_url(re.compile(r"login\.php"))
    R.ok("login.php" in page.url, "cuenta.php redirige a login.php")
    R.captura(page, f"redirige_login_{etiqueta}")
    r = llamar(page, "GET", "/orders")
    R.ok(r["status"] == 401, f"GET /orders sin cookie: {r['status']}")
    ctx.close()


@caso("P11", "El cajero llama GET /reports/sales")
def p11(cajero):
    r = llamar(cajero, "GET", f"/reports/sales?desde={hoy()}&hasta={hoy()}")
    R.ok(r["status"] == 403, f"responde {r['status']}")
    R.ok(set((r["data"] or {}).keys()) <= {"detail", "correlation_id"}, f"sin datos del reporte en la respuesta: {r['data']}")
    ir(cajero, "admin.php"); cajero.wait_for_selector("#panel:not(.d-none)")
    R.ok(not cajero.locator("[data-tab='ventas']").is_visible(), "la pestaña Reporte no se muestra al cajero")


@caso("P12", "Cliente B pide el pedido del cliente A")
def p12(browser, order):
    b = registrar_cliente(browser, "b")
    ctx = preparar_contexto(browser, "cliente-b", viewport={"width": 1920, "height": 1080})
    page = ctx.new_page()
    page.goto(b["enlace"], wait_until="domcontentloaded")
    expect(page.locator("#alerta")).to_contain_text("Correo confirmado")
    login(page, b["email"], b["clave"])
    r = llamar(page, "GET", f"/orders/{order}")
    R.ok(r["status"] == 404, f"REST GET /orders/{{id de A}}: {r['status']} {r['data'].get('detail')}")
    g = llamar(page, "POST", "/graphql", {"query": "query($id:ID!){ resumenPedido(id:$id){ id total items{ nombre } } }", "variables": {"id": order}})
    R.ok(g["status"] == 200 and g["data"]["data"]["resumenPedido"] is None, f"GraphQL resumenPedido: {json.dumps(g['data'])[:120]}")
    m = llamar(page, "POST", "/graphql", {"query": "{ misPedidos(limit:20){ id } }"})
    R.ok(order not in json.dumps(m["data"]), "misPedidos de B no incluye el pedido de A")
    ir(page, f"pago.php?order={order}")
    expect(page.locator("#alerta")).to_contain_text("No encontramos ese pedido")
    R.captura(page, "pedido_ajeno")
    ctx.close()


@caso("P13", "Sesión cerrada en otra pestaña")
def p13(browser):
    a = ESTADO["a"]
    ctx = preparar_contexto(browser, "cliente-a-p13", viewport={"width": 1920, "height": 1080})
    t1 = ctx.new_page()
    login(t1, a["email"], a["clave"], destino="cuenta.php")
    ir(t1, "cuenta.php"); t1.wait_for_selector("#pf-nombre")
    t2 = ctx.new_page()
    ir(t2, "index.php"); t2.wait_for_selector("#btnSalir", state="visible")
    t2.click("#btnSalir"); t2.wait_for_load_state("networkidle")
    t1.bring_to_front()
    t1.click("#btn-editar-perfil")
    t1.fill("#pf-telefono", "+56922222222")
    with t1.expect_response(lambda r: r.url == API + "/me" and r.request.method == "PUT") as info:
        t1.click("#form-perfil button[type=submit]")
    R.cid(info.value.headers.get("x-correlation-id"), "PUT /me con sesión cerrada")
    R.ok(info.value.status == 401, f"PUT /me con la sesión cerrada responde {info.value.status}")
    t1.wait_for_url(re.compile(r"login\.php"))
    R.ok("login.php" in t1.url, "la pestaña lleva a login.php para volver a ingresar")
    R.captura(t1, "sesion_cerrada")
    ctx.close()


@caso("P14", "Límites de GraphQL")
def p14(page):
    pruebas = [
        ("profundidad 7 (no existe en el esquema)", "{ resumenPedido(id:\"0\"){ items{ producto{ nombre{ a{ b{ c } } } } } } }"),
        ("introspección", "{ __schema{ types{ name fields{ name type{ name ofType{ name ofType{ name } } } } } } }"),
        ("6 campos raíz", "{ " + " ".join(f"r{i}: misPedidos(limit:1){{ id }}" for i in range(6)) + " }"),
        ("costo alto (5 × misPedidos 20 con ítems y producto)", "{ " + " ".join(
            f"r{i}: misPedidos(limit:20){{ id items{{ nombre producto{{ id slug nombre categoria precio disponible }} }} historial{{ estado }} }}" for i in range(5)) + " }"),
    ]
    for nombre, q in pruebas:
        r = llamar(page, "POST", "/graphql", {"query": q})
        err = (r["data"] or {}).get("errors") or [{}]
        codigo = err[0].get("extensions", {}).get("code")
        R.ok(r["status"] == 400 and "data" not in (r["data"] or {}), f"{nombre}: {r['status']} {codigo} '{err[0].get('message', '')[:80]}'")
    R.actual["nota"] = ("El esquema no tiene tipos que permitan una consulta válida de profundidad 7: ese intento lo rechaza la "
                        "validación del esquema. El límite propio se ve con introspección, campos raíz y costo.")


@caso("P22", "El administrador registra un cliente desde el panel")
def p22(admin):
    nombre = "Cliente Local " + secrets.token_hex(2).upper()
    ir(admin, "admin.php"); admin.wait_for_selector("#panel:not(.d-none)")
    admin.click("[data-tab='clientes']"); admin.click("#btn-nuevo-cliente")
    admin.fill("#c-run", run_valido()); admin.fill("#c-nombre", nombre); admin.fill("#c-fecha", "1988-03-15")
    admin.select_option("#c-sexo", "F"); admin.fill("#c-telefono", "+56987654321")
    admin.click("#form-cliente button[type=submit]")
    expect(admin.locator("#alerta")).to_contain_text("registrado")
    R.ok(True, f"el panel confirma 'Cliente {nombre} registrado.'")
    admin.reload(); admin.wait_for_selector("#panel:not(.d-none)")
    admin.click("[data-tab='clientes']")
    admin.fill("#f-clientes", nombre); admin.click("#buscar-clientes button[type=submit]")
    expect(admin.locator("#lista-clientes")).to_contain_text(nombre)
    R.ok("No (registro en local)" in admin.locator("#lista-clientes tr", has_text=nombre).inner_text(), "tras recargar aparece como registro en el local")
    R.captura(admin, "cliente_registrado")


@caso("P23", "Reporte de ventas del día igual a la suma de las boletas")
def p23(admin):
    ir(admin, "admin.php"); admin.wait_for_selector("#panel:not(.d-none)")
    admin.click("[data-tab='ventas']")
    admin.fill("#v-desde", hoy()); admin.fill("#v-hasta", hoy())
    admin.click("#form-ventas button[type=submit]")
    expect(admin.locator("#reporte-ventas")).to_contain_text("Ventas")
    total = int(re.sub(r"\D", "", admin.locator(".al-sahara-admin-kpi").nth(0).locator("div").nth(1).inner_text()))
    pedidos = int(admin.locator(".al-sahara-admin-kpi").nth(1).locator("div").nth(1).inner_text())
    boletas = [c for c in correos() if c.get("subject", "").startswith("Boleta N°")]
    suma = sum(int(re.sub(r"\D", "", re.search(r"Total: (\$[\d.]+)", c["body"]).group(1))) for c in boletas)
    R.ok(total == suma and pedidos == len(boletas), f"reporte ${total:,} en {pedidos} pedidos = {len(boletas)} boletas del outbox por ${suma:,}".replace(",", "."))
    R.captura(admin, "reporte")


@caso("P24", "Pestaña Usuarios")
def p24(admin):
    ir(admin, "admin.php"); admin.wait_for_selector("#panel:not(.d-none)")
    admin.click("[data-tab='usuarios']")
    admin.wait_for_selector("#lista-usuarios table")
    filas = admin.locator("#lista-usuarios tbody tr")
    texto = admin.locator("#lista-usuarios").inner_text()
    R.ok(filas.count() >= 3 and "Administrador" in texto and "Cajero" in texto and "Cliente" in texto,
         f"{filas.count()} cuentas con rol y estado de verificación")
    R.captura(admin, "usuarios")


@caso("P25", "Reserva enviada desde el sitio y confirmada por el cajero")
def p25(browser, cajero):
    email = ESTADO["a"]["email"]
    nombre = "Visita " + secrets.token_hex(2).upper() + " Prueba"
    fecha = (datetime.now() + timedelta(days=7)).replace(hour=20, minute=0).strftime("%Y-%m-%dT%H:%M")
    ctx = preparar_contexto(browser, "visitante-p25", viewport={"width": 1920, "height": 1080})
    page = ctx.new_page()
    n = len(correos())
    ir(page, "index.php#contacto")
    page.fill("#r-nombre", nombre); page.select_option("#r-personas", "4"); page.fill("#r-email", email)
    page.fill("#r-fecha", fecha); page.fill("#r-mensaje", "Mesa cerca de la ventana")
    page.click("#btn-reserva")
    expect(page.locator("#alerta-exito")).to_be_visible()
    R.ok(True, "el sitio confirma el envío de la reserva")
    page.locator("#contacto").screenshot(path=str(SALIDA / "P25_reserva_enviada.png")); R.actual["evidencias"].append("P25_reserva_enviada.png")
    ctx.close()
    ir(cajero, "admin.php"); cajero.wait_for_selector("#panel:not(.d-none)")
    cajero.click("[data-tab='reservas']")
    fila = cajero.locator("#lista-reservas tr", has_text=nombre)
    expect(fila).to_contain_text("Pendiente")
    R.ok("4" in fila.inner_text() and "Mesa cerca de la ventana" in fila.inner_text(), "la reserva llega Pendiente con los mismos datos")
    cajero.select_option("#f-reservas", "")
    fila = cajero.locator("#lista-reservas tr", has_text=nombre)
    expect(fila).to_contain_text("Pendiente")
    fila.get_by_role("button", name="Confirmar").click()
    expect(cajero.locator("#alerta")).to_contain_text("confirmada")
    expect(cajero.locator("#lista-reservas tr", has_text=nombre)).to_contain_text("Confirmada")
    R.ok(True, "el cajero la confirma y queda Confirmada")
    R.captura(cajero, "reserva_confirmada")
    R.ok(esperar_correo(email, "confirmada", desde=n, segundos=120) is not None, "llega al outbox el correo 'Tu reserva en Al Sahara está confirmada'")


@caso("P07", "Reenvío del webhook de un pago ya aprobado")
def p07(order, email):
    # Se ejecuta dentro del contenedor provider-sim: allí está el secreto del webhook, que así nunca sale del contenedor.
    rc, ref = dc("exec", "-T", "mongo", "sh", "-c",
                 "mongosh --quiet -u root -p \"$(cat /run/secrets/mongo_root_password)\" --authenticationDatabase admin payments_db "
                 f"--eval 'const p=db.payments.findOne({{order_id:\"{order}\"}}); print(p.provider_ref+\" \"+p.monto)'")
    provider_ref, monto = ref.strip().split()[-2:]
    script = f"""
import json, time, uuid, httpx
from shared import signing
import os
S = os.environ['WEBHOOK_SECRET']; U = 'http://gateway:8000/api/v1/webhooks/payments'
def enviar(ev, firma=None):
    raw = json.dumps(ev, separators=(',', ':')).encode()
    h = {{'Content-Type': 'application/json', 'X-Signature': firma or 'sha256=' + signing.sign_bytes(S, raw)}}
    r = httpx.post(U, content=raw, headers=h, timeout=5)
    return r.status_code, r.text[:120], r.headers.get('x-correlation-id')
ev = {{'event_id': uuid.uuid4().hex, 'type': 'payment.succeeded', 'provider_ref': '{provider_ref}', 'amount': {monto}, 'ts': int(time.time())}}
print(json.dumps({{
  'aviso_aprobado_de_nuevo': enviar(ev),
  'mismo_evento_repetido': enviar(ev),
  'firma_invalida': enviar(dict(ev, event_id=uuid.uuid4().hex), 'sha256=' + '0' * 64),
  'evento_vencido_10_min': enviar(dict(ev, event_id=uuid.uuid4().hex, ts=int(time.time()) - 600)),
  'monto_distinto': enviar(dict(ev, event_id=uuid.uuid4().hex, amount={monto} - 1000)),
}}))
"""
    n_boletas = len([c for c in correos() if c.get("to") == email and c.get("subject", "").startswith("Boleta")])
    rc, out = dc("exec", "-T", "provider-sim", "python", "-c", script)
    res = json.loads(out.strip().splitlines()[-1])
    for k, (st, cuerpo, cid) in res.items():
        R.cid(cid, f"webhook {k} -> {st}")
    R.ok(res["aviso_aprobado_de_nuevo"][0] == 200 and "ignored" in res["aviso_aprobado_de_nuevo"][1], f"aviso aprobado sobre un pago ya aprobado: {res['aviso_aprobado_de_nuevo'][:2]}")
    R.ok(res["mismo_evento_repetido"][0] == 200 and "duplicate" in res["mismo_evento_repetido"][1], f"mismo event_id repetido: {res['mismo_evento_repetido'][:2]}")
    R.ok(res["firma_invalida"][0] == 401, f"firma inválida: {res['firma_invalida'][:2]}")
    R.ok(res["evento_vencido_10_min"][0] == 400, f"evento de hace 10 minutos: {res['evento_vencido_10_min'][:2]}")
    R.ok(res["monto_distinto"][0] == 422, f"monto distinto: {res['monto_distinto'][:2]}")
    time.sleep(3)
    n2 = len([c for c in correos() if c.get("to") == email and c.get("subject", "").startswith("Boleta")])
    R.ok(n2 == n_boletas, f"no se emite otra boleta ({n_boletas} antes, {n2} después)")
    _, logs = dc("logs", "--no-color", "svc-orders")
    pagados = [l for l in logs.splitlines() if "order_paid" in l and order in l]
    R.ok(len(pagados) == 1, f"svc-orders registra un solo 'order_paid' para el pedido ({len(pagados)})")


@caso("P26", "Referencia no autorizada en el secrets-manager")
def p26():
    script = ("import os, httpx; r = httpx.get(os.environ['SECRETS_MANAGER_URL'] + '/secrets/prov-webhook', "
              "headers={'X-Service-Id': os.environ['SERVICE_ID'], 'X-Service-Key': os.environ['SERVICE_KEY']}, timeout=5); "
              "print(r.status_code, r.text)")
    rc, out = dc("exec", "-T", "svc-clients", "python", "-c", script)
    linea = out.strip().splitlines()[-1]
    R.ok(linea.startswith("403"), f"svc-clients pide 'prov-webhook' (solo payments y provider-sim en policy.json): {linea}")
    R.ok("current" not in linea and "previous" not in linea, "la respuesta no contiene ningún valor de secreto")
    _, logs = dc("logs", "--no-color", "--tail", "50", "secrets-manager")
    lineas = [l for l in logs.splitlines() if "prov-webhook" in l]
    R.actual["log"] = lineas[-2:]
    R.ok(bool(lineas), f"el secrets-manager registra el intento: {lineas[-1] if lineas else 'sin línea'}")


@caso("P04", "Inventario detenido: mensaje con código de referencia y recuperación")
def p04(page):
    rc, out = dc("stop", "svc-inventory")
    R.ok(rc == 0, "docker compose stop svc-inventory")
    _, ps = dc("ps", "svc-inventory", "--all", "--format", "{{.Service}} {{.State}}")
    R.actual["ps_detenido"] = ps.strip()
    with page.expect_response(lambda r: r.url.split("?")[0] == API + "/products") as info:
        ir(page, "index.php")
    estado, cid = info.value.status, info.value.headers.get("x-correlation-id")
    R.cid(cid, f"GET /products con inventory detenido -> {estado}")
    expect(page.locator("#menuEstado")).to_contain_text("Código de referencia")
    texto = page.locator("#menuEstado").inner_text()
    R.ok(estado in (502, 503, 504), f"GET /products responde {estado}")
    R.ok(cid and cid[:16] in texto, f"la pantalla muestra '{texto}' con el mismo código que X-Correlation-Id")
    page.locator("#menu").screenshot(path=str(SALIDA / "P04_menu_sin_inventario.png")); R.actual["evidencias"].append("P04_menu_sin_inventario.png")
    _, logs = dc("logs", "--no-color", "--since", "5m", "gateway")
    R.actual["log"] = [l for l in logs.splitlines() if cid and cid in l][-3:]
    R.ok(bool(R.actual["log"]), f"el log del gateway tiene la línea con ese código ({len(R.actual['log'])})")
    dc("start", "svc-inventory")
    R.ok(esperar_sano("svc-inventory"), "svc-inventory vuelve a 'healthy'")
    cargar_menu(page)
    R.ok(page.locator("#menuGrid .al-sahara-dish").count() == 12, "al recargar, el menú vuelve con 12 platos")
    page.locator("#menu").screenshot(path=str(SALIDA / "P04_menu_recuperado.png")); R.actual["evidencias"].append("P04_menu_recuperado.png")


# ------------------------------------------------------------------ móvil
PAGINAS_MOVIL = ["index.php", "login.php", "registro.php", "pedido.php", "cuenta.php", "admin.php"]


def chequeo_movil(page, archivo):
    """Lista de chequeo de §6: sin desborde horizontal, menú colapsado, botones táctiles, texto legible."""
    ir(page, archivo)
    page.wait_for_load_state("networkidle")
    m = page.evaluate("""() => {
        const doc = document.documentElement;
        const vis = e => e && e.offsetParent !== null;
        const botones = [...document.querySelectorAll('button, .btn, input, select, a.nav-link')].filter(vis);
        const bajos = botones.filter(b => b.getBoundingClientRect().height < 32).map(b => (b.id || b.textContent || b.name || b.tagName).trim().slice(0, 25));
        const desbordan = [...document.querySelectorAll('body *')].filter(e => vis(e) && e.getBoundingClientRect().right > screen.width + 1
                           && !e.closest('.table-responsive') && getComputedStyle(e).position !== 'fixed').map(e => e.tagName + (e.id ? '#' + e.id : '') + '.' + [...e.classList].slice(0,2).join('.')).slice(0, 5);
        const toggler = document.querySelector('.navbar-toggler');
        const colapso = document.querySelector('.navbar-collapse');
        return {ancho: screen.width, layout: window.innerWidth, alto: window.innerHeight, scrollWidth: doc.scrollWidth,
                viewportMeta: !!document.querySelector('meta[name=viewport]'),
                toggler: vis(toggler), menuOculto: colapso ? getComputedStyle(colapso).display === 'none' : null,
                fuenteBase: parseFloat(getComputedStyle(document.body).fontSize), bajos: bajos.slice(0, 8), nBotones: botones.length,
                desbordan: desbordan};
    }""")
    return m


def corrida_movil(browser, p, admin_pw, cajero_pw):
    nombre = "390x844"
    disp = dict(p.devices["iPhone 12 Pro"])
    disp.pop("default_browser_type", None)

    @caso("P27", "Repetición en móvil 390x844 (emulación iPhone 12 Pro en Chrome) de P01, P05, P09 y P10 + lista de chequeo", nombre)
    def p27():
        R.actual["dispositivo"] = {k: disp[k] for k in ("viewport", "device_scale_factor", "is_mobile", "has_touch")}
        a = ESTADO["a"]
        ctx = preparar_contexto(browser, "cliente-a-movil", **disp)
        cli = ctx.new_page()
        actx = preparar_contexto(browser, "admin-movil", viewport={"width": 1920, "height": 1080})
        admin = actx.new_page(); login(admin, "admin@alsahara.cl", admin_pw)
        cctx = preparar_contexto(browser, "cajero-movil", **disp)
        caj = cctx.new_page(); login(caj, "cajero@alsahara.cl", cajero_pw)
        # lista de chequeo, sin sesión y con sesión
        filas = []
        vctx = preparar_contexto(browser, "visitante-movil", **disp)
        vis = vctx.new_page()
        for archivo in ["index.php", "login.php", "registro.php"]:
            filas.append((archivo, "visitante", chequeo_movil(vis, archivo)))
            vis.screenshot(path=str(SALIDA / f"P27_{archivo[:-4]}_visitante.png"), full_page=True); R.actual["evidencias"].append(f"P27_{archivo[:-4]}_visitante.png")
        login(cli, a["email"], a["clave"])
        for archivo in ["cuenta.php"]:
            filas.append((archivo, "cliente", chequeo_movil(cli, archivo)))
            cli.screenshot(path=str(SALIDA / f"P27_{archivo[:-4]}_cliente.png"), full_page=True); R.actual["evidencias"].append(f"P27_{archivo[:-4]}_cliente.png")
        filas.append(("admin.php", "cajero", chequeo_movil(caj, "admin.php")))
        caj.screenshot(path=str(SALIDA / "P27_admin_cajero.png"), full_page=True); R.actual["evidencias"].append("P27_admin_cajero.png")
        R.actual["chequeo"] = [{"pagina": f, "rol": r, **m} for f, r, m in filas]
        for f, r, m in filas:
            R.ok(m["scrollWidth"] <= m["ancho"], f"{f} ({r}): sin desborde horizontal (scrollWidth {m['scrollWidth']} ≤ {m['ancho']}){' ' + str(m['desbordan']) if m['desbordan'] else ''}")
            R.ok(m["viewportMeta"] and m["toggler"] and m["menuOculto"], f"{f}: meta viewport, botón ☰ visible y navegación colapsada")
            R.ok(m["fuenteBase"] >= 14, f"{f}: fuente base {m['fuenteBase']} px")
        # navegación colapsada: se abre con el botón
        vis.click(".navbar-toggler"); vis.wait_for_timeout(600)
        R.ok(vis.locator(".navbar-collapse").is_visible(), "el botón ☰ despliega la navegación")
        vis.screenshot(path=str(SALIDA / "P27_menu_desplegado.png")); R.actual["evidencias"].append("P27_menu_desplegado.png")
        vctx.close()
        # P01 móvil
        cargar_menu(cli)
        R.ok(cli.locator("#menuGrid .al-sahara-dish").count() == 12, "P01 móvil: 12 platos")
        cli.locator("#menu").screenshot(path=str(SALIDA / "P27_menu_movil.png")); R.actual["evidencias"].append("P27_menu_movil.png")
        # P05 móvil
        antes = stock(admin)
        n = len(correos())
        armar_pedido(cli)
        order, total = pagar(cli, "ok", "movil")
        numero, _ = confirmar_boleta(cli, "movil")
        boleta = esperar_correo(a["email"], "Boleta N° " + numero, desde=n, segundos=120)
        R.ok(boleta and f"Total: ${total:,}".replace(",", ".") in boleta["body"], f"P05 móvil: Boleta N° {numero} por ${total:,}".replace(",", "."))
        despues = stock(admin)
        R.ok(all(despues[s]["stock"] == antes[s]["stock"] - 1 for s in PLATOS_P05), "P05 móvil: stock -1 por plato")
        ESTADO["pedido_movil"] = order
        # P09 móvil: el cajero opera el panel en el teléfono
        codigo = order[-6:].upper()
        ir(caj, "admin.php"); caj.wait_for_selector("#panel:not(.d-none)"); caj.select_option("#f-pedidos", "")
        expect(caj.locator("article.al-sahara-admin-order", has_text="Pedido " + codigo)).to_be_visible()
        accion_panel(caj, codigo, "Pasar a preparación", "en preparación")
        accion_panel(caj, codigo, "Marcar listo", "listo")
        caj.once("dialog", lambda d: d.accept("Juan Soto"))
        accion_panel(caj, codigo, "Despachar", "en camino con Juan Soto")
        accion_panel(caj, codigo, "Marcar entregado", "entregado")
        caj.screenshot(path=str(SALIDA / "P27_panel_entregado_movil.png"), full_page=True); R.actual["evidencias"].append("P27_panel_entregado_movil.png")
        caj.click("[data-tab='productos']"); caj.wait_for_selector("#lista-productos .table-responsive")
        envuelta = caj.evaluate("() => { const w = document.querySelector('#lista-productos .table-responsive'); return {ancho: w.clientWidth, contenido: w.scrollWidth, pagina: document.documentElement.scrollWidth, vw: innerWidth}; }")
        R.ok(envuelta["pagina"] <= 390, f"tabla de productos: se desplaza dentro de su caja ({envuelta['contenido']} px en {envuelta['ancho']} px) sin mover la página")
        caj.screenshot(path=str(SALIDA / "P27_productos_movil.png"), full_page=False); R.actual["evidencias"].append("P27_productos_movil.png")
        ir(cli, "cuenta.php")
        expect(cli.locator("#pedidos > div", has_text="Pedido " + codigo)).to_contain_text("ENTREGADO")
        R.ok(True, f"P09 móvil: el cliente ve {codigo} ENTREGADO")
        R.captura(cli, "mi_cuenta_movil")
        ctx.close(); actx.close(); cctx.close()

    p27()
    p10(browser, etiqueta="movil", **disp)
    # pantalla más angosta: solo desborde
    @caso("P27b", "Desborde horizontal en 360x800", "360x800")
    def p27b():
        ctx = preparar_contexto(browser, "visitante-360", viewport={"width": 360, "height": 800}, is_mobile=True, has_touch=True, device_scale_factor=3)
        page = ctx.new_page()
        for archivo in ["index.php", "login.php", "registro.php", "pedido.php"]:
            m = chequeo_movil(page, archivo)
            R.ok(m["scrollWidth"] <= m["ancho"], f"{archivo}: scrollWidth {m['scrollWidth']} ≤ {m['ancho']}{' ' + str(m['desbordan']) if m['desbordan'] else ''}")
        page.screenshot(path=str(SALIDA / "P27b_pedido_360.png"), full_page=True); R.actual["evidencias"].append("P27b_pedido_360.png")
        ctx.close()
    p27b()


# ------------------------------------------------------------------ consola y cierre
def p30():
    R.caso("P30", "Consola del navegador sin errores de JavaScript en todas las pantallas")
    excepciones = [c for c in R.consola if c["tipo"] == "pageerror"]
    otros = [c for c in R.consola if c["tipo"] == "console.error" and "Failed to load resource" not in c["texto"]]
    vistos = {}
    for c in excepciones + otros:
        vistos.setdefault((c["texto"], c["url"]), c)
    for (texto, url) in list(vistos)[:10]:
        R.ok(False, f"{url.rsplit('/', 1)[-1]}: {texto}")
    if not vistos:
        R.ok(True, f"sin excepciones de JavaScript ({len(R.consola)} avisos 'Failed to load resource' esperados de las pruebas negativas)")
    R.cerrar()


def guardar(meta):
    datos = {"meta": meta, "casos": R.casos}
    (SALIDA / "resultados.json").write_text(json.dumps(datos, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    with open(SALIDA / "red.jsonl", "w", encoding="utf-8") as f:
        for r in R.red:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    (SALIDA / "consola.json").write_text(json.dumps(R.consola, ensure_ascii=False, indent=2), encoding="utf-8")
    if not ARGS.sin_docker:
        cids = {c["cid"] for caso_ in R.casos for c in caso_["cids"]} | {r["cid"] for r in R.red if r["cid"]}
        _, logs = dc("logs", "--no-color", "--timestamps", "--since", meta["inicio"], "gateway", "svc-orders", "svc-payments",
                     "graphql-gateway", "secrets-manager", "svc-notifier", timeout=300)
        claves = ("order_paid", "payment_resolved", "query_rejected", "webhook_", "mail_sent", "prov-webhook")
        utiles = [l for l in logs.splitlines() if any(c and c in l for c in cids) or any(k in l for k in claves)]
        (SALIDA / "logs_con_cid.txt").write_text(enmascarar("\n".join(utiles)) + "\n", encoding="utf-8")
    lineas = [f"# Resultados {meta['corrida']}", "",
              f"- Commit: `{meta['commit']}`  ", f"- Inicio: {meta['inicio']}  ", f"- Fin: {meta['fin']}  ",
              f"- Navegador: {meta['navegador']}  ", f"- Ejecutor: {meta['ejecutor']}  ", f"- Frontend: {meta['frontend']}", "",
              "| Caso | Viewport | Resultado | Evidencias |", "|---|---|---|---|"]
    for c in R.casos:
        lineas.append(f"| {c['id']} {c['nombre']} | {c['viewport']} | **{c['resultado']}** | {len(c['evidencias'])} capturas, {len(c['cids'])} cid |")
    for c in R.casos:
        lineas += ["", f"## {c['id']} {c['nombre']}", f"{c['inicio']} – {c.get('fin', '')} · {c['viewport']} · **{c['resultado']}**", ""]
        lineas += [f"- {'OK' if v['ok'] else 'FALLA'}: {v['texto']}" for v in c["verificaciones"]]
        if c["error"]:
            lineas.append(f"- ERROR: {c['error']}")
        if c.get("nota"):
            lineas.append(f"- Nota: {c['nota']}")
        if c["cids"]:
            lineas.append("- Correlación: " + "; ".join(f"`{x['cid']}` {x['que']}" for x in c["cids"][:8]))
        if c["evidencias"]:
            lineas.append("- Capturas: " + ", ".join(c["evidencias"]))
    (SALIDA / "resultados.md").write_text(enmascarar("\n".join(lineas)) + "\n", encoding="utf-8")


def main():
    seed = leer_seed()
    admin_pw, cajero_pw = seed["SEED_ADMIN_PASSWORD"], seed["SEED_CAJERO_PASSWORD"]
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=RAIZ, capture_output=True, text=True).stdout.strip()
    sucio = subprocess.run(["git", "status", "--porcelain", "--", ".", ":!tests_e2e"], cwd=RAIZ, capture_output=True, text=True).stdout.strip()
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        meta = {"corrida": ARGS.corrida, "commit": commit + (" (con cambios sin commit)" if sucio else ""),
                "inicio": R.inicio.isoformat(timespec="seconds"), "navegador": f"Chrome {browser.version} (Playwright, sin interfaz)",
                "ejecutor": ARGS.ejecutor, "frontend": FRONT, "solo": sorted(SOLO)}
        print(json.dumps(meta, ensure_ascii=False))
        escritorio = {"viewport": {"width": 1920, "height": 1080}}
        actx = preparar_contexto(browser, "admin", **escritorio); admin = actx.new_page()
        login(admin, "admin@alsahara.cl", admin_pw)
        cctx = preparar_contexto(browser, "cajero", **escritorio); cajero = cctx.new_page()
        login(cajero, "cajero@alsahara.cl", cajero_pw)
        vctx = preparar_contexto(browser, "visitante", **escritorio); visitante = vctx.new_page()

        forzar = bool(SOLO) and "P16" not in SOLO   # la cuenta A la necesitan casi todos los casos
        if forzar:
            SOLO.add("P16")
        p16(browser, admin)
        if forzar:
            SOLO.discard("P16")
        a = ESTADO["a"]; cli = a["page"]
        p17(browser); p18(browser); p19(browser)
        p01(visitante, admin)
        p03(cajero, visitante)
        pedido = p05(cli, admin, a["email"])
        if pedido:
            ESTADO["pedido"] = pedido
        rechazado = p06(cli, a["email"])
        if rechazado:
            p20(cli, admin, rechazado)
        p08(cli, admin)
        if pedido:
            p15(cajero, pedido["id"])
            p09(cajero, cli, pedido["id"], desde_listo=not (SOLO and "P15" not in SOLO))
            p12(browser, pedido["id"])
        p10(browser, **escritorio)
        p11(cajero)
        p13(browser)
        p14(cli)
        p22(admin)
        p25(browser, cajero)
        if not ARGS.sin_docker:
            if pedido:
                p07(pedido["id"], a["email"])
            p26()
        if not SOLO or "P27" in SOLO:
            corrida_movil(browser, p, admin_pw, cajero_pw)
        p23(admin)
        p24(admin)
        if not ARGS.sin_docker:
            p04(visitante)
        p30()
        meta["fin"] = datetime.now().astimezone().isoformat(timespec="seconds")
        guardar(meta)
        browser.close()
    print(f"\nEvidencia en {SALIDA}")
    for c in R.casos:
        print(f"  {c['id']:5} {c['resultado']:9} {c['nombre']}")
    return 0 if all(c["resultado"] == "Aprobada" for c in R.casos) else 1


if __name__ == "__main__":
    sys.exit(main())
