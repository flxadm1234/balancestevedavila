# PROMPT PARA IA — Integración de la API de Facturación SUNAT (Tenant OVBRA)

> Copia todo este documento como prompt/contexto en cualquier IA (Claude, GPT, Cursor, Copilot…) para que integre la emisión de **facturas electrónicas SUNAT** en un proyecto nuevo. No requiere que la IA tenga acceso al código fuente de la API: todo lo necesario está aquí.

---

## 0. Rol y objetivo

Actúa como **desarrollador backend senior especializado en integraciones REST**. Tu tarea es integrar, en el proyecto del usuario, la emisión de **facturas electrónicas (Tipo 01)** contra una API REST multi-tenant de facturación SUNAT (Perú). Debes implementar:

1. Autenticación por headers.
2. Creación de factura (`POST /facturas`).
3. Polling del estado SUNAT hasta `aceptado` / `rechazado`.
4. Descarga de PDF, XML firmado y CDR.
5. Manejo de errores y buenas prácticas (sin exponer secretos en frontend).

El flujo es **asíncrono**: al crear la factura, el sistema la encola y un worker la envía a SUNAT. El estado se consulta por polling.

---

## 1. Datos de conexión (Tenant OVBRA)

| Parámetro | Valor |
|-----------|-------|
| **Base URL** | `https://sunatapi.sinanemia.site/api/v1` |
| **RUC emisor** | `20613656180` |
| **Razón social** | OVBRA NORESTE SELVA E.I.R.L. |
| **Serie de factura** | `F001` (facturas) · `B001` (boletas) |
| **Header `X-Api-Key`** | `REEMPLAZAR_EN_ENV` |
| **Header `X-Api-Secret`** | `REEMPLAZAR_EN_ENV` |

> ⚠️ Estos secretos van **solo en el backend** (variables de entorno / `.env`). Nunca en código de frontend, móvil, ni repositorios públicos.

Ejemplo `.env`:

```env
SUNAT_API_BASE_URL=https://sunatapi.sinanemia.site/api/v1
SUNAT_API_KEY=REEMPLAZAR_EN_ENV
SUNAT_API_SECRET=REEMPLAZAR_EN_ENV
SUNAT_FACTURA_SERIE=F001
```

---

## 2. Autenticación

Todos los endpoints (excepto `POST /registro` y `GET /planes`) requieren **dos headers**:

```http
X-Api-Key: {SUNAT_API_KEY}
X-Api-Secret: {SUNAT_API_SECRET}
Accept: application/json
Content-Type: application/json
```

Si faltan o son inválidos → HTTP `401`.

---

## 3. Formato de respuesta unificado

La API siempre responde con este sobre JSON en español:

**Éxito:**
```json
{ "estado": "exito", "mensaje": "...", "datos": { ... } }
```

**Error:**
```json
{ "estado": "error", "mensaje": "...", "errores": { "campo": ["mensaje"] } }
```

**Paginado** (`datos.datos` + `datos.paginacion`):
```json
{
  "estado": "exito",
  "datos": {
    "datos": [ ... ],
    "paginacion": { "pagina_actual": 1, "ultima_pagina": 5, "por_pagina": 15, "total": 67 }
  }
}
```

Regla: interpreta éxito solo cuando `estado === "exito"`.

---

## 4. Crear factura — `POST /facturas`

### 4.1 Body mínimo funcional

```json
{
  "serie": "F001",
  "fecha_emision": "2026-04-18",
  "cliente": {
    "tipo_doc": "6",
    "num_doc": "20555666777",
    "razon_social": "ACME CORP SAC",
    "direccion": "JR. ACME 456 - LIMA"
  },
  "items": [
    {
      "descripcion": "SERVICIO DE CONSULTORIA",
      "unidad": "ZZ",
      "cantidad": 1,
      "precio_unitario": 1000.00,
      "tip_afe_igv": "10"
    }
  ]
}
```

### 4.2 Body completo (con todos los campos)

