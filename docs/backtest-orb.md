# Backtest de 10 años de la ruptura del rango de apertura (pre-registro)

Escrito y commiteado el 2-dic-2026 ANTES de descargar o mirar ningún dato histórico. Si una decisión de abajo cambia
después de ver resultados, se anota al final en "Cambios posteriores" con fecha y motivo; el texto de arriba no se edita.

No toca el test en marcha: vive en `backtest/` (fuera de `forward/`), no cambia la regla del bot ni el criterio de
`docs/criterio-test.md`. Su único fin es decidir qué dato o filtro merece probarse después, y si compensa pagar datos.

## Pregunta
¿La regla actual (ruptura del rango de apertura) tiene ventaja con costes realistas, y qué dato añadido la mejora?

## Datos
- Velas de 5 minutos de Alpaca, feed de todas las bolsas (SIP), precios sin ajustar (como los ve el bot), sesión regular.
- Del 4-ene-2016 al 30-nov-2026. Los días sin las 78 velas (festivos, cierres a las 13:00, huecos) se descartan.
- Universo pequeño U10: los 10 valores del bot (TSLA NVDA META GOOGL ORCL JPM XOM COST AMD NFLX).
- Universo amplio U60: U10 más 50 grandes líquidas fijadas hoy: AAPL MSFT AMZN AVGO CRM ADBE INTC QCOM TXN MU AMAT LRCX
  PYPL V MA BAC WFC C GS MS BA CAT DE GE HD LOW NKE MCD SBUX DIS KO PEP WMT TGT PG JNJ PFE MRK UNH LLY ABBV CVX COP
  SLB OXY CMCSA T VZ GM F.
- Sesgo conocido: son empresas grandes de HOY (sesgo de supervivencia). Todo resultado sobre U60 es un techo, no una promesa.
  El estudio de referencia usaba miles de acciones; con 60 la selección de "acciones en juego" es mucho más débil.

## Reglas comunes (idénticas al bot)
- Solo largos. Entrada en el cierre de la primera vela de 5 min que cierra por encima del máximo del rango, no más tarde
  de las 15:30 (la regla real, `trader-entry`).
- Parada = mitad del rango, redondeada a la baja al céntimo. Objetivo = entrada + 2 veces el riesgo (salvo variante E).
  Se descarta la operación si el riesgo es menor del 0,05 % del precio (como `trader-exit`).
- Tamaño: acciones enteras, el menor entre 50 $ de pérdida máxima / riesgo y 3.750 $ / precio de entrada
  (como `trader-budget` con la config actual).
- Salida: si en una vela el mínimo toca la parada, parada primero; si no, objetivo; si no, cierre de la vela de las 15:55
  (12:55 en cierres tempranos), igual que `settle` del runner.
- Costes: 0 de comisión. Deslizamiento por acción y por lado, en cada relleno: 2 céntimos en el criterio, y se informa
  también con 0, 1 y 5 céntimos.
- Sin límite diario de pérdida ni de operaciones: cada operación se mide por separado (se avisa en el informe).

## Variantes (9 en total, todas declaradas hoy)
- A: regla actual. Rango 15 min, sin filtro, U10, entradas desde las 09:45.
- B: como A pero rango de 5 min y entradas desde las 09:35, U10.
- C1: B con volumen relativo >= 1. C2: B con volumen relativo >= 2. (U10.)
- Volumen relativo = volumen de la primera vela de 5 min del día dividido por la media de esa misma vela en los 14
  días anteriores del mismo valor. Sin valor (menos de 14 días o 14 días tras un salto de precio > 35 % entre cierre y
  apertura, que huele a split) = la operación no se hace.
- D5, D10, D20: C1 sobre U60, y cada día solo se operan los N valores (5, 10, 20) con mayor volumen relativo (>= 1).
- E: sobre la mejor variante entre A, B, C1, C2, D5, D10, D20 elegida en el tramo de selección, objetivo 1R y sin objetivo
  (solo parada y cierre), para ver si el 2R es lo que rompe o salva la ventaja. Cuenta como 2 variantes más sobre las 7.
- Hueco de apertura, calendario de resultados y estado del mercado (SPY, VIX) NO se prueban salvo que una variante pase el
  criterio; si pasa, se añaden como nueva ronda declarada antes de mirarla.

## Tramos
- Selección: 2016 a 2021. Se elige UNA variante (la de mayor R medio neto con 2 céntimos y al menos 300 operaciones).
- Validación: 2022 a 2026. Se juzga la variante elegida y también A, sin tocar nada después de verla.

## Métricas
Operaciones, % de aciertos (objetivo alcanzado) frente al 33 % de equilibrio con 2R, R medio neto, esperanza en dólares por
operación, factor de beneficio, mayor caída acumulada en dólares, resultado por año y por valor.
Intervalo del 95 % del R medio neto por remuestreo de DÍAS enteros (10.000 remuestreos, semilla 20261202), porque las
rupturas de un mismo día se parecen entre valores.

## Criterio de "hay ventaja" (una variante la tiene si cumple las tres)
1. R medio neto con 2 céntimos de deslizamiento mayor que 0 en el tramo de validación.
2. El límite inferior del intervalo del 95 % de ese R medio, también mayor que 0.
3. R medio neto positivo en al menos 5 de los 7 años 2020 a 2026.
Se informa de las 9 variantes probadas, no solo de la ganadora. Si ninguna cumple, la conclusión es "sin ventaja demostrada".
Cumplir el criterio NO cambia el bot: cualquier cambio de regla es una versión nueva de `docs/criterio-test.md` y reinicia
el conteo de sesiones, decisión de Ivan.

## Controles de cordura
- Regla A sobre las sesiones reales del test (desde 2-dic-2026): mismas entradas, paradas y objetivos que el diario del bot.
- Mismos datos con las velas de cada día barajadas (retornos mezclados dentro del día): el R medio bruto debe salir cerca de 0
  y el neto cerca de menos el coste. Si sale una ventaja, el simulador tiene un fallo.
- Un día del fixture del repo reproduce la entrada, la parada, el objetivo y las acciones que valida `forward/test_runner.py`.

## Cambios posteriores
- 2-dic-2026 (error de implementación, no cambio de criterio): en D5/D10/D20 el simulador elegía los N de mayor volumen
  relativo ENTRE LAS OPERACIONES QUE YA HABÍAN DISPARADO, no entre todas las acciones del día (era lo que pedía la intención de
  estas variantes). Recalculado bien (`docs/backtest-orb-resultados.md`, sección «Corrección de D»): sigue sin cumplir ninguna.
