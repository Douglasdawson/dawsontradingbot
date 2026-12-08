# Pre-registro: tendencia mensual sobre 5 ETF (APROBADO por el dueno el 8-dic-2026 con estos numeros, antes de descargar datos)

Desarrolla `docs/propuesta-tendencia-diaria.md` y pasa por el examen de `docs/examen-estrategias.md`. Se escribe y se commitea
ANTES de descargar ningún dato de estos ETF. No toca `forward/` ni el test en marcha. El dueno aprobo los numeros de abajo (universo y umbrales) el 8-dic-2026; los datos se descargan despues de este commit. Cambiar algo después de ver resultados invalida el pre-registro: se anota aquí
con fecha y esa idea queda «contaminada».

## Qué pregunta responde (y cuál NO)
Responde: ¿una regla de tendencia mensual reduce la caída máxima frente a comprar y mantener los mismos ETF, sin perder mucha
rentabilidad? NO responde a «50 $ al día»: esta regla no promete ganar más que mantener. Con 100.000 $ de capital, 50 $ al día
(unos 12.600 $ al año) son un 12,6 % anual, más de lo que se puede esperar de comprar y mantener a largo plazo. Si el objetivo
es ese, esta idea no lo resuelve; sirve para aprender a validar y, si aprueba, como base de poco riesgo.

## Universo (fijo, no se cambia)
SPY (acciones EE. UU.), EFA (acciones de países desarrollados fuera de EE. UU.), TLT (bonos del Tesoro a largo plazo), GLD (oro),
DBC (materias primas). Cinco, pesos iguales (20 % cada uno cuando están dentro).

## Regla (una sola, dos plazos declarados; se informan ambos)
En el último cierre de cada mes, para cada ETF: si su cierre está por encima de la media de sus últimos 10 cierres mensuales
(plazo A), o de la media simple de 200 sesiones (plazo B), se mantiene o se compra al 20 % de la cartera; si no, esa parte queda
en efectivo (sin rendimiento, supuesto prudente). Decide con los datos del cierre del mes y ejecuta a la apertura de la sesión siguiente. Sin cortos ni apalancamiento.

## Costes
Escenario central: 1 c por acción y lado (la horquilla típica de estos ETF) más 0,0035 $ de comisión por acción y lado. Se informa
también con 5 c. Impuestos fuera. Rebalanceo solo cuando cambia la señal de un ETF.

## Datos
Velas diarias de Alpaca, ajustadas por dividendos y splits (`adjustment=all`; en bonos el dividendo es gran parte del
rendimiento), el máximo historial común. Alpaca empieza en 2016: eso incluye 2018, marzo de 2020 y 2022, pero NO 2008. Los meses
de calentamiento de la media no cuentan para el resultado.

## Ventanas del examen
Diseño: hasta diciembre de 2022. Reservada: 2023 hasta el último día cerrado, una sola mirada con esta regla ya congelada. Aquí
no hay nada que ajustar en diseño (la regla y los dos plazos están fijos), así que la ventana de diseño sirve solo para comprobar
que el simulador funciona. Contador del examen: esta es la idea N=1.

## Qué se mide
Para la regla (A y B) y para comprar y mantener los mismos cinco ETF con los mismos pesos y el mismo calendario: rentabilidad
anual compuesta, caída máxima (de pico a valle del valor de la cartera con cierres diarios), días de recuperación desde la peor
caída, y nº de operaciones al año.

## Control (barajado)
Para cada ETF, se toman los meses en efectivo de la regla y se reparten al azar entre todos los meses (mismo número de meses en
efectivo por ETF, 10.000 repeticiones, semilla de `backtest/run.py`). Se calcula la caída máxima de cada repetición. Sirve para
saber si la regla elige BIEN cuándo salir o si basta con estar menos tiempo invertido, que ya reduce caídas por sí solo.

