# El examen de cualquier estrategia nueva (protocolo fijo, 8-dic-2026)

Este documento se escribe y se commitea ANTES de probar ninguna idea nueva. No cambia el test en marcha (`docs/criterio-test.md`),
no reabre la ruptura del rango de apertura (`docs/decision-2026-12-02.md`) y no toca `forward/`. Si hay que cambiar una regla del
examen, se hace en un commit aparte, antes de ver el resultado de la idea que motiva el cambio, y se anota aquí con fecha.

## Para qué
Con muchas ideas y muchas pruebas, alguna sale buena por pura suerte. El examen fija de antemano qué datos se usan, cuántas veces
se puede mirar el resultado y qué hay que sacar para aprobar. Nada de lo que no pase el examen se lleva al bot.

## Material fijo
- Universo: el de `docs/universo-sin-sesgo.md` (S&P 500, 400 y 600 con la pertenencia de cada año, incluidos los valores que
  salieron del índice). Una idea que use otro universo lo declara y justifica antes de correr.
- Costes: el modelo de `docs/backtest-costes-reales.md`, escenario central (entrada 0,07 %, salida 0,02 %, 0,0035 $ por acción y
  lado). Se informan también el bajo y el alto. Nunca se prueba una idea con 2 céntimos por acción.
- Código: `backtest/costs_real.py` y las funciones de `backtest/run.py` como base; una idea nueva es un script nuevo, no un
  cambio en los existentes.

## Dos ventanas
| Ventana | Años | Uso |
|---|---|---|
| Diseño | 2016 a 2022 | Se puede mirar, tocar y rehacer todo lo que se quiera. |
| Reservada | 2023 hasta el último día cerrado | Una sola mirada por idea, con la configuración ya congelada. |

- La ventana reservada no se abre mientras se diseña. Si se mira por error, esa idea queda anotada como «contaminada» y no puede
  aprobar con ese resultado.
- Límite honesto: las rondas 1 a 3 de la ruptura del rango y el análisis de costes ya usaron 2023 a 2026 para OTRA regla. No hay
  fuga de esa regla a las nuevas, pero sí conocimiento general de cómo fue el mercado. Por eso la prueba definitiva de cualquier idea
  que apruebe es el paper trading hacia delante, con las reglas congeladas, no este examen.
- Después de la única mirada, si la idea suspende, muere. Cambiarla y volver a mirar la misma ventana es hacer trampa; una variante
  nueva es una idea nueva y gasta otra mirada (ver contador).

## Antes de correr (cada idea)
Un commit con un documento corto, anterior a cualquier resultado, que diga:
1. La hipótesis en una frase y por qué debería funcionar (quién pierde dinero para que otro lo gane).
2. Qué datos usa y en qué instante exacto decide (solo lo disponible en ese momento; la orden entra en la barra siguiente o
   después, nunca en la que ha dado la señal).
3. La configuración final que irá a la ventana reservada (parámetros, tamaño, salida). Con la ventana de diseño se elige; aquí
   se congela.
4. Cuántas configuraciones se miraron en diseño (el número, aunque sean cien). Es información, no cambia el umbral, pero se ve.

## Contador de miradas a la ventana reservada
Cada mirada gasta una. `N` es el número de ideas distintas que ya han abierto la ventana, incluida la que se está examinando.
El contador empieza en 0 (la ruptura del rango queda fuera: se cerró con otro criterio). Esta tabla se rellena al abrir cada
ventana, en el mismo commit que el resultado.

| N | Idea | Fecha | Veredicto |
|---|---|---|---|
| 1 | Tendencia mensual sobre 5 ETF (`docs/prereg-tendencia-etf.md`) | 8-dic-2026 | Suspende (rentabilidad -4,9 pts, límite -3) |
| 2 | Momentum mensual en acciones S&P 1500 (`docs/prereg-momentum-acciones.md`) | 8-dic-2026 | Suspende (límite inferior del exceso -0,95; sin 10 acciones, -0,01) |
| 3 | Cerca del máximo de 52 semanas, S&P 1500 (`docs/prereg-maximo-52-semanas.md`) | 8-dic-2026 | Suspende (exceso -0,28 puntos al mes; 5 de 6 condiciones fallan) |
| 4 | Momentum residual Fama-French, S&P 1500 (`docs/prereg-momentum-residual.md`) | 8-dic-2026 | Suspende solo por la condición 1 (límite inferior -0,69; exceso +0,32); pasa las otras 5 |

