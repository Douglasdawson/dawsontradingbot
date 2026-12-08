# Pre-registro: momentum residual (Blitz, Huij y Martens) en acciones de EE. UU. (idea N=4 del examen; 8-dic-2026, antes de calcular nada con esta señal)

Pasa por `docs/examen-estrategias.md`, con el objetivo del dueño intacto (3 % mensual neto y caída máxima de 15 %; el dueño
decidió el 8-dic-2026 dejarlo como está). Todo es idéntico a `docs/prereg-momentum-acciones.md` (universo, filtros de precio y
volumen, cartera de solo compras con el 10 % superior, mismo peso, rebalanceo mensual a la apertura siguiente, costes, ventanas,
medidas, condiciones 1 a 6, nivel «alcanza el objetivo») salvo lo que se dice aquí. Mismas velas diarias (ya descargadas).

## Hipótesis y evidencia
El momentum normal se ve arrastrado por la exposición a factores de riesgo (mercado, tamaño, valor) que cambia con el tiempo y
provoca sus caídas bruscas. Ordenar por los RESIDUOS de esos factores deja una señal más limpia. Evidencia: Blitz, Huij y Martens
(2011, Journal of Empirical Finance 18(3), 506-521), según el agente de búsqueda, con un beneficio ajustado por riesgo de
aproximadamente el doble que el del momentum normal; esa cifra NO está verificada en las tablas. Frenos: McLean y Pontiff (2016, el
efecto publicado pierde de media el 58 %) y el propio resultado del momentum normal, que suspendió el examen (N=2).

## Datos nuevos (con el visto bueno del dueño del 8-dic-2026)
Factores mensuales Fama-French de 3 factores (Mkt-RF, SMB, HML, RF), fichero `F-F_Research_Data_Factors_CSV.zip` de la web de Kenneth
French (Dartmouth), creado con datos CRSP hasta sep-2026; solo se lee el texto del CSV. Los porcentajes se pasan a fracciones.

## Señal (lo único que cambia)
Para cada acción y cada decisión en el mes t (último cierre del mes): rentabilidades mensuales de los meses t-37 a t-2, calculadas
con cierres ajustados de fin de mes (36 rentabilidades; si falta alguna, la acción no es elegible). Regresión por mínimos cuadrados
de (rentabilidad - RF) sobre Mkt-RF, SMB y HML con constante, en esos 36 meses. Residuos e_s. Señal = (suma de los residuos de los
meses t-12 a t-2) / (desviación típica de los 36 residuos, con n-1). Se compra el 10 % de elegibles con mayor señal. La ventana
acaba en t-2 porque el fichero de factores solo llega hasta sep-2026 y así todas las decisiones hasta nov-2026 tienen datos; el mes
t-1 se salta igual que en el momentum normal. El universo de comparación (todas las elegibles) pasa a ser el de las acciones con 36
meses de historia, no el de todas las que tienen 252 sesiones.

## Consecuencias que se declaran ya
- Hacen falta unos 38 meses de historia: la primera orden cae a principios de 2019, no en 2017. La ventana de diseño es solo una
  comprobación del simulador y queda más corta; la reservada (3-ene-2023 en adelante) no cambia.
- Con N=4, el nivel de un lado de las condiciones 1 y 5 es 1 - 0,05 / 4 = 98,75 %.

## Predicción, escrita antes de calcular
Exceso mensual medio entre -0,2 y +0,5 puntos; límite inferior del intervalo por debajo de 0; sin llegar al 3 % mensual (esperado
entre 0,8 y 1,4 %); caída máxima por encima del 15 % pero algo por debajo de la del momentum normal (28,9 %). Lo más probable es
«suspende». Lo informativo es si pasa la condición 6 (sin las diez acciones más importantes), que el momentum normal no pasó.

## Si aprueba / si suspende
Si aprueba: «candidata», no va al bot (haría falta un test hacia delante y un ejecutor mensual, por orden expresa del dueño). Si
suspende: se cierra sin segunda ronda y el contador queda en 4.

## Resultado (ventana reservada abierta UNA vez el 8-dic-2026, con `backtest/resmom.py` commiteado antes: `4ecfea3`)
Mismos datos y ventana que las ideas 2 y 3: 47 meses completos (3-ene-2023 a 7-dic-2026), 1.305 elegibles al mes de media. Primera orden
el 1-abr-2019. Comprobación previa con el diseño (abr-2019 a 2022, 44 meses): la regla ganaba al universo en +0,11 puntos al mes. Se
comprobó además que las reglas 2 y 3 siguen dando exactamente sus números tras tocar el simulador.

| Reservada, 2023 a 2026 | Regla | Universo igual peso |
|---|---|---|
| Rentabilidad mensual neta media (central) | 1,36 % | 1,04 % |
| Rentabilidad anual compuesta | 15,5 % | 11,8 % |
| Caída máxima diaria | 23,7 % | 23,2 % |

| Condición (N=4, nivel 98,75 %) | Resultado | |
|---|---|---|
| 1. Límite inferior del exceso medio > 0 | exceso medio +0,32 puntos al mes, límite inferior -0,69 | **NO** |
| 2. Exceso positivo con costes dobles | +0,29 puntos | sí |
| 3. Muestra: 40 meses y 1.000 operaciones | 47 meses, 8.645 operaciones | sí |
| 4. Exceso positivo en 3 de 4 años | 2023 +0,25, 2024 +0,98, 2025 -0,26, 2026 +0,32 | sí |
| 5. Mejor que el 98,75 % de carteras al azar | 99,8 % | sí |
| 6. Sin las 10 que más aportaron | +0,10 puntos | sí |

- **Veredicto: SUSPENDE** por la condición 1 (las otras cinco se cumplen). Se cierra sin segunda ronda; el contador queda en 4. No se
  cambia la condición 1 después de verla.
- Es la mejor de las cuatro ideas: la única de las acciones que pasa la condición 6 (el momentum normal dependía de diez acciones de chips) y
  cae menos que el momentum normal (23,7 % frente a 28,9 %; la regla del máximo de 52 semanas cayó 14,1 %, pero ganando menos que el universo). Aun así, la condición 1 pide que el límite inferior quede sobre 0, y con 47 meses y un
  exceso mensual de 0,3 puntos el error es de unos 0,6: la ventana no tiene potencia para aprobar una ventaja de ese tamaño.
- Nivel «alcanza el objetivo»: 1,36 % mensual (pide 3 %) y caída máxima 23,7 % (pide 15 %). No lo alcanza en ninguna de las dos.
- Predicción previa: exceso entre -0,2 y +0,5 (salió +0,32), límite inferior bajo 0 (sí), mensual entre 0,8 y 1,4 % (1,36 %), caída
  entre 15 % y 28,9 % (23,7 %). Todo dentro de lo previsto.

## Lectura
Hay una señal parecida a la que publicó el estudio, pero demasiado pequeña para distinguirla de la suerte con cuatro años de
ventana reservada. Probarla de verdad exigiría un test hacia delante con las reglas congeladas y un ejecutor mensual distinto del
runner actual, que toca `forward/` y solo puede hacerse por orden expresa del dueño; este resultado, por sí solo, no lo justifica.

