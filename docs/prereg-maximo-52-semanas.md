# Pre-registro: cerca del máximo de 52 semanas, mensual, acciones de EE. UU. (idea N=3 del examen; 8-dic-2026, antes de calcular nada con esta señal)

Pasa por `docs/examen-estrategias.md`. Todo es idéntico a `docs/prereg-momentum-acciones.md` (universo, elegibilidad, cartera de solo
compras con el 10 % superior, mismo peso, rebalanceo mensual a la apertura siguiente, costes, ventanas, medidas, condiciones 1 a 6 y
nivel «alcanza el objetivo») salvo lo que se dice aquí. Los datos ya están descargados (los mismos); esta idea no los toca de nuevo
ni ve ningún resultado antes de este commit. Se prueba porque es la otra candidata de la búsqueda de ideas, sabiendo que está muy
relacionada con el momentum, que ya suspendió.

## Hipótesis y evidencia
Las acciones cuyo precio está cerca de su máximo de los últimos 12 meses siguen subiendo más que las demás, porque los inversores
anclan en ese máximo y tardan en pagar por las buenas noticias. Evidencia: George y Hwang (2004, Journal of Finance), citada de memoria
por el agente de búsqueda, sin cifras leídas: NO verificada. Frenos: los mismos que el momentum (McLean y Pontiff, 2016).

## Señal (lo único que cambia)
H = cierre ajustado del último cierre del mes / máximo de los cierres ajustados de las últimas 252 sesiones. Se compra el 10 % de
elegibles con mayor H (mismo redondeo y mínimo de 20; desempate por símbolo). Elegibilidad igual que antes (253 cierres, 5 $, 5
millones de dólares diarios).

## Umbrales con tres miradas gastadas
Con N=3 el nivel de un lado de las condiciones 1 y 5 es 1 - 0,05 / 3 = 98,33 % (en la 1, el percentil 1,67 inferior del remuestreo
de meses debe estar por encima de 0; en la 5, la regla debe superar al 98,33 % de las carteras al azar). El resto de umbrales no
cambia. Contador: N=3.

## Predicción, escrita antes de calcular
Se parece al momentum: exceso mensual medio entre 0 y 0,5 puntos, límite inferior por debajo de 0, sin llegar a 3 % mensual y con
una caída máxima por encima del 15 %. Probable «suspende». Lo más informativo es si pasa la condición 6, que el momentum no pasó.

## Si aprueba / si suspende
Igual que el momentum. Si suspende, se cierra sin segunda ronda y el contador queda en 3.
