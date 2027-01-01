<p align="center">
  <img src=".github/assets/logo.png" width="120" alt="minibt desk logo">
</p>

<h1 align="center">minibt desk</h1>

<p align="center"><b>Mantén tus datos de mercado, investigación, estrategias y operaciones en tu propio ordenador.</b></p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-1f1f1f?style=flat-square" alt="License: Apache-2.0"></a>
  <img src="https://img.shields.io/badge/platform-Windows%20x64-1f1f1f?style=flat-square" alt="Platform: Windows x64">
  <img src="https://img.shields.io/badge/python-3.12%20%7C%203.13-1f1f1f?style=flat-square" alt="Python 3.12 | 3.13">
  <a href="https://github.com/MiniBtMaster/minibt/releases"><img src="https://img.shields.io/github/v/release/MiniBtMaster/minibt?style=flat-square&color=1f1f1f" alt="Latest release"></a>
  <a href="https://github.com/MiniBtMaster/minibt/stargazers"><img src="https://img.shields.io/github/stars/MiniBtMaster/minibt?style=flat-square&color=1f1f1f" alt="Stars"></a>
  <img src="https://img.shields.io/badge/free-open%20source-f36b21?style=flat-square" alt="Free and open source">
</p>

<p align="center">
  <a href="README.md">English</a> ·
  <a href="README.zh-CN.md">简体中文</a> ·
  <a href="README.zh-TW.md">繁體中文</a> ·
  <a href="README.ja.md">日本語</a> ·
  <a href="README.ko.md">한국어</a> ·
  <b>Español</b> ·
  <a href="README.ru.md">Русский</a>
</p>

**Un espacio de trabajo cuantitativo local que se ejecuta en tu propio ordenador y está abierto desde la interfaz hasta la cadena de herramientas.**

Datos de mercado, gráficos, backtesting, Strategy Lab y un AI Agent auditable en un solo escritorio. Tus datos, estrategias, diseños y registros se quedan en tu máquina; tus cuentas y claves siguen en tus manos. Gratis y de código abierto; incluso sin conexión puedes abrir todo el espacio de trabajo local.

<p align="center"><img src="docs/assets/desk-home.png" alt="minibt desk espacio de trabajo sin conexión"></p>

> Captura: `minibt desk --offline` (v1.4.2, Windows, datos de ejemplo `l2609_60` incluidos).
> Los CSV incluidos (`sample_btc_daily`, `sample_eth_daily`, `sample_spy_daily` y los ejemplos de futuros) son todos **datos sintéticos de demostración**, no datos reales de mercado.

## Diseño abierto

minibt desk no es una gran aplicación cerrada, sino una plataforma local-first con módulos claramente separados.

- **Local-first, sin ataduras a la nube.** Las cachés de mercado, los diseños, las estrategias, los registros y las cuentas de papel viven en tu máquina; `--offline` no necesita ninguna cuenta de datos para abrir gráficos locales y datos de ejemplo.
- **Los mismos contratos dentro y fuera.** Las fuentes de datos, los indicadores y las estrategias se conectan mediante contratos públicos y `PluginManifest`; las funciones integradas y las extensiones de terceros comparten el mismo flujo de descubrimiento, activación y validación.
- **Personas y AI usan las mismas acciones.** Todo lo que puedes hacer en la interfaz, el asistente PI, MCP y la CLI también pueden hacerlo mediante la misma tabla de comandos / herramientas; cada llamada a herramienta queda registrada en una tarjeta, y las acciones peligrosas y las órdenes en vivo requieren confirmación de permisos.
- **Un mismo código de estrategia de la investigación a la operación.** Indicadores, backtests, replay, trading en papel y, cuando está soportado, trading en vivo comparten estrategias en Python; los resultados de backtest exportan un manifiesto de reproducibilidad y un informe compartible.
- **Sin magia: todo es inspeccionable.** El origen de los datos, si están retrasados, cuántos huecos tienen, si las fuentes están sanas y qué cambió la AI se muestran en la interfaz con su origen y estado.

<p align="center"><img src="docs/assets/desk-slideshow.gif" alt="minibt desk presentación de funciones"></p>

## Módulos principales

