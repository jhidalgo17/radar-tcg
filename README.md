<p align="center"><img src="assets/banner.png" alt="Radar TCG: precios de Pokémon TCG en España, con avisos al instante" width="100%"></p>

<p align="center">
  <a href="https://jhidalgo17.github.io/radar-tcg/"><img alt="Abrir la web" src="https://img.shields.io/badge/Abrir%20la%20web-e3350d?style=for-the-badge&logo=googlechrome&logoColor=white"></a>
  <a href="https://github.com/jhidalgo17/radar-tcg/actions/workflows/datos.yml"><img alt="Robot de precios" src="https://github.com/jhidalgo17/radar-tcg/actions/workflows/datos.yml/badge.svg" height="28"></a>
  <a href="https://github.com/jhidalgo17/radar-tcg/actions/workflows/pruebas.yml"><img alt="Pruebas" src="https://github.com/jhidalgo17/radar-tcg/actions/workflows/pruebas.yml/badge.svg" height="28"></a>
  <img alt="Gratis" src="https://img.shields.io/badge/coste-0%20%E2%82%AC-1f8a4c?style=for-the-badge">
</p>

<p align="center">
  <a href="https://jhidalgo17.github.io/radar-tcg/"><b>Abrir la web</b></a> ·
  <a href="#-instálala-en-el-móvil">Instalar en el móvil</a> ·
  <a href="#-avisos-en-discord-y-telegram">Recibir avisos</a> ·
  <a href="https://github.com/jhidalgo17/radar-tcg/issues/new">Proponer una tienda o avisar de un fallo</a>
</p>

**Radar TCG** compara los precios del **producto sellado de Pokémon TCG** (ETB, cajas de sobres, blísters, latas, colecciones…) en **más de 90 tiendas de España o que envían a España**. Junta el mismo producto de todas ellas, te enseña dónde está más barato con stock y te **avisa en cuanto algo sale, se repone o baja de precio**.

Es gratis, sin cuentas ni anuncios, funciona en el móvil y se actualiza sola cada 10 minutos.

<table>
<tr>
<td align="center"><h3>🏪 +90</h3>tiendas leídas</td>
<td align="center"><h3>📦 ~8.500</h3>productos</td>
<td align="center"><h3>🔗 ~1.400</h3>en varias tiendas</td>
<td align="center"><h3>📍 ~680</h3>tiendas en el mapa</td>
<td align="center"><h3>⏱️ 10 min</h3>entre revisiones</td>
</tr>
</table>

> [!NOTE]
> Proyecto de fans, sin ánimo de lucro y sin relación con The Pokémon Company, Nintendo ni las tiendas enlazadas. Los precios son los que publica cada tienda; confírmalos siempre antes de comprar.

---

## ✨ Qué hace

<table>
<tr>
<td width="50%" valign="top">

### 💶 Compara precios de un vistazo
Cada producto aparece **una sola vez** con todas las tiendas que lo venden. Ves el precio más barato con stock, en cuántas tiendas está y etiquetas como **Nuevo**, **Repuesto** o **−20 %** cuando está por debajo de su precio habitual.

Filtra con un toque por **idioma** 🇪🇸 🇬🇧 🇯🇵, **tipo** (ETB, caja de sobres, blíster, lata, mazo…), **tienda**, **solo con stock** o **solo chollos**, y ordena por precio, novedades o tiendas.

</td>
<td width="50%"><img src="assets/explorar.webp" alt="Explorar productos" width="100%"></td>
</tr>
<tr>
<td width="50%"><img src="assets/detalle.webp" alt="Detalle de un producto" width="100%"></td>
<td width="50%" valign="top">

### 🔍 Todas las tiendas de un producto
Abre un producto y verás **todas las ofertas ordenadas por precio**, con stock, enlace directo y un aviso si la tienda está **fuera de la UE** y puede haber aduana. Incluye el **historial del precio mínimo**, así sabes si es buen momento para comprar.

