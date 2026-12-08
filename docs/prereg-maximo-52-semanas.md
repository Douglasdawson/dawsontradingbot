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

## Resultado (ventana reservada abierta UNA vez el 8-dic-2026, con `backtest/high52.py` commiteado antes: `7caf943`)
Mismos datos y ventana que el momentum: 47 meses completos (3-ene-2023 a 7-dic-2026), 1.307 elegibles al mes. Comprobación previa con
el diseño (2017 a 2022): la regla perdía frente al universo (-0,33 puntos al mes).

| Reservada, 2023 a 2026 | Regla | Universo igual peso |
|---|---|---|
| Rentabilidad mensual neta media (central) | 0,77 % | 1,04 % |
| Rentabilidad anual compuesta | 8,9 % | 11,8 % |
| Caída máxima diaria | 14,1 % | 23,4 % |

| Condición (N=3, nivel 98,33 %) | Resultado | |
|---|---|---|
| 1. Límite inferior del exceso medio > 0 | exceso medio -0,28 puntos al mes, límite inferior -1,11 | **NO** |
| 2. Exceso positivo con costes dobles | -0,33 puntos | **NO** |
| 3. Muestra: 40 meses y 1.000 operaciones | 47 meses, 11.110 operaciones | sí |
| 4. Exceso positivo en 3 de 4 años | 2023 -0,61, 2024 +0,49, 2025 -0,07, 2026 -0,97 | **NO** (1 de 4) |
| 5. Mejor que el 98,33 % de carteras al azar | 3,5 % (el azar le gana al 96,5 %) | **NO** |
| 6. Sin las 10 que más aportaron | -0,38 puntos | **NO** |

- **Veredicto: SUSPENDE** (falla cinco de las seis). Se cierra sin segunda ronda; el contador queda en 3.
- Nivel «alcanza el objetivo»: 0,77 % mensual (pide 3 %); la caída máxima, 14,1 %, sí cumple el 15 %, pero eso es porque gana poco.
- Predicción previa: exceso entre 0 y 0,5 puntos. Salió -0,28: fuera del rango, mi estimación era optimista. Lo demás (límite
  inferior bajo 0, lejos del 3 %) acertó, y la caída máxima quedó por debajo del 15 %, contra lo previsto.

## Lectura
Peor que el momentum, no mejor: comprar lo que está cerca de su máximo no dio ventaja frente al universo en 2023 a 2026, y en
2017 a 2022 tampoco. Con esto hay tres ideas cerradas y ninguna se acerca al 3 % mensual.

