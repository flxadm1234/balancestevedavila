# SUNAT Consulta RUC API

API en Python/FastAPI para consultar la página pública de SUNAT por:

- RUC
- Documento de identidad
- Nombre o razón social

## Producción

URL base pública:

`https://stevedavila.com/consulta-ruc-api`

Swagger:

`https://stevedavila.com/consulta-ruc-api/docs`

OpenAPI JSON:

`https://stevedavila.com/consulta-ruc-api/openapi.json`

## Endpoints públicos

### Health

```bash
curl "https://stevedavila.com/consulta-ruc-api/health"
```

### Health profundo (readiness real)

Verifica que el navegador realmente pueda alcanzar SUNAT (DNS + Cloudflare + sesión).
Devuelve `200` si todo está bien o `503` si no puede llegar a SUNAT.

```bash
curl "https://stevedavila.com/consulta-ruc-api/health/deep"
```

### Consulta por RUC

```bash
curl "https://stevedavila.com/consulta-ruc-api/consulta/ruc/10727016444"
```

### Consulta por documento

`tipo_documento`:

- `1` = DNI
- `4` = Carnet de extranjería
- `7` = Pasaporte
- `A` = Cédula diplomática

```bash
curl "https://stevedavila.com/consulta-ruc-api/consulta/documento/72701644?tipo_documento=1"
```

### Consulta por nombre o razón social

```bash
curl "https://stevedavila.com/consulta-ruc-api/consulta/razon-social?nombre=felix%20augusto%20ramirez%20mazuca"
```

## Ejemplos de consumo

### JavaScript / fetch

```javascript
const url = "https://stevedavila.com/consulta-ruc-api/consulta/ruc/10727016444";
const response = await fetch(url);
const data = await response.json();
console.log(data);
```

### Python / requests

```python
import requests

url = "https://stevedavila.com/consulta-ruc-api/consulta/documento/72701644?tipo_documento=1"
response = requests.get(url, timeout=60)
response.raise_for_status()
data = response.json()
print(data)
```

### PHP

```php
<?php
$url = "https://stevedavila.com/consulta-ruc-api/consulta/razon-social?nombre=felix%20augusto%20ramirez%20mazuca";
$json = file_get_contents($url);
$data = json_decode($json, true);
print_r($data);
```

## Respuesta esperada

Las consultas de prueba devolvieron:

- RUC: `10727016444`
- Nombre: `RAMIREZ MAZUCA FELIX AUGUSTO`
- Documento: `DNI 72701644`
- Estado: `ACTIVO`
- Condición: `HABIDO`

## Desarrollo local

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --reload
```

Rutas locales:

- `http://127.0.0.1:8000/consulta/ruc/10727016444`
- `http://127.0.0.1:8000/consulta/documento/72701644?tipo_documento=1`
- `http://127.0.0.1:8000/consulta/razon-social?nombre=felix%20augusto%20ramirez%20mazuca`
- `http://127.0.0.1:8000/consulta-ruc-api/docs`

## Despliegue actual en VPS

- Ruta app: `/home/felix/apps/consulta-ruc-api`
- Servicio systemd: `consulta-ruc-api.service`
- Watchdog systemd: `consulta-ruc-api-watchdog.service` + `consulta-ruc-api-watchdog.timer` (cada 1 min)
- Puerto interno app: `5007`
- Publicación externa: Nginx en `stevedavila.com/consulta-ruc-api`

## Resiliencia 24/7 (blindaje)

La API está diseñada para auto-recuperarse. Capas de protección:

1. **Timeouts acotados en la app** (`main.py` / `client.py`):
   - Warmup: 3 intentos x 30s.
   - `fetch` a SUNAT: 45s máximo.
   - Consulta total: 90s -> responde `504` en vez de colgarse (nunca deja el lock bloqueado).
2. **Reciclado del navegador**: se reinicia cada `SUNAT_MAX_QUERIES` (150) consultas
   para evitar fugas de memoria.
3. **systemd con reinicio ilimitado**: `Restart=always`, `StartLimitIntervalSec=0`,
   `RestartSec=3`. Si el proceso muere o se cuelga, vuelve solo.
4. **Blindaje de recursos**: `MemoryHigh=1300M`, `MemoryMax=1800M`
   (si crece de más, systemd lo reinicia), `OOMScoreAdjust=500` (se sacrifica antes
   que los servicios críticos), `Nice=5` (no compite por CPU).
5. **Watchdog externo** (`consulta-ruc-api-watchdog.timer`, cada 1 min):
   - **Guardia de DNS**: si `e-consultaruc.sunat.gob.pe` no resuelve, reescribe
     `/etc/resolv.conf` con DNS públicos (1.1.1.1, 8.8.8.8) y limpia la caché.
   - **Liveness**: si `/health` no responde, reinicia el servicio.
   - **Readiness profundo** (cada ~10 min): si `/health/deep` falla 2 veces seguidas,
     reinicia el servicio.

## Comandos útiles en el VPS

```bash
sudo systemctl status consulta-ruc-api.service
sudo systemctl restart consulta-ruc-api.service
sudo journalctl -u consulta-ruc-api.service -n 100 --no-pager

# Watchdog
sudo systemctl status consulta-ruc-api-watchdog.timer
sudo systemctl list-timers consulta-ruc-api-watchdog.timer
sudo journalctl -u consulta-ruc-api-watchdog.service -n 50 --no-pager

# Pruebas locales
curl http://127.0.0.1:5007/health
curl http://127.0.0.1:5007/health/deep
```

## Arquitectura (por qué usa un navegador)

La página de SUNAT (`e-consultaruc.sunat.gob.pe`) está protegida por **Cloudflare**.
Las peticiones hechas con `requests`/`curl` desde el VPS reciben un **403** con la
pantalla *"Just a moment..."* (desafío de Cloudflare), aunque el mismo código
funcione desde una red residencial.

Por eso la API resuelve la consulta ejecutando un **navegador real (Playwright +
Chromium)** dentro del VPS:

1. Abre la página de búsqueda con User-Agent de Chrome real (evita la marca
   `HeadlessChrome`, que Cloudflare detecta).
2. Supera el desafío de Cloudflare (cookies `cf_clearance`).
3. Ejecuta el `POST` a SUNAT **desde dentro de la página** ya validada
   (`fetch` con `credentials: same-origin`), usando la huella TLS del navegador.
4. Decodifica el HTML respetando el charset (SUNAT sirve en Latin-1), y lo
   procesa con el parser.

El navegador se mantiene vivo y se reutiliza entre consultas; las peticiones se
serializan con un lock para no saturar SUNAT.

## Notas

- SUNAT puede cambiar HTML, validaciones o flujo interno en cualquier momento.
- SUNAT está detrás de Cloudflare: si bloquea la IP del VPS, habría que renovar la
  sesión del navegador o usar un proxy residencial.
- La API tiene CORS abierto para facilitar consumo desde aplicaciones web externas.
- El RUC originalmente escrito como `1072701644` no es válido porque tiene 10 dígitos; en las pruebas reales se confirmó el RUC correcto `10727016444`.

## Dependencias del sistema (VPS)

- Chromium de Playwright en:
  `/home/felix/.cache/ms-playwright/chromium-1234/chrome-linux64/chrome`
- La ruta se puede sobreescribir con la variable de entorno `SUNAT_CHROME_PATH`
  (ya configurada en el servicio `systemd`).