**Mercados y cotizaciones: cotizaciones, screener, mapas de calor y listas de seguimiento.** Varios mercados conviven en una misma página de cotizaciones.
- Categorías de mercado: Todos, Futuros, Acciones, Cripto y Global; filtros por tipo / bolsa, búsqueda, tabla de cotizaciones virtualizada, sparkline y ticker inferior
- Listas de seguimiento y grupos, tablero de cotizaciones, alertas de subida / movimiento / rango, screener de acciones, mapa de calor y drill-down, calendario económico y noticias, detalles del instrumento
- Varias fuentes de datos: TQSDK (Tianqin), mostradores CTP / XTP, Futu OpenD, Binance / Bybit / OKX, cotizaciones globales retrasadas de Yahoo, FX en tiempo real de Swissquote, MT5, IB
- Máquina de estados de salud de las fuentes: panel de estado, backoff por fallos, detener carga / reconectar, aviso de pausa por desconexión y recuperación con puesta al día; calidad de datos (sintéticos / locales / tiempo real / retrasados / históricos), avisos de huecos y de última barra desactualizada
- Datos locales: CSV, Parquet, datos locales de TDX, grabación de mercado; los archivos importados se pueden usar con indicadores, estrategias y backtests

<p align="center"><img src="docs/assets/desk-quote1.png" alt="minibt desk lista de cotizaciones"></p>
<p align="center"><img src="docs/assets/desk-quote2.png" alt="minibt desk mapa de calor del mercado"></p>

**Gráficos: gráficos nativos en Python con estilo TradingView.**
- Diseños multigráfico: preajustes de uno, dos, tres, cuatro, seis y nueve gráficos; cada celda tiene su propio símbolo / intervalo / indicadores; los diseños se pueden guardar, importar y exportar
- 20 tipos de gráfico: barras, velas, velas huecas, velas negro-dorado, velas de volumen, línea, línea escalonada, área, área HLC, línea base, columnas, máximo-mínimo, Heikin Ashi, Renko, Kagi, P&F, Line Break, Range y Footprint
- Los indicadores son Python: bibliotecas integradas como Pandas-TA, TA-Lib, TradingView, Tulip, FinTA, BtInd, TqTa, TqFunc, Factors, Pair, Alpha101 / Alpha191; `BtIndicator` personalizados, persistencia de parámetros, paneles principal / secundario y paneles secundarios compartidos
- Dibujos y alertas: línea de tendencia, línea horizontal, canal, Fibonacci, patrón, flecha y texto, más caja de herramientas; alertas sobre precio / línea de indicador / señal de indicador / condiciones de dibujo, con combinaciones de varias condiciones, enfriamiento para evitar duplicados y notificaciones por sonido / escritorio / Ops
- Detalles del gráfico: cotizaciones de nivel 2, DOM, perfil de volumen, comparar símbolos, cambio de zona horaria, compresión de huecos de sesión, replay barra a barra, división automática de estrategias multitemporales; la barra lateral derecha integra listas de seguimiento, alertas, árbol de objetos, calidad de datos y sesiones PI

<p align="center"><img src="docs/assets/desk-chart.png" alt="minibt desk página de gráficos"></p>

**Investigación cuantitativa y backtesting: de la idea a resultados reproducibles.**
- API de estrategia concisa: una estrategia completa en unas 20 líneas; `Bt().run()` usa la ventana nativa de pylightcharts por defecto y también admite Bokeh y modo navegador
- Doble motor de backtest: backtest de estrategia barra a barra + backtest rápido a nivel de señal con Cython; curva de capital, drawdown, detalle de operaciones, stop-loss / take-profit y comparación de varias estrategias
- Optimización de parámetros: búsqueda en rejilla, optimización bayesiana con Optuna, un objetivo / varios objetivos / ponderada; consulta el progreso y la tabla de pruebas en Strategy Lab
- Workbench de investigación: `minibt.lab` ofrece evaluación de factores, walk-forward, Sharpe / PSR / DSR / PBO, bootstrap, libro de experimentos y puertas de aceptación
- Editor de estrategias: LSP (autocompletado / hover / ir a definición / diagnóstico), depuración con puntos de interrupción, recarga en caliente, recuperación de borradores, instantáneas de historial, plantillas y fragmentos, vista dividida y superposición de solo lectura
- Salida de resultados: manifiesto reproducible (`minibt repro show / verify`), informe compartible HTML autocontenido, exportación CSV / JSON

