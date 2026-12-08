# Pre-registro: momentum mensual en acciones de EE. UU. (idea N=2 del examen; escrito el 8-dic-2026 ANTES de descargar datos)

Pasa por `docs/examen-estrategias.md` (ventanas, contador, objetivo del dueño de 3 % mensual con caída máxima de 15 %). No toca
`forward/` ni el test en marcha. Si algo de aquí cambia después de ver un resultado, esta idea queda «contaminada». Autorizada por
el dueño el 8-dic-2026 («sí» a probar momentum con S&P 500, 400 y 600 sin sesgo de supervivencia, solo compras, rebalanceo mensual).

## Hipótesis y evidencia (sin cifras: no se han leído los trabajos completos)
Las acciones que mejor han subido en los últimos 12 meses, sin contar el último, siguen subiendo algo más que el resto el mes
siguiente: los inversores tardan en reaccionar. Evidencia: Jegadeesh y Titman (1993, Journal of Finance); y Blitz, Huij y Martens
(2011) para la versión que quita el efecto de los factores de riesgo, que aquí NO se usa. Frenos conocidos: McLean y Pontiff
(2016) midieron que los efectos publicados bajan una media del 58 % después de publicarse; Daniel y Moskowitz (2016) documentan
caídas fuertes del momentum tras caídas de mercado. Por eso se espera poco (ver predicción).

## Universo (fijo)
Miembros del S&P 500, S&P 400 y S&P 600 a 1 de enero de cada año (`backtest/pit_sp500.py`, `backtest/pit_sp400_600.py`; los
valores retirados incluidos). Las altas y bajas de a mitad de año no se aplican hasta el 1 de enero siguiente.
Elegible en cada decisión: al menos 253 cierres previos, cierre de al menos 5 $ y media de 20 sesiones de cierre por volumen de al
menos 5 millones de dólares. Sin datos en la fecha = no elegible (se cuenta cuántos).

## Regla (una sola)
Al último cierre de cada mes: M = cierre ajustado de 21 sesiones antes / cierre ajustado de 252 sesiones antes - 1. Se compra el
10 % de elegibles con mayor M (redondeo hacia arriba, mínimo 20), mismo peso, solo largos, sin apalancamiento, 100 % invertido; el
resto se vende. Las órdenes se ejecutan a la apertura de la sesión siguiente. Una acción cuyas velas terminan mientras la tenemos
(retirada o quiebra) se vende a su último cierre y el dinero espera en efectivo al 0 % hasta el siguiente rebalanceo.
Comparador: todas las elegibles, mismo peso, mismo calendario y mismo modelo de costes («universo igual peso»).

## Costes
Central: 0,07 % del precio de apertura al comprar, 0,02 % al vender, más 0,0035 $ por acción y lado (lo medido en
`docs/backtest-costes-reales.md`). Alto: 0,14 % y 0,04 %. Se cobran solo sobre lo que se opera en cada rebalanceo. Declarado:
esas cifras salieron de acciones grandes; en el S&P 600 la horquilla será mayor, y la banda alta lo cubre solo en parte.

## Ventanas
Diseño: primera orden en ene-2017 hasta dic-2022. No hay nada que ajustar; solo sirve para comprobar el simulador. Reservada:
3-ene-2023 hasta el último cierre (7-dic-2026), una mirada, con el script ya commiteado. Contador del examen: N=2.

## Medidas
Rentabilidad mensual neta de la cartera y del universo (de apertura a apertura de rebalanceo), exceso mensual medio, rentabilidad
anual compuesta, caída máxima con cierres diarios, rotación mensual, operaciones al año, elegibles medios por mes y acciones sin datos.

## Condiciones para aprobar (todas, en la ventana reservada, escenario central salvo la 2)
1. Exceso mensual medio (cartera menos universo) positivo con el límite inferior del intervalo por encima de 0: remuestreo de
   meses enteros, 10.000 repeticiones, semilla de `backtest/run.py`, nivel de un lado 1 - 0,05 / 2 = 97,5 %.
2. En el escenario alto el exceso medio sigue positivo.
3. Al menos 40 meses y 1.000 operaciones (compras y ventas) en la ventana.
4. Exceso medio positivo en al menos 3 de los 4 años de la ventana (2026 cuenta aunque esté incompleto).
5. Control al azar: cada mes se eligen al azar, entre las elegibles, tantas acciones como compra la regla (10.000 repeticiones);
   el exceso medio bruto (antes de costes) de la regla tiene que superar al 97,5 % de las repeticiones.
