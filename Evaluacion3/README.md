# Al Sahara: frontend integrado con backend seguro (Caso 27)
Evaluación 3, Desarrollo Web (UNAB): integración frontend–backend y validación basada en evidencias.
Integrantes: Daniel Ferreira, Rachel Mendoza.

Parte del backend de la Evaluación 2 (commit `ff84aec`, copia de `Evaluacion2`) y lo conecta con el frontend responsivo.
El informe de validación, la guía detallada de puesta en marcha y el paquete de evidencias se entregan aparte.

## Estructura
| Carpeta | Contenido |
|---|---|
| `frontend/` | PHP + Bootstrap + JS (XAMPP, puerto 8080). Todas las pantallas consumen la API: menú, registro, verificación, login, pedido, pago, Mi cuenta (GraphQL), reservas y el panel del restaurante para cajero y administrador (`admin.php`) |
| `gateway/` | API Gateway (8000, único público): lista blanca de rutas, cookie HttpOnly, roles, CSRF, límites, ID de correlación |
| `auth/` | Usuarios, Argon2id, sesiones, bloqueo por intentos (8100, privado) |
| `secrets-manager/` | Secretos por referencia, permisos por servicio (`policy.json`), rotación (8200, privado) |
| `shared/` | Código común: secretos, JWT interno, eventos, firma, ID de correlación |
| `svc-inventory/` | Catálogo, disponibilidad, stock atómico, promociones por día (hora de Chile), seed de los 12 platos (8400, privado) |
| `svc-clients/` | Registro, perfil, hasta 5 direcciones, mantenedor, baja con anonimización (8300, privado) |
| `svc-orders/` | Pedidos y estados, anulación con motivo, cobertura, boleta, despacho, reservas, reporte de ventas (8500, privado) |
| `svc-payments/` | Pago con el monto real, webhook firmado (HMAC) e idempotente, publica `pago.aprobado` (8600, privado) |
| `svc-notifier/` | Consume `notificaciones.correo`. **Doble de prueba**: escribe en `mail-outbox/outbox.jsonl` en vez de enviar |
| `provider-sim/` | **Doble de prueba** de la pasarela de pago, fuera de la red privada (9000) |
| `activemq/` | Colas de eventos entre servicios (STOMP): `pagos.aprobados`, `notificaciones.correo` |
| `graphql-gateway/` | `resumenPedido`, `misPedidos` (orders + inventory + payments) y `anularPedido`; autorización por campo, límites de profundidad (6), costo (1000) y campos raíz (5) (8700, privado) |
| `scripts/` | Generación de secretos, datos de prueba, evidencias y carga |
| `tests/` | Pruebas automáticas (pytest) |

## Resumen rápido
```
copy .env.example .env                    # ajustar FRONTEND_URL a la URL real del frontend
python scripts/gen_secrets.py             # una vez; crea ./secrets (ignorada por git)
docker compose up -d --build              # primera vez: 5 a 15 minutos
docker compose ps                         # los 12 contenedores en "healthy"
docker compose down                       # detener (down -v además borra los datos)
```
Cuentas de personal: `admin@alsahara.cl` y `cajero@alsahara.cl`; sus contraseñas están en `secrets/seed.env`,
que no está en el repositorio. Los clientes se registran desde `registro.php`, y el enlace de verificación llega a
`mail-outbox/outbox.jsonl`. Solo se usa la comuna Viña del Mar, que es la única con cobertura de despacho.

`FRONTEND_URL` y `ALLOWED_ORIGINS` (en `.env`) deben coincidir con la URL real del frontend en XAMPP. El equipo usa
Apache en el puerto 8080 y la carpeta del repositorio enlazada dentro de `htdocs`.

### Restaurar el estado inicial
```
docker compose down -v                    # borra los datos de MongoDB y ActiveMQ
del mail-outbox\outbox.jsonl              # vacía el correo de prueba
docker compose up -d                      # vuelven las cuentas de personal y los 12 platos
```
Para cambiar todas las claves: `docker compose down -v`, `python scripts/gen_secrets.py --force` y
`docker compose up -d --build`. Para cargar datos ficticios: `python scripts/seed_test_data.py` (ver su encabezado).

