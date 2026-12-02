# Backtest ronda 3: universo amplio de acciones volátiles (pre-registro)

Escrito el 2-dic-2026 ANTES de elegir la muestra, descargar datos o calcular nada de esta ronda. Las rondas 1 y 2
(`docs/backtest-orb*.md`) probaron 15 variantes sobre 60 valores grandes y ninguna tuvo ventaja. Queda sin probar lo que hacía el
estudio de referencia: elegir cada día, entre muchas acciones, las "en juego". Esta ronda lo prueba una sola vez. Si algo de
abajo cambia después de ver resultados, se anota en "Cambios posteriores".

## Pregunta
¿Hay ventaja, con costes realistas, en operar cada día las 20 acciones con mayor volumen relativo de un universo amplio, con la
regla del estudio de referencia o con la del bot?

## Reglas del estudio de referencia (leídas de su resumen público, no verificadas en el original)
Precio de apertura mayor de 5 $; volumen medio de 14 días de al menos 1.000.000 de acciones; rango medio diario (ATR de 14 días)
mayor de 0,50 $; volumen relativo de la primera vela de 5 minutos de al menos 100 %; las 20 con mayor volumen relativo cada día;
largo si la primera vela cierra por encima de su apertura y corto si cierra por debajo; entrada al romper el máximo (o el mínimo)
de esa vela; parada a una distancia del 10 % del ATR de 14 días; salida al cierre. Comisión 0,0035 $ por acción, sin deslizamiento.

## Datos
- Mismo formato que la ronda 1: velas de 5 minutos de todas las bolsas (SIP), precios sin ajustar, sesión regular, 2016 a nov-2026.
- Universo: se parte de las 5.911 acciones comunes, ordinarias y ADR de las listas de Nasdaq Trader del 2-dic-2026
  (`trader-scanner/scan.py universe`). Con las velas DIARIAS de 2019 (un año antes del primer año de prueba que se usa para
  juzgar, solo para elegir la muestra) se aplican estos filtros fijos: al menos 240 sesiones en 2019, cierre mediano de al menos
  10 $, volumen mediano de al menos 1.000.000 y rango mediano diario de al menos 0,50 $. Se excluyen las 60 de las rondas 1 y 2.
  De las que pasan, **250 al azar con semilla 20261202** (`backtest/universe.py`). La muestra no se toca después.
- Sesgo conocido: solo existen acciones que cotizan hoy (sesgo de supervivencia, favorece a los largos) y sin las que cotizaban en
  2016 y ya no. Todo resultado positivo es un techo.
- Filtros por día, como el estudio: apertura mayor de 5 $, volumen medio de 14 sesiones de al menos 1.000.000, ATR de 14 sesiones
  de al menos 0,50 $ (calculado con velas diarias reconstruidas de las de 5 minutos), volumen relativo de la primera vela de al
  menos 1 (misma definición y misma anulación por saltos de más del 35 % de la ronda 1), y las 20 con mayor volumen relativo.
  Se descartan los días sin las 78 velas.

## Variantes (4, todas declaradas hoy)
- H1, réplica del estudio: largos y cortos, dirección por la primera vela, entrada al romper su máximo (largo) o su mínimo
  (corto) con una orden en el precio de ruptura (relleno al peor entre ese precio y la apertura de la vela que lo rompe), parada
  al 10 % del ATR, salida al cierre de la vela de las 15:55. Entradas no más tarde de las 15:30. Si en la vela de entrada o en
  una posterior toca la parada y la salida a la vez, parada primero.
- H2: como H1 pero solo largos (lo que el bot puede hacer).
- H3: regla del bot con rango de 5 minutos: solo largos, entrada al cierre de la primera vela que cierra sobre el máximo desde las
  09:35, parada en la mitad del rango redondeada a la baja, sin objetivo, salida a las 15:55.
- H4: como H3 con objetivo 2R.
R de cada operación = ganancia por acción / distancia entre entrada y parada por acción. El tamaño no influye en R.

## Costes
Deslizamiento por acción y lado en cada relleno: 0, 1, 2 y 5 céntimos; el criterio usa 2 (como en las rondas 1 y 2), más 0,0035
$ de comisión por acción y lado. Se informa de los cuatro. El estudio no contaba deslizamiento: si solo con 0 aparece ventaja, se
dirá, pero no cumple el criterio.

## Criterio (una variante tiene ventaja si cumple las cuatro, sobre las 250)
1. R medio neto con 2 céntimos mayor que 0, 2016 a 2026.
2. Límite inferior del intervalo del 99 % (remuestreo de días enteros, 10.000, semilla 20261202) mayor que 0. Se usa el 99 % porque
   ya van 15 variantes probadas y esta ronda añade 4 (19 en total).
3. R medio neto positivo en al menos 7 de los 11 años.
4. Al menos 1.000 operaciones; si no, "no concluyente".
Se informa de las 4 variantes y de las 19 probadas. Si ninguna cumple: "sin ventaja demostrada" y se cierra la línea del rango de
apertura, sin ronda 4 de la misma idea.

## Controles
- Control barajado como en la ronda 1 (velas de cada día mezcladas) sobre H1: el R bruto debe salir cerca de 0.
- Un día sintético a mano reproduce entrada, parada y resultado de H1 (corto y largo) en los tests.

## Qué pasa si alguna cumple
No cambia el bot. Se informa a Ivan. H1 con cortos no es algo que el bot haga hoy (solo largos, cuenta Alpaca paper): llevarlo al
bot sería cambio de alcance y reinicia el conteo de `docs/criterio-test.md`, decisión suya.

## Cambios posteriores
(ninguno)