```json
{
  "serie": "F001",
  "sucursal_id": 3,
  "cod_local": "0000",
  "fecha_emision": "2026-04-18",
  "fecha_vencimiento": "2026-05-18",
  "tipo_operacion": "0101",
  "tipo_moneda": "PEN",
  "forma_pago": "Contado",

  "cliente": {
    "tipo_doc": "6",
    "num_doc": "20555666777",
    "razon_social": "ACME CORP SAC",
    "direccion": "JR. ACME 456 - LIMA",
    "email": "facturas@acme.com",
    "telefono": "+51 12345678"
  },

  "items": [
    {
      "codigo": "P001",
      "cod_producto_sunat": "10191509",
      "descripcion": "LAPTOP HP PAVILION 15",
      "unidad": "NIU",
      "cantidad": 2,
      "precio_unitario": 2950.00,
      "tip_afe_igv": "10",
      "porcentaje_igv": 18
    }
  ],

  "observacion": "Pedido #12345",

  "pagos": [
    { "metodo": "yape", "monto": 177.00, "referencia": "YP-2026-0001" }
  ]
}
```

### 4.3 Campos raíz

| Campo | Tipo | Obligatorio | Notas |
|-------|------|-------------|-------|
| `serie` | string(4) | ✅ | Debe empezar con `F` (ej. `F001`) o 4 dígitos |
| `sucursal_id` | integer | ❌ | OVBRA Sede Principal = `3`. Sin este campo la factura no queda asociada a ninguna sede |
| `cod_local` | string(4) | ❌ | Default: el de la sucursal principal (`0000`) |
| `fecha_emision` | date `yyyy-mm-dd` | ✅ | |
| `fecha_vencimiento` | date | ⚠️ | **Obligatorio si `forma_pago=Credito`** |
| `tipo_operacion` | string | ❌ | Cat. 51 (default `0101` = venta interna) |
| `tipo_moneda` | string | ❌ | `PEN` (default) · `USD` · `EUR` |
| `forma_pago` | string | ❌ | `Contado` (default) · `Credito` |
| `leyenda` | string(500) | ❌ | Leyenda custom |
| `observacion` | string(500) | ❌ | |

### 4.4 Cliente

| Campo | Obligatorio | Notas |
|-------|-------------|-------|
| `tipo_doc` | ✅ | Cat. 06. **Factura = `6` (RUC)**. RUC: 11 dígitos, inicia con `10`, `15`, `17` o `20` |
| `num_doc` | ✅ | máx 15 |
| `razon_social` | ✅ | máx 1500 |
| `direccion` | ❌ | máx 500 |
| `email`, `telefono` | ❌ | |

### 4.5 Items

| Campo | Obligatorio | Notas |
|-------|-------------|-------|
| `descripcion` | ✅ | máx 500 |
| `unidad` | ✅ | UN/CEFACT |
| `cantidad` | ✅ | > 0 |
| `precio_unitario` | ✅ | **CON IGV incluido** (importante) |
| `tip_afe_igv` | ❌ | Cat. 07, default `10` (gravado - operación onerosa) |
| `porcentaje_igv` | ❌ | default `18` |
| `codigo` | ❌ | Código interno del producto |
| `cod_producto_sunat` | ❌* | UNSPSC 8 dígitos. *Obligatorio desde 01/01/2027 si el RUC está en el padrón |
| `descuentos` | ❌ | Descuento por ítem |
| `icbper`, `factor_icbper` | ❌ | Bolsas plásticas (Ley 30884) |

**Unidades UN/CEFACT frecuentes:** `NIU` (unidad), `KGM` (kg), `LTR` (litro), `MTR` (metro), `ZZ` (servicios), `BG` (bolsa), `BX` (caja), `DZN` (docena), `PK` (paquete), `HUR` (hora), `DAY` (día), `MON` (mes).

**Cálculo clave:** `precio_unitario` es **con IGV**. Valor de venta sin IGV = `precio_unitario ÷ 1.18`.

### 4.6 Códigos `tip_afe_igv` (Cat. 07) más usados

| Código | Significado |
|--------|-------------|
| `10` | Gravado – operación onerosa (default) |
| `20` | Exonerado |
| `30` | Inafecto |
| `15` | Gravado – operación gratuita (bonificación) |
| `40` | Exportación |

### 4.7 Respuesta `201 Created`

