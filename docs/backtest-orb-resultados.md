# Resultados del backtest de 10 años (2-dic-2026)

Sigue el pre-registro de `docs/backtest-orb.md` sin cambios. Datos: velas de 5 minutos de todas las bolsas, 60 valores,
2016 a nov-2026 (unas 2.700 sesiones por valor). Código: `backtest/` (`run.py build` y `run.py report`).

## Veredicto
Ninguna de las 9 variantes cumple el criterio de "hay ventaja". La regla actual no gana dinero con costes realistas: es
una moneda al aire con una pequeña ventaja bruta que los costes se comen.

## Regla actual (A: rango de 15 min, 2R, los 10 valores del bot, 16.043 operaciones)
- Termina en parada el 47 %, en objetivo el 18 % y en cierre de las 15:55 el 34 %. El equilibrio con 2R exige un 33 % de objetivos.
- Resultado medio por operación: +0,025 R sin costes y -0,035 R con 2 céntimos por acción y lado (-0,39 $ por operación).
- Tramo de validación 2022-2026: -0,020 R, intervalo del 95 % de -0,056 a +0,017; positivo en 3 de los 7 años 2020-2026.
- Por valor (R neto, exploratorio, no cuenta para el criterio): TSLA +0,055, NVDA +0,047, NFLX +0,021, GOOGL -0,014, COST -0,019,
  META -0,045, AMD -0,068, ORCL -0,097, JPM -0,098, XOM -0,128.

## Las 9 variantes (R medio neto con 2 céntimos; validación = 2022-2026)
| Variante | Operaciones validación | R medio validación | Intervalo 95 % | Años positivos 2020-2026 |
|---|---|---|---|---|
| A rango 15 min | 7.212 | -0,020 | -0,056 a +0,017 | 3 |
| B rango 5 min | 8.143 | -0,027 | -0,063 a +0,009 | 2 |
| C1 B + volumen relativo >= 1 (elegida en selección) | 2.597 | -0,014 | -0,071 a +0,042 | 3 |
| C2 volumen relativo >= 2 | 459 | +0,016 | -0,122 a +0,154 | 4 |
| D5 mejores 5 de 60 por volumen relativo | 5.610 | -0,106 | -0,143 a -0,068 | 0 |
| D10 | 9.565 | -0,076 | -0,109 a -0,043 | 0 |
| D20 | 13.073 | -0,078 | -0,111 a -0,046 | 0 |
| E1R: C1 con objetivo 1R | 2.597 | -0,006 | -0,048 a +0,034 | 4 |
| EN: C1 sin objetivo (solo parada y cierre) | 2.597 | +0,006 | -0,072 a +0,086 | 4 |
Ningún límite inferior supera 0, así que ninguna pasa. Se probaron 9 variantes: con tantas pruebas, un resultado aislado
positivo sería ruido de todos modos.

## Lo que sí enseña
- El deslizamiento decide: el riesgo mediano por acción es 1,34 $ (0,67 % del precio); 4 céntimos de ida y vuelta son ~0,03 R,
  más que toda la ventaja bruta. Sensibilidad (R medio, todos los años, 0 / 1 / 2 / 5 céntimos): A +0,025 / -0,005 / -0,035 / -0,125;
  C1 +0,034 / +0,004 / -0,026 / -0,117.
- El volumen relativo ayuda un poco: C1 bruto +0,034 frente a -0,032 en el control barajado (unos +0,07 R por encima del azar).
- Dejar correr sin objetivo fijo mejora: C1 sin objetivo +0,070 R bruto (+0,010 neto) frente a +0,034 con objetivo 2R.
- Elegir "los N mejores del día" entre solo 60 valores EMPEORA (-0,08 a -0,10 R). El estudio de referencia elegía entre miles;
  esto no lo prueba ni lo refuta.
- Control barajado: con los mismos datos y las velas de cada día mezcladas, A sale +0,009 R bruto y -0,080 neto, sin ventaja
  inventada. El simulador no regala nada. El día de prueba del repo reproduce entrada 364,18, parada 358,32, objetivo 375,90
  y 8 acciones, como el runner.

## Corrección de D (2-dic-2026, misma tarde)
Las filas D5, D10 y D20 de la tabla de arriba elegían los N mejores entre las operaciones que ya habían disparado, no entre todas
las acciones elegibles del día. Recalculadas bien con los mismos datos (60 valores, 2 céntimos, validación 2022-2026):
| Variante | Operaciones | R neto validación | Intervalo 95 % | R bruto 2016-2026 |
|---|---|---|---|---|
| D5 | 3.562 | -0,049 | -0,095 a -0,003 | +0,033 |
| D10 | 6.908 | -0,043 | -0,080 a -0,005 | +0,036 |
| D20 | 11.134 | -0,062 | -0,095 a -0,029 | +0,025 |
El veredicto no cambia (ningún límite inferior supera 0), pero la frase «elegir los N mejores entre solo 60 valores EMPEORA» era
un artefacto del error: bien calculado, queda igual que el resto de variantes (ventaja bruta de unos +0,03 R que los costes se comen).

## Limitaciones
- Deslizamiento de 2 céntimos supuesto, no medido (lo medirán los rellenos reales de Alpaca paper).
- Entrada al cierre de la vela de disparo; en vivo el relleno llega unos segundos después.
- Sesgo de supervivencia en U60 (empresas grandes de hoy). Sin límites diarios de pérdida ni de operaciones.
- Resultados por valor: 10 trozos mirados después, solo hipótesis.
- Las cifras del estudio de referencia (41 % anual) no se han reproducido aquí con 60 valores grandes.
