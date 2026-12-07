# Radar TCG

Comparador de precios de producto sellado de Pokémon TCG en tiendas de España, con alertas al móvil y mapa de tiendas y torneos.

Web: https://jhidalgo17.github.io/radar-tcg/ (en Android: Chrome → ⋮ → Instalar aplicación).

## Qué hace

- **Precios**: agrupa el mismo producto de varias tiendas y enseña el más barato con stock. Filtros por idioma (español, inglés, japonés…), tipo (ETB, caja de sobres, blíster…), tienda y stock. Historial del precio mínimo.
- **Colecciones**: cada producto se asocia a su set y serie con [TCGdex](https://tcgdex.dev) (nombres en español, inglés y japonés, logos y símbolos). Selector visual por serie.
- **Novedades**: productos nuevos en tienda, reposiciones y bajadas detectadas por el robot.
- **Avisos al instante (gratis)**: Telegram (`TELEGRAM_TOKEN` + `TELEGRAM_CHAT_ID`), Discord (`DISCORD_WEBHOOK`) y ntfy (`NTFY_TOPIC`). Filtros del canal general en `scripts/config.json` → `avisos`.
- **Alertas**: la campana 🔔 guarda una alerta en el navegador. «Avisarme en el móvil» abre una incidencia ya rellenada y el robot avisa por los canales configurados cuando el precio baja del límite o vuelve el stock.
- **Mapa**: tiendas cerca de tu ubicación o de un sitio que escribas, con filtros de especializadas, cadenas con TCG, torneos TCG / VGC / GO y Championship Points. Botón «Cómo llegar» de Google Maps.

## Robots (GitHub Actions, gratis)

| Script | Cuándo | Qué hace |
|---|---|---|
| `scripts/precios.py` | cada ~10 min | Lee cada tienda (Shopify, WooCommerce o página de búsqueda) y escribe `docs/data/precios.json`, `historial.json` y `cambios.json` |
| `scripts/alertas.py` | tras los precios | Canal general (nuevos, reposiciones, bajadas) y alertas personales (incidencias con la etiqueta `alerta`, solo las del dueño) por Telegram, Discord y ntfy |
| `scripts/sets.py` | los lunes | Sets y series de TCGdex en `docs/data/sets.json` |
| `scripts/tiendas.py` | los lunes | Tiendas de OpenStreetMap + `scripts/tiendas_extra.json` (torneos y CP verificados a mano) |

- Tiendas que se leen: `scripts/config.json`. Las grandes (Amazon, El Corte Inglés, Carrefour…) suelen bloquear a los robots; su estado sale en la web.
- Si dos ofertas del mismo producto no se agrupan bien, se puede forzar en `docs/data/agrupar.json` (`{"url de la oferta": "clave-del-grupo"}`).
- Avisos al móvil: crear el secreto `NTFY_TOPIC` (Settings → Secrets and variables → Actions).

## Pruebas

```
pip install -r requirements.txt pytest playwright && python -m playwright install chromium
python -m pytest -q tests
```

Datos de tiendas © colaboradores de OpenStreetMap (ODbL). Proyecto sin relación con The Pokémon Company.