<p align="center"><img src="docs/assets/desk-lap.png" alt="minibt desk Strategy Lab"></p>

**AI Agent: el asistente PI, MCP y la CLI comparten herramientas auditables.**
- Asistente PI integrado: espacio de trabajo PI independiente, página de sesión PI en la barra lateral derecha del gráfico, botón flotante; las tarjetas de herramientas muestran qué comandos de desk llamó el Agent, con varias sesiones, ramificar / regenerar, compactación de contexto y visualización de coste / uso
- Conexión externa: servidor MCP stdio (`python -m minibt.desk.mcp`), entrada de scripts HTTP / CLI (`python -m minibt.desk.cli`) y extensión de VS Code `minibt-charts`
- Permisos y auditoría: tarjetas de confirmación para herramientas peligrosas, segunda confirmación para órdenes en vivo, campos de auditoría de riesgo y registro de auditoría `~/.minibt/ai/audit.jsonl`; la configuración del modelo y las claves API se quedan en tu máquina
- Configuración del modelo: conecta el proveedor de modelos que prefieras en PI; el Agent lee el contexto actual del gráfico / backtest mediante herramientas explícitas, no mediante acciones ocultas

<p align="center"><img src="docs/assets/desk-pi.png" alt="minibt desk asistente PI"></p>

**Trading, cuentas y fuentes de datos: papel por defecto, confirmación explícita para operar en vivo.**
- Cuentas y trading: tarjetas de resumen de cuenta, posiciones / órdenes / ejecuciones / órdenes abiertas, abrir / cerrar / cancelar / invertir / cancelar todo, cuentas de papel y cambio entre varias cuentas (aisladas por página / celda de gráfico)
- Canales conectados: futuros TQSDK (simulación Kuaiqi / en vivo), mostradores de futuros CTP / XTP, acciones y trading en papel de Futu OpenD, cuentas de papel locales; las criptomonedas son actualmente cotizaciones de solo lectura
- Replay y simulación: replay barra a barra, emparejamiento y libro simulados locales, ejecución multiproceso de estrategias en vivo y detención
- Límites de seguridad: local-first, enlazado a `127.0.0.1` por defecto; los API tokens, los ámbitos de herramientas MCP y la confirmación de órdenes en vivo son configurables; las credenciales de cuenta y los datos de mercado de terceros no se incluyen en el instalador

<p align="center"><img src="docs/assets/desk-chart-pi.png" alt="minibt desk gráfico con asistente PI"></p>

**Desarrolladores y extensiones: convierte datos, indicadores y estrategias en plugins reutilizables.**
- Sistema de plugins: `PluginManifest`, `PluginRegistry` y la página de gestión de plugins del escritorio; admite adaptadores, estrategias, indicadores y más; los plugins integrados y los de terceros comparten un mismo flujo de exportación / validación / certificación de índices
- Plantillas de contribución: `contrib/templates/` ofrece plantillas de adaptadores de datos, estrategias e indicadores con fixtures sintéticos; ejecuta `python scripts/check_plugin_templates.py` antes de enviar
- Puntos de extensión: indicadores / estrategias en Python, herramientas MCP, tabla de comandos, SDK de módulos y extensión de VS Code; los contratos públicos incluyen `BacktestResult`, `DataCatalog`, `ChartModel`, `PluginManifest` y más
- Herramientas locales para desarrolladores: `minibt doctor` comprobación del entorno, `minibt bench` benchmark de rendimiento, `minibt plugins` índice de plugins y `python -m minibt desk.headless` servicio headless

## Comunidad y extensiones

Los adaptadores de datos, estrategias e indicadores de la comunidad usan los mismos contratos públicos que los oficiales y se pueden activar y validar desde el sistema de plugins.

- Plantillas de contribución y checklist de revisión: [`contrib/README.md`](contrib/README.md) · [`contrib/REVIEW_CHECKLIST.md`](contrib/REVIEW_CHECKLIST.md)
- Guía de plantillas de plugins: [`docs/en/plugin-templates.md`](docs/en/plugin-templates.md)
- Código de conducta: [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md) · Seguridad: [`SECURITY.md`](SECURITY.md)
- Guía de contribución: [`CONTRIBUTING.md`](CONTRIBUTING.md)