## Pruebas automáticas
No necesitan Docker: simulan MongoDB (`mongomock`), ActiveMQ y los servicios vecinos. Por eso sirven como regresión
de contratos y reglas, pero no reemplazan las pruebas de extremo a extremo desde el navegador.
```
python -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest tests -q          # 186 aprobadas, 1 omitida
```
`tests/test_consistencia.py` vigila que versiones, puertos, referencias de secretos, compose, Dockerfiles y llamadas
del frontend sigan cuadrando.

## Validación de extremo a extremo
`tests_e2e/e2e_validacion.py` recorre el sitio en Chrome con Playwright, contra el sistema levantado, en escritorio
(1920×1080) y en móvil emulado (iPhone 12 Pro y 360×800). Necesita Docker, XAMPP y el estado restaurado.
```
.venv\Scripts\pip install -r tests_e2eequirements.txt
.venv\Scripts\python tests_e2e\e2e_validacion.py --corrida RUN07 --ejecutor "Nombre"
```
Guarda capturas, resultados, respuestas del gateway con su `X-Correlation-Id`, errores de consola y las líneas de
log con esos IDs en `docs/evidencias/<corrida>/`, carpeta que no se versiona. Crea cuentas de cliente ficticias en
cada ejecución y no guarda contraseñas, cookies ni tokens. `--solo P01,P05,P12` ejecuta solo esas pruebas.

## Versiones verificadas
| Pieza | Versión |
|---|---|
| Python (pruebas e imágenes) | 3.12.16 (`python:3.12.16-slim`) |
| Paquetes | fijados en cada `requirements.txt` (fastapi 0.162.0, pydantic 2.14.2, pymongo 4.19.0, PyJWT 2.15.1, argon2-cffi 25.1.0, stomp.py 9.0.0, graphql-core 3.3.1…) |
| MongoDB | `mongo:7.0.45` |
| ActiveMQ Classic | `apache/activemq-classic:6.1.8` |
| Docker Desktop / Engine / Compose | 4.98.0 / 29.9.2 / v5.6.1 |
| XAMPP (frontend) | PHP 8.2.12, Apache en el puerto 8080 |

## Flujo de compra
1. `pedido.php` → `POST /orders` (solo slugs y cantidades): `orders` reserva stock en `inventory` y calcula precios; estado CREADO.
2. `pago.php` → `POST /payments`: `payments` pide a `orders` el monto real y devuelve la URL de la pasarela firmada.
3. En la pasarela (`provider-sim`, puerto 9000) se aprueba o rechaza, y el proveedor avisa al backend con un webhook firmado.
4. `payments` valida firma, ventana de 5 min, monto e idempotencia, y publica `pago.aprobado` en ActiveMQ.
5. `orders` consume el evento (idempotente por `event_id`), pasa a PAGADO, emite la boleta y encola el correo.
6. Un pedido sin pagar en 30 min se anula solo y devuelve el stock.

## Flujo de una solicitud y trazabilidad
navegador → gateway (valida Origin, ruta, verbo, cookie → `auth /session/verify`, rol) → servicio privado con
`X-Caller-Key` (credencial `gw-*`), `X-Internal-Identity` (JWT de 30 s para ese destino) y `X-Correlation-Id`.

El gateway devuelve el mismo `X-Correlation-Id` al navegador, y orders y payments lo escriben como `cid` en sus logs
de auditoría (`docker compose logs svc-orders`). En el camino del pago, el log `order_paid` de orders registra el
`event_id` (`pago-<id del pago>`) que lo une con el log `payment_resolved` de payments. Los logs de auditoría no
incluyen direcciones, contactos ni tokens.

## Componentes condicionales
No hay servicio de analítica ni comunicación gRPC. La comunicación síncrona es HTTP/JSON dentro de la red privada,
la asíncrona usa ActiveMQ, y el reporte de ventas (RF9) lo calcula `svc-orders` bajo demanda.