```json
{
  "estado": "exito",
  "mensaje": "Factura creada y encolada para envío a SUNAT.",
  "datos": {
    "id": 123,
    "serie": "F001",
    "correlativo": "00000123",
    "numero_completo": "F001-123",
    "mto_oper_gravadas": "5977.00",
    "mto_igv": "1075.86",
    "mto_imp_venta": "7052.86",
    "sunat_status": "pendiente",
    "sunat_code": null,
    "sunat_description": null
  }
}
```

> Guarda `datos.id` — es el identificador para consultar estado y descargar documentos.

---

## 5. Consultar estado — polling

### `GET /facturas/{id}`

```bash
curl https://sunatapi.sinanemia.site/api/v1/facturas/123 \
  -H "X-Api-Key: {k}" -H "X-Api-Secret: {s}"
```

El estado está en `datos.sunat_status` (o `datos.sunat.estado` según la versión del recurso).

### Estados posibles (`sunat_status`)

| Estado | Significado | Acción |
|--------|-------------|--------|
| `pendiente` | Creada / encolada, aún no enviada | Esperar |
| `enviado` | En SUNAT, esperando respuesta | Seguir haciendo polling |
| `aceptado` | ✅ Aceptada por SUNAT | Descargar PDF/XML/CDR |
| `rechazado` | ❌ Error SUNAT | Leer `sunat_code` + `sunat_description`, corregir con `PUT` |
| `anulado` | Anulada por comunicación de baja | — |
| `anulacion_en_proceso` | Baja en curso | Esperar |

### Estrategia de polling recomendada

- Intervalo: **cada 3–5 segundos**.
- Timeout máximo: **~60 segundos**. Si tras el timeout sigue `pendiente`/`enviado`, deja la factura en cola y reintenta luego (el worker sigue).
- Salir del bucle cuando el estado sea `aceptado` o `rechazado`.

---

## 6. Descargar documentos

### PDF (para imprimir/enviar al cliente)
```
GET /facturas/{id}/pdf            → formato A4 (default)
GET /facturas/{id}/pdf?format=a5
GET /facturas/{id}/pdf?format=ticket-80
GET /facturas/{id}/pdf?format=ticket-58
```
Respuesta: `Content-Type: application/pdf`.

### XML firmado
```
GET /facturas/{id}/xml
```
Respuesta: `application/xml`, `Content-Disposition: attachment; filename="F001-123.xml"`.

### CDR (Constancia de Recepción SUNAT)
```
GET /facturas/{id}/cdr
```
Devuelve un ZIP. **`404` si aún no hay CDR** (estado `pendiente`/`enviado`).

> Descarga CDR solo cuando el estado sea `aceptado` (o `rechazado`, donde el CDR trae el motivo).

---

## 7. Manejo de errores

| HTTP | Significado | Qué hacer |
|------|-------------|-----------|
| `401` | API Key/Secret inválidos | Revisar credenciales |
| `404` | Recurso no existe (o CDR no listo) | Esperar / verificar id |
| `422` | Error de validación (local o SUNAT) | Leer `errores`, corregir body |
| `500` | Error interno | Reintentar |
| `502` | SUNAT no disponible | Reintentar más tarde |

**Si `sunat_status=rechazado`:** muestra `sunat_code` y `sunat_description`. Corrige los datos y haz `PUT /facturas/{id}` (solo válido si **no** está aceptada) → se recalcula y se reencola automáticamente.

Errores SUNAT comunes:
- `0102` → usuario/clave SOL incorrectos (config del tenant, no del integrador).
- `0111` → el usuario SOL no tiene perfil de emisión (config del tenant).
- `0140` → ya existe un documento igual "En Proceso" (reenvío duplicado).

---

## 8. Otros endpoints útiles

| Método | Ruta | Uso |
|--------|------|-----|
| `GET` | `/facturas` | Listar (filtros: `sunat_status`, `fecha_desde`, `fecha_hasta`, `cliente`, `serie`, `sucursal_id`, `por_pagina`, etc.) |
| `PUT` | `/facturas/{id}` | Actualizar (solo si NO aceptada) → resetea a `pendiente` y reencola |
| `POST` | `/facturas/{id}/reenviar` | Forzar reenvío a SUNAT |
| `POST` | `/facturas/{id}/pagos` | Registrar pago |
| `GET` | `/sucursales` | Obtener `sucursal_id` de OVBRA (Sede Principal = `3`) |
| `POST` | `/boletas` | Boleta (Tipo 03) — mismo esquema, pero puede ir con DNI (`tipo_doc=1`) o sin documento (`tipo_doc=0`) |

