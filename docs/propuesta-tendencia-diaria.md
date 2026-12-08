# Propuesta: seguimiento de tendencia con velas diarias sobre pocos ETF (NO aprobada, nada construido)

Escrita el 8-dic-2026. Es una propuesta en `docs/`, no un proyecto: no se descarga ni se mira ningún dato, no se escribe código y
no se toca el test en marcha (`forward/`, `docs/criterio-test.md`). Sale de `docs/decision-2026-12-02.md` (punto 4 y 5): una
estrategia nueva solo se empieza con (a) evidencia publicada de ventaja que sobreviva a costes, (b) rotación tan baja que unos
céntimos por acción no decidan, y (c) pre-registro commiteado antes de tocar datos. Aquí se razonan las dos primeras y se deja
el esqueleto de la tercera. La aprobación y el pre-registro definitivo son de Ivan.

## Por qué esta y no otra
- La ORB no tiene ventaja con 2 c de coste (19 variantes en 10 años) y el deslizamiento real medido es de 27 c por acción en la
  entrada. Una estrategia que entra y sale cada día paga ese coste 250 veces al año.
- Seguir la tendencia con velas diarias opera pocas veces al año (en torno a una decisión al mes por valor), así que ese coste
  por acción pesa mucho menos. Es la única condición del punto 4 que se puede razonar sin mirar datos.
- Lo que se espera NO es ganar más que comprar y mantener, sino sufrir menos caídas. Si lo que Ivan quiere es rentabilidad
  extra, esta propuesta no lo promete y conviene decirlo antes de empezar.

## Evidencia publicada a revisar (leer antes de pre-registrar; aquí no se citan cifras)
- Faber, «A Quantitative Approach to Tactical Asset Allocation» (2007): cartera por encima/debajo de la media móvil de 10 meses.
- Moskowitz, Ooi y Pedersen, «Time Series Momentum» (Journal of Financial Economics, 2012).
- Hurst, Ooi y Pedersen, «A Century of Evidence on Trend-Following Investing» (2017).
Pendiente: leerlos de verdad y anotar qué parte del resultado se debe a la cartera de futuros y qué parte aplica a ETF
acciones/bonos/oro. Si la evidencia para ETF no aguanta, la propuesta se descarta sin construir nada.

## Esqueleto del pre-registro (todo se cierra ANTES de descargar datos)
1. **Pregunta.** ¿Una regla de tendencia mensual sobre pocos ETF líquidos reduce la caída máxima frente a comprar y mantener esos
   mismos ETF, sin perder más de X puntos de rentabilidad anual?
2. **Universo.** Entre 4 y 6 ETF muy líquidos de clases distintas (acciones EE. UU., acciones internacionales, bonos largos del
   Tesoro, oro, quizá materias primas). La lista se fija por escrito antes de bajar ningún dato y no se cambia después.
3. **Regla.** Una sola, sin parámetros que ajustar: mantener un ETF en el cierre mensual si su cierre está por encima de su media
   de 10 meses (o de 200 días), si no, efectivo. Mismo peso por ETF. Sin cortos ni apalancamiento. Ninguna variante se elige
   viendo resultados: si se prueban dos plazos, los dos van en el pre-registro y se informan los dos.
4. **Costes.** Comisión cero y horquilla de 1 c por acción y lado como suelo; se informa también con 5 c. Impuestos fuera.
5. **Datos.** Velas diarias ajustadas por dividendos y splits, la misma fuente (Alpaca) que usa `backtest/fetch.py`, el mayor
   historial común disponible; los años con menos de la mitad de los ETF no entran. Sesgo de supervivencia: ETF que existen hoy.
6. **Comparación.** Comprar y mantener los mismos ETF con el mismo peso, y la misma regla con las fechas de decisión barajadas
   (control como en la ronda 3 de la ORB).
7. **Criterio de éxito/fracaso (se fija con números antes de mirar nada).** Éxito solo si la caída máxima baja al menos un
   porcentaje acordado y la rentabilidad anual no se queda más de X puntos por debajo, en la mayoría de los subperiodos de
   10 años y no solo en el total. Si no, se cierra igual que la ORB: sin ronda 2.
8. **Reutilizar.** El descargador y el simulador de `backtest/` y el hábito de pre-registrar; el nuevo código sería un fichero
   aparte en `backtest/`, nunca en `forward/`.

## Lo que esta propuesta NO resuelve
- Un backtest no demuestra rentabilidad futura, y con pocas decisiones al año el número de observaciones independientes es
  pequeño: un resultado «bueno» seguirá siendo débil. Por eso el criterio es de riesgo y no de beneficio.
- Pasar de backtest a paper exigiría un bot distinto (decide una vez al mes, rebalancea con órdenes de mercado al cierre); el
  runner actual de 60 s no sirve y no se adaptaría sin una orden expresa.

## Decisiones que necesito de Ivan
1. ¿Interesa una regla de bajo riesgo (menos caídas) aunque no gane más que mantener? Si la respuesta es no, se archiva.
2. Si sí: aprobar el universo de ETF y el criterio numérico (X), y pedir el pre-registro definitivo antes de descargar nada.