## Presupuesto de error (regla de Zenón, 8-dic-2026)
Las ideas 1 a 4 se examinaron con nivel 1 - 0,05 / N (95 %, 97,5 %, 98,33 %, 98,75 %). Esa regla gasta 5 %, 2,5 %, 1,7 %...
y la suma no converge (serie armónica): con 4 ideas la cota del riesgo de aprobar una idea falsa por suerte ya era de 10,4 %, y con
20 llegaría a 18 %. Se corrige solo hacia delante: desde N=5 la idea N gasta 0,05 / (N · (N + 1)) y el nivel de un solo lado es
1 - 0,05 / (N · (N + 1)): N=5 99,83 %, N=6 99,88 %, N=10 99,95 %, N=20 99,99 %. Esa serie suma 1 % en total de N=5 en adelante, pase
lo que pase, así que la cota total queda en 10,4 % + 1 % = 11,4 % para siempre. Es la cota del peor caso: las otras condiciones la
rebajan. Los niveles de las ideas 1 a 4 no se tocan y ninguno de sus veredictos cambia (todas suspendieron; un nivel más estricto
solo suspende más). Vale también para el control al azar (condición 5) de las ideas de acciones.

## Condiciones para aprobar (todas a la vez, en la ventana reservada)
1. **Resultado neto positivo con margen.** R medio neto por operación, escenario central, y el límite inferior del intervalo
   (remuestreo de días enteros, semilla de `backtest/run.py`) por encima de 0. El nivel del intervalo es de un solo lado y
   depende de N (ver «Presupuesto de error»). Remuestreos: 10.000 con N de 1 a 4, 100.000 de N=5 a N=14, 1.000.000 desde N=15.
2. **Aguanta el doble de coste.** En el escenario alto la media sigue siendo positiva.
3. **Muestra suficiente.** Al menos 1.000 operaciones y 300 días con operación en la ventana reservada. Si no llega, el veredicto es
   «no concluyente», nunca «aprobada».
4. **Estable por años.** Al menos 3 de los 4 años de la ventana (2026 cuenta aunque esté incompleto) con media positiva.
5. **Control barajado limpio.** La misma regla sobre barras con los rendimientos barajados dentro de cada día (como el
   `--shuffle` de `backtest/run.py`) da una media indistinguible de 0. Si no, la regla o el simulador están mirando el futuro y
   el resultado no vale.
6. **Sin depender de un valor.** Quitando el valor que más aporta, el resultado central sigue siendo positivo.

## Lo que se informa siempre, aunque suspenda
Operaciones, días con operación, R medio por escenario con su intervalo, años positivos, resultado del control barajado y el
equivalente en dólares por día. 
## Objetivo del dueño (fijado el 8-dic-2026, antes de probar la siguiente idea)
3 % mensual neto de media: unos 3.000 $ al mes sobre 100.000 $ (unos 140 $ al día, unos 4 R al día con 35 $ de riesgo por
operación) y un 43 % anual compuesto. Hay dos niveles, que se informan por separado:
- **Aprobada**: cumple las seis condiciones de arriba. Significa que hay ventaja real después de costes.
- **Alcanza el objetivo**: además, en la ventana reservada el resultado mensual medio neto es de al menos un 3 % y la caída
  máxima de la cartera no pasa del 15 %. El tamaño de posición y el apalancamiento (por defecto ninguno) se declaran antes de correr;
  no se sube el tamaño después de ver el resultado para llegar al 3 %. El 15 % lo fijó el dueño el 8-dic-2026 (la
  propuesta era 20 %); solo se cambia antes de la próxima idea, nunca después de ver su resultado.
Una idea puede estar aprobada sin alcanzar el objetivo: se anota y no pasa al bot por eso solo.
Referencia con las dos ideas ya cerradas, en 2023 a 2026: comprar y mantener los 5 ETF, 14 % anual (1,1 % al mes); la regla de
tendencia, 9 % anual (0,7 % al mes); la ruptura del rango, negativa con el coste medido. Ninguna se acerca al 3 % mensual.

## Qué pasa si aprueba
No va al bot. Pasa a «candidata»: se escribe la regla congelada, se registra el criterio de un test hacia delante con el código
y la configuración fijos (el mismo método que `docs/criterio-test.md`) y solo después se decide si tocar `forward/`, por orden
expresa del dueño.

## Limitaciones conocidas
Pertenencia a los índices reconstruida desde Wikipedia (deriva de +24 y +17 en S&P 400 y 600); microcapitalizadas sin cubrir;
barras de 5 minutos de los valores retirados sin descargar todavía; el modelo de costes sale de 12 entradas.
