# Backtest ronda 2: filtro de riesgo y salida sin objetivo (pre-registro)

Escrito el 2-dic-2026 ANTES de calcular nada de esta ronda. La ronda 1 (`docs/backtest-orb.md` y
`docs/backtest-orb-resultados.md`) concluyó que ninguna de 9 variantes tiene ventaja. Esta ronda prueba las dos ideas que
salen de sus resultados. Si algo de abajo cambia después de ver resultados, se anota en "Cambios posteriores".

## Qué ideas se prueban y por qué
- **Filtro de riesgo.** El coste es fijo en céntimos por acción, así que pesa más en R cuando la parada está cerca del
  precio. En la ronda 1 el riesgo mediano de la regla A era 0,67 % del precio (dato ya visto); TSLA, NVDA y NFLX salieron
  mejor que JPM, XOM y ORCL. Hipótesis: la regla solo compensa cuando el rango de apertura es ancho.
- **Salida sin objetivo.** En la ronda 1 la variante sin objetivo ya salió mejor que con 2R. Se prueba sola y combinada.

## Datos y reglas
Los mismos datos, simulador y costes de la ronda 1 (2 céntimos por acción y lado, 0 comisión, regla, tamaño y salida del bot).
Riesgo porcentual = (entrada menos parada) / entrada x 100, con la parada en la mitad del rango, tal como la calcula el bot.

## Variantes (6, todas declaradas hoy, umbrales fijos y sin ajustar)
- F07: regla A (rango 15 min, desde las 09:45, objetivo 2R) solo si el riesgo es >= 0,7 %.
- F10: igual con riesgo >= 1,0 %.
- G: regla A con salida sin objetivo (solo parada y cierre de las 15:55), sin filtro.
- FG07: riesgo >= 0,7 % y sin objetivo.
- FG10: riesgo >= 1,0 % y sin objetivo.
- CFG10: rango de 5 min (desde las 09:35), volumen relativo >= 1 (misma definición de la ronda 1), riesgo >= 1,0 % y sin objetivo.

## Conjuntos
- **Prueba principal: U50**, los 50 valores del universo amplio que no son del bot. Casi no se han mirado (solo dentro de
  las variantes D de la ronda 1, sin desglose). Se juzga sobre 2016 a 2026 enteros porque los umbrales no se ajustan.
- **Consistencia: U10**, los 10 valores del bot, ya vistos en la ronda 1. No decide, solo debe ir en el mismo sentido.
- Aviso: los 2022 a 2026 de U10 ya no son un examen limpio para ideas sacadas de estos resultados. Por eso manda U50, y
  después de eso solo cuenta el test real del bot.

## Criterio (una variante tiene ventaja si cumple las cuatro)
1. En U50, R medio neto con 2 céntimos mayor que 0.
2. En U50, límite inferior del intervalo del 99 % (remuestreo de días enteros, 10.000, semilla 20261202) mayor que 0. Se usa
   el 99 % y no el 95 % porque ya van 15 variantes probadas entre las dos rondas.
3. En U50, R medio neto positivo en al menos 7 de los 11 años 2016 a 2026.
4. En U10, R medio neto mayor que 0.
Además, al menos 1.000 operaciones en U50; si no, la variante se declara "no concluyente".
Se informa de las 6 variantes y de cuántas se han probado en total (15). Si ninguna cumple: "sin ventaja demostrada" y se
cierra esta línea, sin una ronda 3 de la misma idea.

## Qué pasa si alguna cumple
No cambia el bot. Los siguientes pasos, cada uno decisión de Ivan, serían: probarla en un universo nuevo más amplio de
valores volátiles y, si aguanta, correrla en modo sombra en el bot (apuntar lo que habría hecho sin enviar órdenes) antes de
tocar la regla real, lo que reiniciaría el conteo de `docs/criterio-test.md`.

## Cambios posteriores
(ninguno)