</td>
</tr>
<tr>
<td width="50%" valign="top">

### 🗂️ Busca por colección
Un selector visual con los **logos de cada set**, agrupados por serie, con sus nombres en español, inglés y japonés (datos de [TCGdex](https://tcgdex.dev)). Elige *Llamas Obsidianas*, *Caos Creciente* o el último set japonés y verás solo su producto.

</td>
<td width="50%"><img src="assets/colecciones.webp" alt="Selector de colecciones" width="100%"></td>
</tr>
<tr>
<td width="50%"><img src="assets/novedades.webp" alt="Novedades" width="100%"></td>
<td width="50%" valign="top">

### ⚡ Novedades al momento
Todo lo que el robot detecta en cada pasada: **productos nuevos**, **reposiciones** y **bajadas de precio**, con la hora y la tienda. Es la forma rápida de pillar una preventa o una reposición antes de que se agote.

</td>
</tr>
<tr>
<td width="50%" valign="top">

### 🔔 Tus alertas
Pulsa la campana de un producto y elige **«avísame si baja de X €»** o **«avísame si vuelve a haber stock»**. Las alertas se guardan en tu navegador y el robot también puede avisarte al móvil.

</td>
<td width="50%"><img src="assets/alertas.webp" alt="Alertas" width="100%"></td>
</tr>
<tr>
<td width="50%"><img src="assets/mapa.webp" alt="Mapa de tiendas" width="100%"></td>
<td width="50%" valign="top">

### 📍 Tiendas y torneos cerca de ti
Un mapa con las **tiendas de TCG** cerca de tu ubicación o del sitio que escribas, con filtros:

- 🃏 tiendas especializadas;
- 🏬 cadenas que venden TCG;
- 🏆 torneos de **TCG**, **VGC** y **Pokémon GO**;
- ⭐ tiendas que dan **Championship Points**.

Botón **«Cómo llegar»** con Google Maps.

</td>
</tr>
</table>

### 🚚 Precio con envío y 🃏 coste de tu mazo

- **Sumar envío**: ordena por el precio puesto en casa. El robot lee los gastos y el mínimo de envío gratis de la web de cada tienda española y los enlaza; si no lo dicen claro, pone «envío sin datos». Correcciones a mano en `scripts/envios_extra.json` (`{"id-tienda": {"gratis": 60, "coste": 4.95, "fuente": "…"}}`).
- **Mazo**: pega la lista de Limitless o Pokémon TCG Live y verás lo que cuesta (y lo que te falta) con la tendencia de Cardmarket, vía [TCGdex](https://tcgdex.dev).

---

## 📣 Avisos en Discord y Telegram

<table>
<tr>
<td width="55%" valign="top">

Cada 10 minutos el robot envía a tu canal las **novedades**, **reposiciones** y **bajadas de al menos un 5 %**. Solo avisa si el precio es el mejor o casi (hasta un 5 % por encima), manda un mensaje por producto y no lo repite en 3 días salvo que baje otro 5 %. Cada aviso lleva la foto, el idioma, el precio, la tienda, la colección y un enlace directo para comprar.

- 💬 **Discord**: webhook de un canal.
- ✈️ **Telegram**: bot propio.
- 📱 **ntfy**: notificaciones en el móvil sin cuenta.

Los avisos se pueden filtrar por idioma, bajada mínima y palabras que no quieras ver (por ejemplo, cartas graduadas PSA/CGC).

</td>
<td width="45%"><img src="assets/discord.webp" alt="Aviso de Radar TCG en Discord" width="100%"></td>
</tr>
</table>

---

## 📲 Instálala en el móvil

Funciona como una app, sin tienda de aplicaciones:

| Android (Chrome) | iPhone (Safari) |
|---|---|
| ⋮ → **Instalar aplicación** | Compartir ⬆️ → **Añadir a pantalla de inicio** |

---

## ⚙️ Cómo funciona

Todo es gratis y nada depende de un ordenador encendido:

```mermaid
flowchart LR
    A["⏰ cron-job.org<br/>cada 10 min"] --> B["🤖 GitHub Actions"]
    B --> C["🏪 +90 tiendas<br/>Shopify · WooCommerce · PrestaShop<br/>Magento · VTEX · JSON-LD"]
    C --> D["📦 docs/data/*.json"]
    D --> E["🌐 Web en GitHub Pages"]
    D --> F["📣 Discord · Telegram · ntfy"]
    G["🗺️ OpenStreetMap"] --> D
    H["🗂️ TCGdex"] --> D
```

| Robot | Cuándo | Qué hace |
|---|---|---|
| 💶 `precios.py` | cada 10 min | Lee todas las tiendas en paralelo, agrupa el mismo producto y detecta cambios |
| 📣 `alertas.py` | tras los precios | Envía el canal general y las alertas personales |
| 🔭 `descubrir.py` | domingos | Prueba unas 230 tiendas candidatas: plataforma, si venden Pokémon y si envían a España |
| 🗂️ `sets.py` | lunes | Sets y series de TCGdex en español, inglés y japonés |
| 🚚 `envios.py` | lunes | Gastos de envío y mínimo gratis de cada tienda española |
| 🗺️ `tiendas.py` | lunes | Tiendas del mapa: OpenStreetMap más torneos y CP verificados a mano |
| 🖼️ `readme_imagenes.py` | lunes | Rehace las capturas y el banner de esta página con datos reales |

**Juego limpio:** el robot respeta el `robots.txt` de cada tienda, siempre se identifica como Radar TCG y no usa proxies ni se hace pasar por un navegador. Las tiendas que bloquean a los robots (como algunas grandes cadenas) no se fuerzan, y su estado aparece en la web.

<details>
<summary><b>🔐 Configurar tus propios avisos</b></summary>

<br>

En **Settings → Secrets and variables → Actions**, crea los secretos de los canales que quieras usar:

| Secreto | Canal |
|---|---|
| `DISCORD_WEBHOOK` | Webhook de un canal de Discord |
| `TELEGRAM_TOKEN` + `TELEGRAM_CHAT_ID` | Bot de Telegram |
| `NTFY_TOPIC` | Tema de [ntfy](https://ntfy.sh) |

- **Filtros**: `scripts/config.json` → `avisos` (idiomas, bajada mínima, máximo de mensajes, palabras excluidas).
- **Probar**: Actions → Datos → Run workflow → «Enviar un aviso de prueba».
- **Cada 10 minutos exactos**: el cron de GitHub no es puntual, así que [cron-job.org](https://cron-job.org) lanza `datos.yml` por la API `workflow_dispatch`, con un token *fine-grained* que solo puede lanzar Actions de este repositorio.

</details>

<details>
<summary><b>🏪 Añadir una tienda</b></summary>

<br>

1. Añade su dominio a `scripts/candidatas.json`.
2. Lanza **Actions → Descubrir tiendas** (puedes escribir solo ese dominio en «Solo estos dominios»).
3. Si la tienda vende Pokémon y envía a España, entra sola en la siguiente pasada.

Si dos ofertas del mismo producto no se juntan bien, se puede forzar en `docs/data/agrupar.json`.

</details>

<details>
<summary><b>🧪 Pruebas</b></summary>

<br>

```
pip install -r requirements.txt pytest playwright && python -m playwright install chromium
python -m pytest -q tests
```

Incluye pruebas de los lectores de tiendas y de la web simulando distintos usuarios: coleccionista, jugador bilingüe, primera visita sin datos, mapa con y sin ubicación…

</details>

---

<p align="center"><sub>Datos de tiendas © colaboradores de <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> (ODbL) · Sets: <a href="https://tcgdex.dev">TCGdex</a> · Hecho con ❤️ en Barcelona</sub></p>
