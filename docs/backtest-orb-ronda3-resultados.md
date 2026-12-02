# Resultados de la ronda 3 (2-dic-2026)

Sigue el pre-registro de `docs/backtest-orb-ronda3.md` sin cambios (commit c527ce0, antes de elegir la muestra). Código:
`backtest/round3.py` y `backtest/universe.py`. Datos: velas de 5 minutos de todas las bolsas, 250 acciones elegidas al azar
(semilla 20261202) entre 479 que pasan los filtros de 2019, 2016 a nov-2026; 151.645 días-acción elegibles, y cada día las 20 con
mayor volumen relativo entre TODAS las elegibles (no solo entre las que disparan).

## Veredicto
Ninguna de las 4 variantes cumple el criterio (19 probadas entre las tres rondas). Según el pre-registro, la línea de la
ruptura del rango de apertura se cierra: sin ronda 4 de la misma idea.

## Resultados (R medio con deslizamiento de 0 / 1 / 2 / 5 céntimos por acción y lado, más 0,35 céntimos de comisión)
| Variante | Operaciones | 0 c | 1 c | 2 c (criterio) | Intervalo 99 % a 2 c | Años positivos de 11 | Riesgo mediano |
|---|---|---|---|---|---|---|---|
| H1 réplica del estudio (largos y cortos, parada 10 % ATR) | 42.867 | -0,414 | -0,566 | -0,719 | -0,753 a -0,685 | 0 | 0,27 % |
| H2 solo largos de H1 | 22.218 | -0,400 | -0,553 | -0,706 | -0,753 a -0,655 | 0 | 0,26 % |
| H3 regla del bot, rango 5 min, sin objetivo | 32.920 | -0,006 | -0,064 | -0,122 | -0,155 a -0,090 | 0 | 0,83 % |
| H4 regla del bot, rango 5 min, objetivo 2R | 32.920 | -0,008 | -0,065 | -0,123 | -0,148 a -0,099 | 0 | 0,83 % |

## Control barajado (mismas condiciones, velas de cada día mezcladas; R a 0 c)
H1 -0,685, H2 -0,670, H3 -0,055, H4 -0,080. Los datos reales quedan por encima del azar (H1 +0,27, H3 +0,05, H4 +0,07 R): hay
algo real en la dirección de la primera vela y el volumen relativo, pero pequeño. Aviso: H1 no sale «cerca de 0» en el control
porque con una parada tan pegada (0,27 % del precio) pierde casi siempre cuando el orden dentro de la vela se supone
desfavorable; lo que cuenta es la diferencia con los datos reales, no el valor absoluto.

## Sensibilidad (NO cuenta para el criterio, calculada después de ver los resultados)
El pre-registro supone que, si en la vela de entrada el mínimo toca la parada, se da la parada primero (conservador). Con velas
de 5 minutos no se puede saber el orden real. Recalculando H1/H2 suponiendo que la vela de entrada nunca saca la operación
(el extremo optimista): H1 +0,189 R a 0 c, +0,036 a 1 c, -0,116 a 2 c (intervalo 99 % a 2 c -0,179 a -0,054); H2 +0,184 / +0,031 /
-0,122. La verdad está entre los dos extremos (-0,414 y +0,189 a 0 c). Lectura: con los supuestos del propio estudio de
referencia (sin deslizamiento) la regla puede dar algo positivo, pero esa ventaja se acaba con 1 a 2 céntimos de deslizamiento.
Con velas de 1 minuto (5 veces más datos) se podría acotar mejor; no se ha hecho porque, con este resultado, no cambia la decisión.

## Lo que enseña, en corto
- Con costes realistas (2 céntimos por acción y lado) la regla no gana con ninguna variante, ni en 60 valores grandes ni en
  250 acciones volátiles elegidas cada día por volumen relativo.
- La regla del bot (H3 y H4) sale con ventaja cero sin costes y negativa con costes: no tiene qué arreglar con más datos.
- El estudio de referencia solo se acerca a reproducirse con costes casi nulos y parada pegada; no es algo que un bot de 50 $ de
  pérdida máxima por operación, solo largos y con posición máxima de 3.750 $ pueda aprovechar (con riesgo de 0,27 % del precio,
  la posición máxima limita la pérdida a unos 10 $ por operación).

## Limitaciones
- Sesgo de supervivencia (solo acciones que cotizan hoy). Universo de 250, no miles: elegir las 20 mejores entre 250 es una
  selección más débil que entre miles.
- Deslizamiento supuesto, no medido (lo medirán los rellenos reales de Alpaca paper).
- Orden dentro de la vela de entrada desconocido (ver sensibilidad).