Métodos de pago válidos: `efectivo`, `yape`, `plin`, `tunki`, `transferencia`, `tarjeta_credito`, `tarjeta_debito`, `deposito`, `cheque`, `otro`.

---

## 9. Reglas de negocio clave

- **Correlativo automático** por serie y tenant (no lo envíes).
- Los **totales se recalculan** en el servidor desde los items.
- **IGV default** 18%.
- **Factura → cliente RUC obligatorio** (`tipo_doc=6`). Boleta admite DNI/sin documento.
- **`fecha_vencimiento`** solo obligatoria si `forma_pago=Credito` (y en ese caso `cuotas[]` obligatorias).
- **SUNAT rechaza comprobantes con más de 5 días de antigüedad** → emite con fecha reciente.
- Montos redondeados a 2 decimales.

---

## 10. Buenas prácticas de integración

1. **Backend como proxy**: el frontend/móvil llama a TU backend, y tu backend llama a esta API con los headers secretos. Nunca expongas `X-Api-Secret`.
2. **Idempotencia**: guarda el `id` devuelto por la API junto a tu pedido/venta antes de hacer polling, para no duplicar facturas si tu proceso se reintenta.
3. **Polling en background**: no bloquees la UI esperando a SUNAT. Usa un job/cola y notifica cuando llegue a `aceptado`.
4. **Almacena evidencias**: guarda el PDF, XML y CDR en tu storage asociados al `id`.
5. **Manejo de rechazos**: expón el `sunat_code`/`sunat_description` al usuario y permite corregir vía `PUT`.
6. **Reintentos**: en `502`/`500` usa backoff exponencial; en `422` no reintentes (corrige el body).

---

## 11. Ejemplo de flujo completo (pseudocódigo)

```js
// 1) Crear factura
const crear = await fetch(`${BASE}/facturas`, {
  method: "POST",
  headers: {
    "X-Api-Key": KEY,
    "X-Api-Secret": SECRET,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({
    serie: "F001",
    fecha_emision: "2026-04-18",
    cliente: { tipo_doc: "6", num_doc: "20555666777", razon_social: "ACME CORP SAC" },
    items: [{ descripcion: "SERVICIO", unidad: "ZZ", cantidad: 1, precio_unitario: 1000, tip_afe_igv: "10" }],
  }),
});
const { datos } = await crear.json();   // datos.id, datos.numero_completo

// 2) Polling del estado
let estado = "pendiente";
for (let i = 0; i < 20 && !["aceptado", "rechazado"].includes(estado); i++) {
  await new Promise(r => setTimeout(r, 4000));
  const det = await fetch(`${BASE}/facturas/${datos.id}`, { headers: H });
  const json = await det.json();
  estado = json.datos?.sunat_status || json.datos?.sunat?.estado;
}

// 3) Si aceptado → descargar PDF, XML y CDR
if (estado === "aceptado") {
  const pdf = await fetch(`${BASE}/facturas/${datos.id}/pdf`, { headers: H });
  const xml = await fetch(`${BASE}/facturas/${datos.id}/xml`, { headers: H });
  const cdr = await fetch(`${BASE}/facturas/${datos.id}/cdr`, { headers: H });
  // guardar buffers...
}
```

---

## 12. Instrucciones finales para la IA

Al integrar en el proyecto del usuario:

1. Pregunta únicamente el **stack/tecnología** del proyecto destino si no es evidente.
2. Implementa un **cliente/servicio** único (clase o módulo) que centralice: base URL, headers, `crearFactura()`, `consultarEstado(id)`, `descargarPdf/Xml/Cdr(id)`.
3. Lee credenciales y base URL desde **variables de entorno**, nunca hardcodeadas.
4. Respeta el **formato de respuesta** `{estado, mensaje, datos}` al parsear.
5. No inventes endpoints: usa exactamente los listados en este documento bajo `/api/v1`.
6. No modifiques la configuración del tenant RAMOZI — esta integración es exclusiva de **OVBRA (RUC 20613656180)**.