6. Sin depender de pocas acciones: quitando las 10 acciones que más aportaron a la regla en la ventana, el exceso medio sigue
   siendo positivo.
Nivel «alcanza el objetivo» (aparte): rentabilidad mensual neta media de al menos 3 % y caída máxima diaria de como mucho 15 %.

## Predicción, escrita antes de calcular
Exceso mensual medio entre 0,1 y 0,6 puntos; límite inferior del intervalo por debajo de 0 (47 meses dan poca precisión);
rentabilidad mensual neta lejos del 3 %; caída máxima de la cartera por encima del 15 %. Lo más probable es «suspende» o «no
concluyente». Si sale fuera de este rango, mi estimación era mala y se anota.

## Si aprueba / si suspende
Si aprueba: «candidata», no va al bot; haría falta un test hacia delante y un ejecutor mensual distinto del runner, por orden
expresa del dueño. Si suspende o no concluye: se cierra sin segunda ronda y el contador queda en 2.

## Limitaciones declaradas
Pertenencia reconstruida desde Wikipedia (deriva de +24 y +17 en S&P 400 y 600); 47 meses de ventana reservada, así que
cualquier aprobado es débil; sin residuos de factores; 2023 a 2026 con un régimen concreto; costes medidos en acciones grandes.

## Resultado (ventana reservada abierta UNA vez el 8-dic-2026, con `backtest/momentum.py` commiteado antes: `4738fd4`)
Datos: Alpaca, velas diarias ajustadas, 2.083 de los 2.094 valores del universo (11 sin datos, 1 rechazado por la API: UAA/UA);
1.307 elegibles al mes de media (mínimo 1.130). La primera orden fue el 1-feb-2017 (hacen falta 252 sesiones de historia, no
ene-2017 como se escribió). Ventana reservada: 3-ene-2023 a 7-dic-2026, 47 meses completos. Comprobación previa con el diseño
(2017-2022): la regla perdía frente al universo (-0,12 puntos al mes), con una caída máxima del 44 % en los dos.

| Reservada, 2023 a 2026 | Regla | Universo igual peso |
|---|---|---|
| Rentabilidad mensual neta media (central) | 1,30 % | 1,04 % |
| Rentabilidad anual compuesta | 14,1 % | 11,8 % |
| Caída máxima diaria | 28,9 % | 23,4 % |

| Condición | Resultado | |
|---|---|---|
| 1. Límite inferior (97,5 %) del exceso medio > 0 | exceso medio +0,26 puntos al mes, límite inferior -0,95 | **NO** |
| 2. Exceso positivo con costes dobles | +0,24 puntos | sí |
| 3. Muestra: 40 meses y 1.000 operaciones | 47 meses, 8.544 operaciones | sí |
| 4. Exceso positivo en 3 de 4 años | 2023 +0,14, 2024 +0,85, 2025 -0,00, 2026 +0,04 | sí, por un pelo |
| 5. Mejor que el 97,5 % de carteras al azar | 99,2 % | sí |
| 6. Sin las 10 acciones que más aportaron | exceso -0,01 puntos | **NO** |

- Las 10 que sostienen el resultado: AMD, ANF, CRS, FIX, LITE, MRNA, MU, SMCI, STX, WDC (casi todo chips, memoria y almacenamiento).
  El exceso de 2024 (+0,85) es el grueso de todo lo ganado.
- Costes: unos 0,03 % mensual de la cartera, no son el problema.
- **Veredicto: SUSPENDE** (condiciones 1 y 6). Se cierra sin segunda ronda; el contador del examen queda en 2.
- Nivel «alcanza el objetivo»: 1,30 % mensual (pide 3 %) y caída máxima 28,9 % (pide 15 %). No lo alcanza en ninguna de las dos.
- Predicción previa: exceso entre 0,1 y 0,6 (salió 0,26), límite inferior bajo 0 (sí), lejos del 3 % (sí), caída por encima de 15 %
  (sí). Estaba dentro de lo previsto.

## Lectura
La regla ganó algo más que el universo, pero con 47 meses esa diferencia no se distingue de la suerte, y desaparece sin las diez
acciones del auge de los chips de 2024. No es una ventaja general del momentum en este periodo, y en el diseño (2017 a 2022) perdía.

