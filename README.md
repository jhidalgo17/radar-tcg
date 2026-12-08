# 🃏 Radar TCG

Comparador gratuito de precios de **producto sellado de Pokémon TCG** en tiendas de España (o que envían a España), con **avisos al instante en Discord/Telegram** y **mapa de tiendas y torneos**.

**👉 Web: https://jhidalgo17.github.io/radar-tcg/**. Se puede instalar como app: en Android, Chrome → ⋮ → Instalar aplicación; en iPhone, Safari → Compartir → Añadir a pantalla de inicio.

| Tiendas leídas | Ofertas | Productos | En varias tiendas | Tiendas en el mapa | Revisión |
|:-:|:-:|:-:|:-:|:-:|:-:|
| ~100 | ~14.000 | ~8.500 | ~1.400 | ~680 | cada 10 min |

*Cifras de diciembre de 2026; las del momento aparecen en la propia web.*

## ✨ Qué hace

- **💶 Precios comparados**: junta el mismo producto de todas las tiendas y destaca el más barato con stock. Muestra el historial del precio mínimo y el porcentaje de chollo.
- **🔎 Filtros visuales**:
  - idioma, con banderas: español, inglés, japonés…;
  - tipo, con iconos: ETB, caja de sobres, blíster, lata, mazo…;
  - colección, con los logos de cada set;
  - tienda y stock;
  - palabras que no quieras ver.
- **🗂️ Colecciones**: cada producto se asocia a su set y serie con [TCGdex](https://tcgdex.dev), con nombres en español, inglés y japonés.
- **🆕 Novedades**: productos nuevos, reposiciones y bajadas de precio detectadas por el robot.
- **🔔 Alertas**:
  - el **canal general** (Discord, Telegram o ntfy) avisa de todo lo nuevo;
  - las **alertas personales** avisan cuando un producto baja de un precio o vuelve a tener stock.
- **🗺️ Mapa**:
  - tiendas cerca de ti o del sitio que escribas;
  - filtros de tienda especializada, cadena con TCG, torneos TCG / VGC / GO y Championship Points;
  - botón «Cómo llegar».
- **🌍 Envío**: solo entran tiendas de España o que envían a España. En cada producto se indica si viene de la UE o si puede pagar aduana.

## ⚙️ Cómo funciona (todo gratis, nada depende de un PC)

```
cron-job.org ──(cada 10 min)──▶ GitHub Actions ──▶ lee las tiendas ──▶ docs/data/*.json ──▶ GitHub Pages (web)
                                                        └──▶ cambios ──▶ Discord / Telegram / ntfy
```

| Script | Cuándo | Qué hace |
|---|---|---|
| `scripts/precios.py` | cada 10 min | Lee todas las tiendas en paralelo y escribe `precios.json`, `historial.json` y `cambios.json` |
| `scripts/alertas.py` | tras los precios | Envía el canal general y las alertas personales |
| `scripts/descubrir.py` | domingos | Prueba las ~230 tiendas candidatas: plataforma, si venden Pokémon y si envían a España |
| `scripts/sets.py` | lunes | Sets y series de TCGdex |
| `scripts/tiendas.py` | lunes | Tiendas del mapa (OpenStreetMap + `tiendas_extra.json`, con torneos y CP verificados a mano) |

### Lectores de tiendas

Cada tienda se lee por la vía más limpia que ofrece:

- **Shopify**: `products.json` y colecciones; separa las variantes por idioma.
- **WooCommerce**: Store API o, si no la tiene, búsqueda y categorías en HTML.
- **PrestaShop**: 1.7 y 1.6.
- **Magento 2**: GraphQL.
- **VTEX**.
- **JSON-LD** (schema.org).
- **Páginas de búsqueda**.

El robot respeta `robots.txt` y siempre se identifica como Radar TCG: no se hace pasar por un navegador ni usa proxies. Las cadenas grandes (El Corte Inglés, Carrefour, Fnac…) bloquean a los robots, y su estado aparece en la web.

### Lanzado externo cada 10 minutos

El cron propio de GitHub no es puntual, así que [cron-job.org](https://cron-job.org) llama cada 10 minutos a la API `workflow_dispatch` de `datos.yml`. Lo hace con un token *fine-grained* que solo puede lanzar Actions de este repositorio.

## 🔐 Configuración

En **Settings → Secrets and variables → Actions**, crea los secretos de los canales que quieras usar:

| Secreto | Canal |
|---|---|
| `DISCORD_WEBHOOK` | Webhook de un canal de Discord |
| `TELEGRAM_TOKEN` + `TELEGRAM_CHAT_ID` | Bot de Telegram |
| `NTFY_TOPIC` | Tema de [ntfy](https://ntfy.sh) (notificaciones en el móvil) |

- **Filtros del canal general**: `scripts/config.json` → `avisos` (idiomas, bajada mínima en %, máximo de mensajes, palabras excluidas).
- **Aviso de prueba**: Actions → Datos → Run workflow → marca «Enviar un aviso de prueba».
- **Añadir tiendas**: añade el dominio a `scripts/candidatas.json` y lanza *Descubrir*. También puedes probar solo unos dominios con el campo «Solo estos dominios».
- **Corregir agrupaciones**: `docs/data/agrupar.json` (`{"url de la oferta": "clave-del-grupo"}`).

## 🧪 Pruebas

```
pip install -r requirements.txt pytest playwright && python -m playwright install chromium
python -m pytest -q tests
```

Hay pruebas de los lectores y de la web, con simulación de distintos tipos de usuario: coleccionista, jugador bilingüe, primera visita sin datos, mapa con y sin ubicación…

---

Datos de tiendas © colaboradores de OpenStreetMap (ODbL). Datos de sets: TCGdex. Proyecto sin ánimo de lucro y sin relación con The Pokémon Company, Nintendo ni las tiendas enlazadas.
