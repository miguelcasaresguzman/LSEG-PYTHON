# Workflow: Fetch Historical Prices from LSEG

## Objetivo
Descargar precios de cierre diarios (OHLCV) de los últimos 5 años para todas las emisoras listadas en `EMISORAS.csv` usando el LSEG Data Library Python API con sesión Desktop (Eikon/Workspace).

## Prerequisitos

1. **Eikon o LSEG Workspace** debe estar abierto y autenticado en tu computadora.
2. **App Key** configurada en `.env`:
   ```
   APP_KEY=tu_app_key_aqui
   ```
   Dónde obtener el App Key: Eikon → App Studio → My Apps → selecciona tu app → copia el App Key.
3. **Dependencias instaladas**:
   ```bash
   pip install refinitiv-data python-dotenv pandas
   ```

## Inputs
- `EMISORAS.csv` — Columna con los tickers (formato RIC de Refinitiv, compatible con BMV `.MX`).

## Cómo ejecutar

```bash
cd "c:\Users\fer\Documents\LSEG PYTHON"
python tools/fetch_historical_prices.py
```

El script mostrará progreso ticker por ticker. Tiempo estimado: 5-15 minutos para 200 emisoras.

## Outputs
| Archivo | Descripción |
|---|---|
| `output/historical_prices.csv` | OHLCV consolidado, formato largo: `ticker, date, close, open, high, low, volume` |
| `output/fetch_log.csv` | Status por ticker: `ok`, `no_data`, o `error: <mensaje>` |

## Manejo de errores

### Ticker no encontrado / sin datos
- El log mostrará `no_data` o `error: ...`
- Acción: Buscar el RIC correcto en Eikon (busca el instrumento → clic derecho → "Copy RIC") y actualizar `EMISORAS.csv`.

### Error de sesión ("No session available")
- Verificar que Eikon/Workspace esté abierto y el usuario esté autenticado.
- Confirmar que el `APP_KEY` en `.env` corresponde a una app activa.

### Rate limiting
- Si aparecen errores de límite de velocidad, el script puede re-ejecutarse; los tickers ya descargados se combinarán en el CSV.
- Considerar agregar `time.sleep(0.5)` entre requests si el problema persiste.

## Notas
- Los tickers `.MX` de Yahoo Finance generalmente coinciden con los RICs de BMV en Refinitiv.
- Tickers sin sufijo (ej. `AMX`) pueden referirse a varias bolsas; si falla, probar `AMX.N` (NYSE) o `AMXL.MX` (BMV).
- El archivo de salida usa formato **long** (una fila por fecha por ticker), ideal para análisis en pandas o Excel.
