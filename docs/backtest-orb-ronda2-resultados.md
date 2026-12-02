# Resultados de la ronda 2 (2-dic-2026)

Sigue el pre-registro de `docs/backtest-orb-ronda2.md` sin cambios. Código: `backtest/round2.py`. Mismos datos y costes de la
ronda 1 (2 céntimos por acción y lado). Prueba principal en U50 (50 valores que no son del bot, 2016 a 2026), consistencia en U10.

## Veredicto
Ninguna de las 6 variantes cumple el criterio (15 probadas entre las dos rondas). Según el pre-registro, esta línea se cierra:
no hay ronda 3 de la misma idea (filtro de riesgo y salida sin objetivo).

## Resultados (R medio neto con 2 céntimos)
| Variante | Operaciones U50 | R neto U50 | R bruto U50 | Intervalo 99 % U50 | Años positivos de 11 | R neto U10 |
|---|---|---|---|---|---|---|
| F07 riesgo >= 0,7 %, 2R | 26.546 | -0,074 | -0,007 | -0,111 a -0,037 | 0 | +0,007 |
| F10 riesgo >= 1,0 %, 2R | 11.107 | -0,066 | -0,009 | -0,116 a -0,014 | 0 | +0,033 |
| G sin objetivo | 79.135 | -0,097 | +0,008 | -0,129 a -0,065 | 0 | -0,017 |
| FG07 riesgo >= 0,7 %, sin objetivo | 26.546 | -0,065 | +0,002 | -0,111 a -0,018 | 0 | +0,030 |
| FG10 riesgo >= 1,0 %, sin objetivo | 11.107 | -0,062 | -0,005 | -0,124 a +0,005 | 1 | +0,063 |
| CFG10 5 min, volumen relativo >= 1, riesgo >= 1,0 %, sin objetivo | 4.755 | -0,072 | -0,017 | -0,147 a +0,004 | 3 | +0,113 |

## Lo que enseña
- En los 50 valores no mirados, el resultado BRUTO es cero en todas las variantes: no hay ventaja que los costes se coman. La
  hipótesis "solo falla por el coste, y un rango ancho lo arregla" no se sostiene.
- En los 10 valores del bot, las variantes con filtro salen positivas (+0,03 a +0,11), pero no se repite en los otros 50. Lo más
  probable: esos 10 son empresas elegidas hoy con el resultado a la vista (TSLA, NVDA, META, AMD, NFLX), un sesgo de
  supervivencia, no una ventaja de la regla. Esto es una explicación probable, no demostrada.
- Combinada con la ronda 1: la ruptura del rango de apertura sobre acciones grandes y líquidas, con velas de 5 minutos, no
  tiene ventaja detectable con costes realistas, con ninguna de las variantes probadas.

## Lo que NO prueba
- El estudio de referencia operaba miles de acciones de todos los tamaños, elegidas cada día por volumen relativo y con
  movimiento. Aquí solo hay 60 valores grandes: eso sigue sin probarse.
- El deslizamiento de 2 céntimos es un supuesto. Sin él, el resultado bruto sigue siendo cero, así que no cambia la conclusión.
