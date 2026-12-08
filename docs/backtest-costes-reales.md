# Backtest con el coste de entrada medido (sensibilidad posterior, 8-dic-2026)

Es un análisis de sensibilidad hecho DESPUÉS de las rondas 1 a 3. No cuenta para ningún criterio, no edita los pre-registros
(`docs/backtest-orb*.md`) y no reabre la línea de la ruptura del rango de apertura (`docs/decision-2026-12-02.md`). Su único fin:
dejar un modelo de costes medido para los backtests de cualquier idea futura. Lo de abajo (modelo, bandas, predicciones) se
escribe y se commitea ANTES de calcular nada con él.

## Por qué
Las rondas 1 a 3 suponían 2 céntimos por acción y lado. La autopsia de las sesiones 2, 3 y 4 de diciembre midió un deslizamiento
medio de entrada de 27 céntimos por acción, unos 0,07 % del precio (`docs/datos-yahoo-vs-alpaca.md`). Los dos números no se
pueden comparar en céntimos: los 27 c vienen de valores caros y los 2 c se aplicarían igual a una acción de 10 $. Por eso el coste
nuevo se expresa como porcentaje del precio.

## Modelo (fijo)
Por acción y operación: coste de entrada = pe x precio de entrada; coste de salida = px x precio de salida; más 0,0035 $ de
comisión por acción y lado (igual que la ronda 3). R neto = (salida - entrada - costes) / riesgo por acción. Las operaciones
cortas de la ronda 3 usan la misma copia larga que ya usa `round3.py` (`as_long`).

## Bandas (fijas, las tres se informan)
| Escenario | Entrada pe | Salida px |
|---|---|---|
| Bajo (mitad de lo medido) | 0,035 % | 0,010 % |
| Central (lo medido) | 0,07 % | 0,02 % |
| Alto (doble) | 0,14 % | 0,04 % |

La entrada sale de la autopsia (12 entradas, media 0,07 % del precio). La salida es el 31 % de la entrada, la proporción de los
dos costes medidos (8,28 $ frente a 27,01 $ en las 12 operaciones). La banda existe porque son solo 12 entradas (de -0,75 a
+0,97 $ por acción) y porque más de la mitad del coste de entrada (14,46 de 27,01 $) fue precio que se movió mientras el bot
esperaba la vela y la siguiente pasada; el cambio de cadencia del 8 de diciembre puede haberlo reducido.

## Conjuntos
- Principal: variante A de la ronda 1 (rango de 15 min, objetivo 2R, los 10 valores del bot, 2016 a 2026, 16.043 operaciones),
  que es la regla en vivo.
- Secundario: H3 y H4 de la ronda 3 (250 acciones volátiles, rango de 5 min). Es otro universo que el del bot.

## Qué se informa
R medio neto por escenario, con intervalo del 95 % por remuestreo de días enteros (10.000, la semilla de `backtest/run.py`), y
años positivos. Antes, como comprobación, las funciones del repo sobre las operaciones archivadas reproducen los números
publicados (hecho: A +0,025 / -0,005 / -0,035 / -0,125; H3 -0,006 / -0,064 / -0,122).

## Predicciones, escritas antes de calcular
Con riesgo mediano de 0,67 % del precio en A y 0,83 % en H3, un coste de ida y vuelta de 0,09 % del precio son unos 0,13 R en A y
unos 0,11 R en H3. Espero: A central entre -0,08 y -0,16 R; H3 central en torno a -0,12 y -0,14 R (cerca de su columna de 2
céntimos). Si A sale fuera de su rango, mi estimación del coste era mala y se anota.

## Lectura fijada de antemano
El modelo cambia solo el tamaño del resultado, no su dirección: la regla ya ganaba cerca de 0 R sin costes. Si el R central de A
es negativo con el límite superior del intervalo por debajo de 0, se anota «la regla pierde con el coste medido» y no se hace nada
más con ella. Ningún resultado de este documento justifica tocar `forward/` ni cambiar el test en marcha.

## Limitaciones conocidas
12 entradas de 3 sesiones; los 10 valores de esas sesiones son caros; el modelo en porcentaje supone que el coste crece con el
precio, aunque parte de la horquilla es fija en céntimos; la salida se midió con las mismas 12 operaciones.

## Resultados (calculados después de fijar todo lo anterior; `python3 backtest/costs_real.py DIR`)
R medio neto por operación, 2016 a 2026, intervalo del 95 % por días. «Sin coste» no incluye ni la comisión; por eso H3 sale
+0,014 aquí y -0,006 en la columna de 0 c de la ronda 3, que sí la incluía.

| Conjunto | Operaciones | Sin coste | Bajo | Central | Alto | Años positivos (central) |
|---|---|---|---|---|---|---|
| A, regla en vivo, 10 valores | 16.043 | +0,025 | -0,064 | **-0,142** (-0,168 a -0,117) | -0,299 | 0 de 11 |
| H3, 250 valores | 32.920 | +0,014 | -0,074 | -0,141 (-0,166 a -0,117) | -0,277 | 0 de 11 |
| H4, 250 valores | 32.920 | +0,013 | -0,075 | -0,143 (-0,162 a -0,124) | -0,278 | 0 de 11 |

- Hasta en la banda baja (la mitad de lo medido) A sale negativa, con el límite superior del intervalo en -0,038. Se cumple la
  lectura fijada de antemano: «la regla pierde con el coste medido».
- Predicciones: A central -0,142, dentro de lo previsto (-0,08 a -0,16). H3 central -0,141, apenas fuera del rango previsto
  (-0,12 a -0,14, por 0,001).
- A con 2 céntimos (el supuesto de las rondas) daba -0,035; con el coste medido da -0,142, cuatro veces peor. Para H3 casi no
  cambia (-0,122 a -0,141): la frase «27 céntimos frente a 2» solo es cierta para valores caros como los del bot, no para el
  universo de la ronda 3, donde 27 céntimos serían otro orden de magnitud.
- Orden de magnitud en dólares: con un riesgo de unos 35 $ por operación (estimado de las autopsias), -0,14 R son unos -5 $ por
  operación.
