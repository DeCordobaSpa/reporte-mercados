# Reporte de mercados: 5 días hábiles NY

App web instalable (PC y Android) que muestra, para los últimos 5 días hábiles de la bolsa de Nueva York,
apertura, máximo, mínimo y cierre de:

- Dólar en pesos chilenos (USD/CLP)
- Cobre COMEX (USD por libra)
- Oro COMEX (USD por onza)
- Petróleo Brent (USD por barril)

Además lista las próximas fechas importantes: decisiones de tasa de la Fed y del Banco Central de Chile,
IPC de EE.UU. y Chile, empleo de EE.UU., PMI de China, OPEP+, feriados de NY y resultados de empresas grandes.

Y los titulares recientes (Google Noticias) sobre cobre, oro, petróleo, dólar y geopolítica.

## Cómo funciona

- `scripts/fetch_data.py` baja los datos y escribe `data/data.json`.
- `.github/workflows/actualizar.yml` lo ejecuta de lunes a viernes después del cierre de NY y en la mañana.
- GitHub Pages publica la app (`index.html`), que se instala en el teléfono o PC desde el navegador.
- `data/eventos.json` guarda el calendario oficial verificado; se actualiza a mano cuando salen fechas nuevas.

## Claves opcionales (Settings → Secrets and variables → Actions)

- `TWELVEDATA_API_KEY`: dólar/CLP más confiable (cuenta gratis en twelvedata.com).
- `FINNHUB_API_KEY`: calendario de resultados de empresas (cuenta gratis en finnhub.io).

Sin claves la app funciona igual, usando Yahoo Finance para el dólar y sin resultados de empresas.
