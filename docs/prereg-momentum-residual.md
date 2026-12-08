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