## Criterio de éxito (se fija ahora, con números)
En la ventana reservada, para el plazo A y también para el B (los dos tienen que pasar; si solo pasa uno, es fracaso):
1. La caída máxima de la regla es como mucho el 70 % de la de comprar y mantener (30 % menos de caída).
2. La rentabilidad anual compuesta no queda más de 3 puntos por debajo de comprar y mantener.
3. La caída máxima de la regla es menor que la del 95 % de las repeticiones del control barajado.
4. Ningún ETF aporta por sí solo todo el resultado: quitando el mejor, los puntos 1 y 2 se siguen cumpliendo para la cartera de
   cuatro.
Los criterios 1 a 4 del examen que hablan de R por operación, de 1.000 operaciones y de años positivos no se aplican a esta
idea (decide una vez al mes); se sustituyen por los de arriba. Tampoco se calcula un intervalo de confianza: hay unas 50
decisiones por ETF en la ventana reservada y no son independientes, así que cualquier aprobado es débil y se dice así.

## Si aprueba / si suspende
Si aprueba: es «candidata», no pasa al bot. Haría falta un test hacia delante con reglas congeladas y un ejecutor distinto del
runner actual (decide una vez al mes y opera al cierre), por orden expresa del dueño. Si suspende: se cierra sin segunda ronda,
como la ruptura del rango, y el contador queda en 1.

## Limitaciones declaradas
Sin 2008 ni 2000; ETF que existen hoy (supervivencia); 4 años de ventana reservada con muy pocas decisiones; cinco ETF
correlacionados en las caídas fuertes; efectivo al 0 % (un rendimiento real del efectivo mejoraría a la regla frente a mantener);
la ventana reservada 2023 a 2026 fue en su mayoría alcista, así que la regla tiene poco que demostrar ahí.

## Resultado (ventana reservada abierta UNA vez el 8-dic-2026, con `backtest/trend_etf.py` commiteado antes: `85450c1`)
Datos: Alpaca, 4-ene-2016 a 7-dic-2026 (no hay historia anterior, sin 2008). Primera orden: 1-nov-2016. Ventana reservada:
3-ene-2023 a 7-dic-2026, 986 sesiones. Comprobación previa con la ventana de diseño (hasta 2022): el simulador reproduce la razón
de precios de comprar y mantener (assert) y la regla da caída máxima 9,2 % frente a 20,2 % y rentabilidad anual 4,4 % (A) y 4,8 % (B)
frente a 6,4 %.

| Escenario central, 2023 a 2026 | Rentabilidad anual | Caída máxima | Caída vs mantener (pide <= 0,70) | Rentabilidad vs mantener (pide >= -3 pts) |
|---|---|---|---|---|
| Comprar y mantener los 5 ETF | 14,05 % | 12,31 % | | |
| Regla A (media de 10 meses) | 9,19 % | 8,08 % | 0,66 cumple | -4,86 pts NO cumple |
| Regla B (media de 200 sesiones) | 9,11 % | 7,98 % | 0,65 cumple | -4,94 pts NO cumple |

- Control barajado: la caída de la regla es menor que la del 95,2 % (A) y 95,3 % (B) de 10.000 repeticiones: cumple por un pelo.
- Sin el mejor ETF (oro, que subió un 105 % en la ventana): caída 0,68 (cumple), rentabilidad -5,65 y -5,78 pts (no cumple).
- Con 5 c por acción (escenario alto) nada cambia: 0,66 a 0,67 de caída y -5,0 pts. Unas 10 operaciones al año en total, los costes
  no son el problema.
- **Veredicto: SUSPENDE** (condición 2 falla en A y en B). Se cierra sin segunda ronda, como la ruptura del rango.

## Lectura
La regla hizo lo que prometía en los riesgos (menos caída, y en el diseño con 2022 mucho menos) pero la ventana reservada fue
alcista y se quedó fuera de gran parte de la subida: pagó casi 5 puntos al año por una caída que solo fue 4 puntos menor en
absoluto (12,3 % frente a 8,1 %). Es justo el límite que se declaró de antemano. Las dos condiciones que pasaron lo hicieron de
muy poco (0,66 con tope 0,70; 95,2 % con mínimo 95 %). No se cambian los umbrales ni se prueba otro plazo: eso sería una idea
nueva con otra mirada a la ventana (N=2).