## Guías de uso

¿Nuevo en minibt desk? Empieza por el espacio de trabajo sin conexión y luego elige una guía de 5 minutos según tu caso:

- Índice de documentación: [`docs/en/README.md`](docs/en/README.md) · Documentación completa en chino: [minibt.cn](https://www.minibt.cn)
- Guías en chino: [guía del framework de backtesting de minibt](docs/zh/backtest-framework.md) · [novedades de versiones](docs/zh/release-highlights.md) · [extensión de VS Code minibt-charts](docs/zh/minibt-charts.md)
- Inicio rápido de 5 minutos: [Backtesting](docs/en/quickstart-backtest.md) · [CSV / Parquet](docs/en/quickstart-csv.md) · [MCP / Agent](docs/en/quickstart-mcp.md) · [Docker / headless](docs/en/quickstart-docker.md)
- Tutoriales: [Gráficos y backtests con CSV local](docs/en/tutorial-csv-desk.md) · [Cotizaciones cripto de solo lectura](docs/en/tutorial-crypto.md) · [Acciones de EE. UU. / Hong Kong](docs/en/tutorial-us-stocks.md)
- Demos y prototipos: [guion de demo de 60 segundos](docs/en/demo-60s.md) · [Browser Playground](docs/en/playground/index.html) · [informe compartible de ejemplo](docs/en/report-example.html)
- Lanzamiento y validación: [notas de Global Preview](docs/en/global-preview.md) · [benchmark](docs/en/benchmark.md) · [checklist de lanzamiento](docs/RELEASE_CHECKLIST.md) · [resumen legible por máquina](docs/en/llms.txt)

## Inicio rápido

Descarga el instalador de Windows desde [Releases](https://github.com/MiniBtMaster/minibt/releases) o ejecuta desde el código fuente / PyPI:

```bash
pip install minibt
minibt desk --offline          # ventana de escritorio (Qt)
# o: minibt desk --offline --browser   # shell de navegador
```

Para futuros nacionales (TQSDK / simulación Kuaiqi), pasa tus credenciales o inicia sesión desde el diálogo de login:

```bash
minibt desk --user TU_CUENTA --password TU_CONTRASENA
minibt desk --user TU_CUENTA --password TU_CONTRASENA --no-stocks
minibt desk --futu-host 127.0.0.1 --futu-port 11111   # acciones: FutuOpenD local
```

**Soporte actual de plataformas:**

| Ruta | Estado |
|---|---|
| Instalador de escritorio Windows x64 | Disponible (**sin firmar**; SmartScreen puede avisar) |
| `pip install minibt` + `minibt desk` | Disponible en Windows; la ventana Qt en macOS / Linux depende del entorno Qt / WebEngine |
| Shell de navegador / servicio headless | `minibt desk --browser`, `python -m minibt.desk.headless` |
| Docker / autoalojamiento | `Dockerfile` / `docker-compose.yml` locales disponibles (la publicación de imágenes aún no se ha hecho) |
| Browser Playground | Prototipo estático local (`docs/en/playground/index.html`); versión alojada aún no publicada |
| Interfaz en inglés | Beta: `Settings → language` (idioma de la interfaz en ajustes); el idioma fuente sigue siendo chino primero |

> Consulta [`docs/en/global-preview.md`](docs/en/global-preview.md) para la matriz detallada de plataformas y los límites conocidos.
> Desarrollo y comprobaciones locales: `python minibt/scripts/check_all.py`, `pytest -q`; consulta [`RELEASING.md`](RELEASING.md) y [`docs/RELEASE_CHECKLIST.md`](docs/RELEASE_CHECKLIST.md) para el proceso completo de empaquetado y lanzamiento.

## De dónde vienen los datos

minibt desk **no incluye datos de mercado de terceros**. Los datos provienen de las fuentes, pasarelas y archivos locales que configures en tu máquina; los datos descargados se guardan localmente y las lecturas posteriores priorizan la caché local.

- **Futuros nacionales:** TQSDK (Tianqin; simulación Kuaiqi / en vivo), mostradores de futuros CTP / XTP; requiere una cuenta TQSDK o un bróker / mostrador de simulación y su runtime correspondiente.
- **Acciones:** Futu OpenAPI (FutuOpenD local, por defecto `127.0.0.1:11111`), compatible con mercados como Hong Kong / EE. UU. cubiertos por Futu.
- **Cripto:** API públicas de datos de Binance, Bybit y OKX (actualmente cotizaciones de solo lectura).
- **Datos globales y en tiempo real:** cotizaciones retrasadas de Yahoo (índices globales / FX / materias primas / rendimientos del Tesoro de EE. UU. / cripto), FX y metales preciosos en tiempo real de Swissquote, MetaTrader 5, Interactive Brokers (según las pasarelas / terminales configuradas localmente).
- **Locales y sin conexión:** CSV, Parquet, datos locales de TDX (`.day` / `.lc5` / `.lc1`) y grabación de mercado; todos los CSV de ejemplo son datos sintéticos.

Cada proveedor tiene sus propios términos de uso. Antes de conectar, almacenar, exportar o redistribuir datos, asegúrate de tener los derechos correspondientes. Consulta [`DATA_SOURCES.md`](DATA_SOURCES.md) para la matriz de cumplimiento de fuentes de datos y notas.

## Límites conocidos

- Se publican wheels para Python **3.12 / 3.13**; el código ya está preparado para 3.14, pero las dependencias upstream aún no tienen wheels cp314.
- El instalador de escritorio es actualmente solo para **Windows x64** y **sin firmar**; la validación sin conexión no se conecta a brókers / bolsas reales, y el trading en vivo requiere que confirmes y pruebes en tu propio entorno.
- Los datos de ejemplo incluidos son sintéticos, no datos reales de mercado; el Browser Playground y el informe de ejemplo son prototipos estáticos locales. Las páginas de gráficos y Strategy Lab del escritorio pueden exportar **informes compartibles HTML estáticos autocontenidos**, pero la publicación alojada de informes aún no está implementada (hosted report publishing is not implemented).
- La interfaz en inglés es Beta (`Settings → language`) y las cadenas fuente siguen siendo principalmente en chino; los guiones y borradores de subtítulos del vídeo de demostración / tutoriales de 5 minutos están en documentos locales como [`docs/en/demo-60s.md`](docs/en/demo-60s.md), y la grabación final, la locución y la subida son pasos manuales.
- El backtesting es simulación histórica y **no garantiza rendimientos futuros**; este proyecto no es asesoramiento de inversión. El trading usa cuentas de papel por defecto y las órdenes en vivo requieren confirmación explícita.
- Las estrategias, scripts y plugins de terceros se ejecutan con tus permisos de usuario; revisa su código antes de ejecutarlos.

## Hoja de ruta

Extensiones de trading y ejecución en vivo · ecosistema de plugins y plantillas de la comunidad · informes compartibles alojados / Playground en línea · instaladores firmados y validación en más plataformas.

## Apoya el proyecto

Si minibt desk te resulta útil:

- Dale una Star para que más gente encuentre este espacio de trabajo cuantitativo local;
- Informa de problemas o pide funciones en [GitHub Issues](https://github.com/MiniBtMaster/minibt/issues) (se aceptan chino e inglés);
- Envía contribuciones de fuentes de datos, indicadores, estrategias o documentación mediante [`CONTRIBUTING.md`](CONTRIBUTING.md) / [`contrib/README.md`](contrib/README.md);
- Participa en la revisión comunitaria de [`docs/RELEASE_CHECKLIST.md`](docs/RELEASE_CHECKLIST.md) y [`contrib/REVIEW_CHECKLIST.md`](contrib/REVIEW_CHECKLIST.md).

## Licencia y agradecimientos

minibt / minibt desk se distribuye bajo la licencia [Apache-2.0](LICENSE). Se basa en muchos proyectos de código abierto, como TradingView Lightweight Charts™ (Apache-2.0), pylightcharts y lightweight-charts-python (MIT); consulta [NOTICE](NOTICE) para los créditos completos y el aviso de la licencia MIT anterior.

minibt desk no es asesoramiento de inversión.
