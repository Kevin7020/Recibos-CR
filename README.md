# Recibos CR

Integración para Home Assistant que muestra el estado de los recibos de servicios públicos de Costa Rica: monto pendiente, fecha de vencimiento y estado (al día, pendiente, por vencer o vencido).

Cada usuario agrega sus propios números de servicio desde la interfaz de Home Assistant. **Este repositorio no contiene identificadores de ninguna cuenta.**

## Proveedores soportados

| Proveedor | Servicio | Consulta | Identificador que se pide |
|---|---|---|---|
| [AcueductosCR](https://www.acueductoscr.com/recibos) (ASADAS) | Agua | Automática | Provincia, acueducto y número de paja |
| [CoopeAlfaroRuiz](https://www.coopealfaroruiz.com/consulta-pendientes) | Electricidad, internet | Automática | Código de servicio |
| [Liberty](https://libertycr.com/web/pago-factura-online) | Móvil, hogar | Automática | Número de teléfono (móvil) o de contrato (hogar) |
| [ICE / kölbi](https://www.grupoice.com/wps/portal/ICE/en-linea/consulta-de-facturas/) | Teléfono, electricidad | **Manual** | Número de servicio |

### ¿Por qué el ICE es manual?

La consulta pública del ICE está protegida con reCAPTCHA. La integración no intenta saltarse esa protección. Para el ICE se crean entidades editables (monto y vencimiento) y un botón **Marcar como pagado**. Así el recibo aparece en el mismo panel que los demás. Se pueden llenar a mano o desde una automatización, por ejemplo con un correo de factura electrónica procesado por otra integración.

## Instalación

### Marketplace (Home Assistant 2026.11 o posterior)

1. **Configuración → Marketplace → ⋮ → Agregar desde enlace** y pegá la URL de este repositorio. Hace falta tener una cuenta de GitHub conectada en el Marketplace.
2. Instalá **Recibos CR** y reiniciá Home Assistant.

### HACS (Home Assistant 2026.10 o anterior)

1. HACS → ⋮ → **Repositorios personalizados** → agregá la URL de este repositorio con la categoría *Integración*.
2. Instalá **Recibos CR** y reiniciá Home Assistant.

### Manual

Copiá `custom_components/recibos_cr` dentro de la carpeta `config/custom_components/` y reiniciá.

## Configuración

**Configuración → Dispositivos y servicios → Agregar integración → Recibos CR.** Elegí el proveedor y escribí el identificador. Cada servicio es una entrada: repetí el proceso por cada recibo.

En **Opciones** de cada entrada se puede cambiar:

- cada cuántas horas consultar (por defecto 6),
- cuántos días antes del vencimiento marcar el recibo como **por vencer** (por defecto 5).

## Entidades

Proveedores automáticos:

| Entidad | Descripción |
|---|---|
| `sensor.<servicio>_monto_pendiente` | Total pendiente en CRC. Atributos: `cliente`, `recibos` (lista con documento, periodo, monto y vencimiento), `url_consulta` |
| `sensor.<servicio>_vencimiento` | Fecha de vencimiento más próxima. Liberty no publica esta fecha, así que queda vacía |
| `sensor.<servicio>_estado` | `al_dia`, `pendiente`, `por_vencer` o `vencido`. Atributos: `consulta_en_pausa`, `proxima_consulta` |

ICE (manual): `number.<servicio>_monto_pendiente`, `date.<servicio>_vencimiento`, `button.<servicio>_marcar_como_pagado` y `sensor.<servicio>_estado`.

## Frecuencia de consulta

| Situación | Próxima consulta |
|---|---|
| Hay un monto pendiente | Según el intervalo configurado (6 horas por defecto) |
| Monto en 0 y todavía no se ha visto el recibo del mes | Una vez al día |
| El recibo del mes estaba pendiente y pasó a 0 | En pausa hasta el primer día del mes siguiente, a una hora distinta para cada servicio |

Pagar un recibo atrasado de un mes anterior no activa la pausa, porque todavía falta el del mes actual. Para consultar durante la pausa usá la acción `homeassistant.update_entity` sobre cualquier sensor del servicio.

El último resultado se guarda en Home Assistant. Al reiniciar se muestra de inmediato y, si toca consultar, se hace en segundo plano entre 30 y 120 segundos después.

## Ejemplo de tarjeta

```yaml
type: tile
entity: sensor.agua_casa_estado
name: Agua
features_position: bottom
```

## Limitaciones conocidas

- La integración lee las páginas públicas de consulta de cada proveedor. Si un proveedor cambia su sitio, la consulta puede fallar hasta que se actualice el parser. En ese caso las entidades quedan *no disponibles*; nunca muestran un falso «al día».
- Para AcueductosCR, CoopeAlfaroRuiz y Liberty, el caso «sin recibos pendientes» se reconoce por el texto de la página. Si ves *no disponible* con una cuenta al día, abrí un issue con el mensaje del registro.
- Las consultas son de solo lectura: la integración no paga recibos.

## Desarrollo

```bash
pip install pytest-homeassistant-custom-component beautifulsoup4
pytest tests
```

Las muestras HTML en `tests/fixtures` usan datos ficticios. No subas HTML con nombres o números reales.

Para agregar un proveedor:

1. Escribí el parser (función pura) en `parsers.py`.
2. Escribí la consulta HTTP en `api.py`.
3. Agregá el paso del config flow en `config_flow.py`.
4. Agregá las traducciones.

## Licencia

MIT
