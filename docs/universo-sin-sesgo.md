# Universo sin sesgo de supervivencia (sensibilidad posterior, 8-dic-2026)

No cuenta para ningún criterio ni toca el test en marcha. Responde a lo que quedaba abierto en `docs/backtest-orb-ronda3.md`
(«solo acciones que cotizan hoy»): ¿se puede construir el universo de cada año con las empresas que ya no existen?

## Qué se comprobó
- La lista de activos inactivos de Alpaca NO sirve: no incluye SIVB, FRC, BBBY ni SBNY, que sí tienen datos, y 16.239 de sus
  19.132 entradas son OTC.
- Fuente de pertenencia: el historial de cambios del S&P 500 de Wikipedia (texto público, no verificado contra S&P). Se
  reconstruye hacia atrás desde la lista de hoy deshaciendo cada alta y baja (`backtest/pit_sp500.py`). 416 cambios; 17 a 30 por
  año desde 2016.
- Validación interna: la reconstrucción da entre 503 y 509 miembros en cada 1 de enero de 2016 a 2026 (el índice tiene unos 505).
  El desvío de hasta 4 en los primeros años indica que la tabla no es perfecta.
- Datos: de los 220 valores que estuvieron en el índice algún 1 de enero de 2016 a 2026 y hoy ya no, **los 220 tienen velas diarias
  en Alpaca** y 218 llegan hasta la fecha de salida (`backtest/pit_coverage.py`). Incluyen el tramo final: SIVB cierra en 106,04 el
  9-mar-2023 tras cerrar en 267,83 el día anterior (39 millones de acciones); FRC llega hasta 3,51 el 28-abr-2023.

## Cuánto sesgo hay
Miembros del S&P 500 a 1 de enero que ya no están en el índice hoy: 32 % de los de 2016, 25 % de 2018, 18 % de 2020, 13 % de 2022
y 7 % de 2024. Un backtest sobre la lista de hoy se pierde esa parte del universo, sobre todo en los años más lejanos.

## Límites
- Solo grandes empresas del S&P 500. No cubre acciones pequeñas ni valores que nunca estuvieron en el índice.
- La tabla de Wikipedia puede tener altas o bajas sin anotar. Los cambios de ticker sin cambio de índice no aparecen.
- Se comprobaron velas DIARIAS. Las de 5 minutos de los valores retirados no se han descargado.
- Dos valores (NBL y JNPR) tienen datos que terminan 8 a 10 días antes de su baja del índice.

## Ampliación a S&P 400 y S&P 600 (misma tarde)
El mismo método (`backtest/pit_sp400_600.py`) sobre las páginas de Wikipedia del S&P 400 y del S&P 600 da una reconstrucción menos
precisa: entre 402 y 424 miembros en el 400 (real unos 400) y entre 602 y 617 en el 600 (real unos 600). El desvío, hasta
+24 en 2016, indica que esas tablas tienen bajas sin anotar, mucho más que la del S&P 500.
Datos: de 702 tickers retirados de esos dos índices que no estaban ya comprobados, 699 tienen velas diarias en Alpaca; 2 no
(BRKS, PLT) y 1 lo rechaza la API (UAA/UA, dos clases en un solo símbolo).
Con las tres tablas el universo sin sesgo cubre grandes, medianas y pequeñas empresas de EE. UU. de los últimos diez años,
con una fiabilidad de pertenencia que baja del 500 al 400 y al 600. Queda fuera lo que nunca estuvo en un índice de S&P.
